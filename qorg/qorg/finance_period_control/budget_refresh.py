"""Transactional invalidation + after-commit refresh of durable Budget Line fields.

The source transaction marks affected detailed lines Pending. Only committed
data is read by workers; locking the line serializes refreshes with invalidation.
A retry scheduler recovers from a lost queue message or worker failure.
"""
import frappe
from uuid import uuid4

REFRESH_METHOD = "qorg.qorg.finance_period_control.budget_refresh.refresh_line"
PROJECTION_FIELDS = (
    "projected_budget_period","projected_budget","projected_actual","projected_commitment",
    "projected_available","projected_utilization","projection_status","projection_as_of",
)
STATE_FIELDS = ("position_refresh_status","position_as_of","position_error","position_refresh_token")
_PENDING_KEY = "qorg_budget_refresh_pending"


def _ready():
    return (not (frappe.flags.in_migrate or frappe.flags.in_install or frappe.flags.in_patch)
            and frappe.db.exists("DocType", "Budget Line")
            and frappe.get_meta("Budget Line").has_field("position_refresh_status"))


def mark_lines(names):
    """Internal only: invalidate once per database transaction, not once per GL row."""
    if not names or not _ready():
        return
    pending = getattr(frappe.local, _PENDING_KEY, None)
    if pending is None:
        pending = set()
        setattr(frappe.local, _PENDING_KEY, pending)

        invalidated = {}

        def invalidate():
            # Acquire locks in a stable order only after all source hooks have
            # collected affected lines, avoiding per-GL-row locking order.
            setattr(frappe.local, _PENDING_KEY, None)
            for name in sorted(pending):
                row = frappe.db.get_value("Budget Line", name, ["name","is_group"], as_dict=True, for_update=True)
                if not row or row.is_group:
                    continue
                revision = uuid4().hex
                frappe.db.set_value("Budget Line", name,
                                    {"position_refresh_status":"Pending","position_error":None,
                                     "position_refresh_token":revision}, update_modified=False)
                invalidated[name] = revision

        def committed():
            for name in sorted(invalidated):
                # No fixed job ID: a new committed source update must never be
                # dropped just because an earlier refresh is running.
                try:
                    frappe.enqueue(REFRESH_METHOD, queue="short", budget_line=name, revision=invalidated[name])
                except Exception:
                    # Durable Pending status is already committed. Retry scheduler
                    # recovers it without changing the successful source transaction.
                    frappe.logger("qorg").exception("Could not queue Budget Line refresh")

        def rolled_back():
            setattr(frappe.local, _PENDING_KEY, None)

        frappe.db.before_commit.add(invalidate)
        frappe.db.after_commit.add(committed)
        frappe.db.after_rollback.add(rolled_back)

    pending.update(set(names) - {None, ""})


def _linked_lines(doc):
    if not doc:
        return set()
    names = set()
    for row in [doc, *doc.get_all_children()]:
        for field in ("budget_line","custom_budget_line","qorg_budget_line","source_budget_line","target_budget_line"):
            if row.get(field):
                names.add(row.get(field))
    return names


def refresh_from_source(doc, method=None):
    if not _ready():
        return
    old = doc.get_doc_before_save()
    names = _linked_lines(doc) | _linked_lines(old)
    if doc.doctype == "Budget Line":
        # budget_line on this model is a code, not a foreign key.
        names = {doc.name} if not doc.is_group and method != "on_trash" else set()
    if doc.doctype == "Journal Entry":
        for source in (doc, old):
            if (source and source.get("custom_qorg_source_doctype") in ("Service Allowance Accrual", "Shared Cost Allocation Run")
                    and source.get("custom_qorg_source_name")
                    and frappe.db.exists(source.custom_qorg_source_doctype, source.custom_qorg_source_name)):
                names |= _linked_lines(frappe.get_doc(source.custom_qorg_source_doctype, source.custom_qorg_source_name))
    mark_lines(names)


def refresh_from_gl(doc, method=None):
    """GL row lifecycle, including direct db_set/on_change and old dimensions."""
    if not doc.get("budget_line") and not doc.get_doc_before_save():
        return
    refresh_from_source(doc, method)


def refresh_from_voucher(doc, method=None):
    """Native cancel/repost can use bulk SQL and skip GL Entry document hooks."""
    if not _ready() or not doc.meta.is_submittable or not doc.name:
        return
    names = frappe.get_all("GL Entry", filters={
        "voucher_type":doc.doctype, "voucher_no":doc.name,
        "budget_line":["is","set"],
    }, pluck="budget_line", distinct=True)
    mark_lines(names)


def preserve_snapshot(doc, method=None):
    """A stale form save or import cannot overwrite the server-owned snapshot."""
    if not _ready():
        return
    from .budget_position import POSITION_FIELDS
    fields = (*POSITION_FIELDS.values(), *STATE_FIELDS, *PROJECTION_FIELDS,
              "last_alerted_status", "last_alerted_on", "last_alerted_utilization")
    previous = (None if doc.is_new() else
                frappe.db.get_value("Budget Line", doc.name, list(fields), as_dict=True, for_update=True))
    for field in fields:
        doc.set(field, previous.get(field) if previous else None)
    if doc.is_group:
        doc.position_refresh_status = "Not Applicable"
    elif not previous:
        doc.position_refresh_status = "Pending"
        doc.projection_status = "Not Calculated"


def _clear_period(name, status):
    frappe.db.set_value("Budget Line", name, {
        # Frappe v16 stores Currency and Percent as NOT NULL columns.
        # Status and cleared period/date distinguish unavailable from zero.
        **dict.fromkeys(PROJECTION_FIELDS, 0),
        "projected_budget_period": None, "projection_as_of": None,
        "projection_status": status,
    }, update_modified=False)


def _has_current_period(company):
    date = frappe.utils.today()
    return bool(frappe.db.exists("Budget Period", {
        "company": company, "from_date": ["<=", date], "to_date": [">=", date],
    }))


def refresh_line(budget_line, revision=None, force=False):
    """Internal job; invoked after commit, with no user's read permission bypass API.

    One job per line, one DB lock, no commits inside this function. When a source
    transaction races the job it either commits first or invalidates again after
    the worker releases the row lock.
    """
    if not _ready():
        return
    state = frappe.db.get_value("Budget Line", budget_line, ["is_group","position_refresh_status","position_refresh_token"],
                                as_dict=True, for_update=True)
    if not state or state.is_group or (not force and state.position_refresh_status not in ("Pending","Error",None,"")):
        return
    # A delayed job must not mark a newer source revision Current based on an
    # older transaction snapshot. Jobs carry the exact committed generation.
    if not force and state.get("position_refresh_token") != revision:
        return
    from .budget_position import calculate_leaf_position, POSITION_FIELDS
    from .projection import calculate_budget_line_projection
    from .service import get_control_policy

    line = frappe.get_doc("Budget Line", budget_line)
    company = frappe.db.get_value("Project", line.project, "company")
    currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
    # Separate savepoints prevent notification/period failures from corrupting
    # the life-to-date snapshot or leaving partially created alert records.
    frappe.db.savepoint("budget_position_refresh")
    try:
        if not currency:
            raise ValueError("Project Company or company currency is missing")
        result = calculate_leaf_position(line, company, currency)
        frappe.db.set_value("Budget Line", line.name, {
            **{field:result[key] for key,field in POSITION_FIELDS.items()},
            "position_refresh_status":"Current", "position_as_of":result["calculated_on"],"position_error":None,
        }, update_modified=False)
    except Exception:
        frappe.db.rollback(save_point="budget_position_refresh")
        frappe.db.set_value("Budget Line", line.name, {
            "position_refresh_status":"Error", "position_error":"Budget position calculation failed. See Error Log.",
        }, update_modified=False)
        frappe.log_error(title="Budget position refresh failed")
        return
    frappe.db.savepoint("budget_period_refresh")
    try:
        if get_control_policy(company, line.project) == "Disabled":
            _clear_period(line.name, "Not Calculated")
        elif not _has_current_period(company):
            # A new financial period is configuration, not a failed worker.
            # Keep the life-to-date snapshot and mark period values unavailable.
            _clear_period(line.name, "Review Required")
        else:
            calculate_budget_line_projection(line, persist=True)
    except Exception:
        frappe.db.rollback(save_point="budget_period_refresh")
        _clear_period(line.name, "Review Required")
        frappe.log_error(title="Budget period projection refresh failed")
    # No source identifiers or financial values are sent to other users.
    frappe.publish_realtime("qorg_budget_position_updated", {"budget_line":line.name},
                            doctype="Budget Line", docname=line.name, after_commit=True)


def _project_names(company):
    return frappe.get_all("Project", filters={"company":company}, pluck="name")


def refresh_scope(doc, method=None):
    """Configuration changes affect every relevant line, not just open forms."""
    if not _ready():
        return
    old = doc.get_doc_before_save()
    if doc.doctype == "Budget Control Settings":
        # A global rule switch or mode can change recognition for all companies.
        mark_lines(frappe.get_all("Budget Line", filters={"is_group":0}, pluck="name"))
        return
    if doc.doctype == "Project":
        if old and not any(doc.get(f) != old.get(f) for f in
                           ("company","qorg_budget_control_policy","qorg_default_budget_period")):
            return
        projects = {doc.name}
    else:
        if doc.doctype == "Account" and (not old or not any(doc.get(f) != old.get(f) for f in
                ("company","parent_account","root_type","account_type","disabled","is_group"))):
            return
        companies = {d.get("company") for d in (doc,old) if d and d.get("company")}
        projects = {p for c in companies for p in _project_names(c)}
    if projects:
        # Configuration saves are infrequent. Invalidate in the same source
        # transaction; only the costly computations are deferred.
        names = frappe.get_all("Budget Line", filters={"project":["in",sorted(projects)],"is_group":0},
                               pluck="name")
        mark_lines(names)


def refresh_all(page_length=500):
    """Daily reconciliation + settings refresh, including legacy rows."""
    start = 0
    while True:
        names = frappe.get_all("Budget Line", filters={"is_group":0}, pluck="name",
                               order_by="name asc", start=start, page_length=page_length)
        if not names:
            break
        mark_lines(names)
        # This entry point is a background job, never a document hook.
        # Release each page's locks and dispatch its committed work promptly.
        frappe.db.commit()
        start += len(names)


def enqueue_initial_refresh():
    """After migration, backfill all existing detailed lines without opening them."""
    if frappe.db.exists("DocType", "Budget Line") and frappe.get_meta("Budget Line").has_field("position_refresh_status"):
        frappe.db.set_value("Budget Line", {"is_group":1}, "position_refresh_status", "Not Applicable", update_modified=False)
        frappe.enqueue("qorg.qorg.finance_period_control.budget_refresh.refresh_all", queue="long",
                       enqueue_after_commit=True)


def retry_pending(page_length=500):
    """No fixed first-page ceiling, and no Error retry storm (daily retries errors)."""
    if not _ready():
        return
    last = None
    while True:
        filters = {"is_group":0,"position_refresh_status":"Pending"}
        if last:
            filters["name"] = [">",last]
        rows = frappe.get_all("Budget Line", filters=filters, fields=["name","position_refresh_token"],
                              order_by="name asc", page_length=page_length)
        if not rows:
            break
        for row in rows:
            if row.position_refresh_token:
                frappe.enqueue(REFRESH_METHOD, queue="short", budget_line=row.name,
                               revision=row.position_refresh_token)
            else:
                mark_lines({row.name})
        last = rows[-1].name
