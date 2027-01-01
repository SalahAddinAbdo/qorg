"""Company-scoped current snapshots and guarded native stock reconciliation."""
import hashlib
import json
import frappe
from frappe import _
from frappe.utils import flt, getdate, get_datetime, now_datetime

SCOPE_FIELDS = ("company", "verification_type", "scope", "warehouse", "asset_location", "project", "funding_source", "cutoff_datetime")
BOOK_FIELDS = ("record_type", "item_code", "asset", "book_warehouse", "book_location", "book_custodian", "book_qty", "valuation_rate")


def snapshot_hash(doc):
    def normalize(row):
        return [round(flt(row.get(f)), 6) if f in ("book_qty", "valuation_rate") else str(row.get(f) or "") for f in BOOK_FIELDS]
    payload = [[get_datetime(doc.get(f)).isoformat(timespec="seconds") if f == "cutoff_datetime" and doc.get(f) else str(doc.get(f) or "") for f in SCOPE_FIELDS], sorted(normalize(row) for row in (doc.get("items") or []))]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def require_count_snapshot(doc):
    if not doc.snapshot_locked or not doc.snapshot_digest or not doc.get("items"):
        frappe.throw(_("Load and lock a valid snapshot before starting or approving a count."))
    if snapshot_hash(doc) != doc.snapshot_digest:
        frappe.throw(_("Snapshot scope, positions and book quantities are immutable."))


def require_complete_counts(doc):
    require_count_snapshot(doc)
    if any(not row.count_confirmed for row in doc.get("items")):
        frappe.throw(_("Confirm every physical count, including zero counts."))
    if doc.recount_required or any(row.resolution_status == "Recount Required" for row in doc.get("items")):
        frappe.throw(_("Complete required recount before submission."))


def validate_verification(doc, method=None):
    previous = doc.get_doc_before_save()
    loading = doc.flags.get("qorg_loading_snapshot")
    if previous and previous.snapshot_locked:
        if not doc.snapshot_locked or doc.snapshot_digest != previous.snapshot_digest:
            frappe.throw(_("A locked snapshot cannot be unlocked or replaced."))
        if previous.snapshot_digest and snapshot_hash(doc) != previous.snapshot_digest:
            frappe.throw(_("Snapshot scope, positions and book quantities are immutable."))
    elif (doc.snapshot_locked or doc.snapshot_digest) and not loading:
        frappe.throw(_("Use Load Snapshot to lock the inventory position."))
    variance = False
    incomplete = False
    recount = False
    for row in (doc.get("items") or []):
        if not row.count_confirmed:
            incomplete = True
            row.variance_qty = row.variance_value = 0
            continue
        if flt(row.counted_qty) < 0 or (row.record_type == "Asset" and flt(row.counted_qty) not in (0, 1)):
            frappe.throw(_("Invalid counted quantity at row {0}.").format(row.idx))
        row.variance_qty = flt(row.counted_qty) - flt(row.book_qty)
        row.variance_value = row.variance_qty * flt(row.valuation_rate)
        if row.record_type == "Asset":
            variance = variance or bool(row.actual_location and row.actual_location != row.book_location or row.actual_custodian and row.actual_custodian != row.book_custodian)
        if row.record_type == "Stock Item":
            variance = variance or bool(row.actual_warehouse and row.actual_warehouse != row.book_warehouse)
        variance = variance or bool(row.variance_qty or row.variance_type)
        recount = recount or row.resolution_status == "Recount Required"
        if row.variance_type in {"Damaged", "Missing"} and not row.incident:
            frappe.throw(_("Incident is required for row {0}.").format(row.idx))
    doc.recount_required = int(recount)
    doc.variance_status = "Not Counted" if incomplete or not (doc.get("items") or []) else ("Variance Found" if variance else "No Variance")
    # Workflow handoffs save a draft; before_submit alone cannot protect them.
    state = doc.get("workflow_state")
    if state != (previous.get("workflow_state") if previous else None):
        if state == "Counting":
            require_count_snapshot(doc)
        elif state in ("Pending Approval", "Approved"):
            require_complete_counts(doc)
    if doc.docstatus == 0:
        doc.approval_status = ("Recount Required" if recount else ("Counting" if incomplete or not doc.get("items") else "Pending Approval")) if doc.snapshot_locked else "Draft"


def validate_scope(doc):
    if not frappe.has_permission("Company", "read", doc=doc.company):
        frappe.throw(_("Company is not permitted."), frappe.PermissionError)
    if doc.verification_type in ("Stock", "Combined"):
        if doc.project or doc.funding_source:
            frappe.throw(_("Stock balances are not project/funding-specific. Use a warehouse-based count or an Assets-only count."))
        if doc.warehouse and not frappe.db.exists("Warehouse", {"name": doc.warehouse, "company": doc.company, "is_group": 0}):
            frappe.throw(_("Choose a leaf warehouse belonging to this Company."))
    if doc.project and frappe.db.get_value("Project", doc.project, "company") != doc.company:
        frappe.throw(_("Project must belong to this Company."))


@frappe.whitelist(methods=["POST"])
def load_snapshot(name):
    doc = frappe.get_doc("Physical Verification", name, for_update=True)
    doc.check_permission("write")
    if doc.docstatus != 0 or doc.snapshot_locked:
        frappe.throw(_("Only an unlocked draft can load a snapshot."))
    validate_scope(doc)
    # Bin and Asset are current-state sources, not historical ledgers.
    doc.cutoff_datetime = now_datetime()
    doc.set("items", [])
    if doc.verification_type in ("Stock", "Combined"):
        filters = {"company": doc.company, "is_group": 0}
        if doc.warehouse:
            filters["name"] = doc.warehouse
        warehouses = frappe.get_list("Warehouse", filters=filters, pluck="name", limit_page_length=0)
        if not warehouses:
            frappe.throw(_("No permitted warehouses in this scope."))
        if set(warehouses) != set(frappe.get_all("Warehouse", filters=filters, pluck="name", limit_page_length=0)):
            frappe.throw(_("You do not have access to every warehouse in the selected scope. Select a permitted leaf warehouse."), frappe.PermissionError)
        bin_filters = {"warehouse": ["in", warehouses]}
        bins = frappe.get_list("Bin", filters=bin_filters, fields=["name", "item_code", "warehouse", "actual_qty", "valuation_rate"], limit_page_length=0)
        if len(bins) != frappe.db.count("Bin", bin_filters):
            frappe.throw(_("You do not have permission to count every stock position in the selected scope."), frappe.PermissionError)
        for b in bins:
            doc.append("items", {"record_type":"Stock Item", "item_code":b.item_code, "book_warehouse":b.warehouse,
                "book_qty":b.actual_qty, "counted_qty":0, "valuation_rate":b.valuation_rate, "count_confirmed":0})
    if doc.verification_type in ("Assets", "Custody", "Combined"):
        filters = {"company":doc.company, "docstatus":1}
        if doc.asset_location:
            filters["location"] = doc.asset_location
        if doc.verification_type == "Custody":
            filters["custodian"] = ["is", "set"]
        if doc.project:
            if not frappe.get_meta("Asset").has_field("project"):
                frappe.throw(_("Asset project scope is unavailable."))
            filters["project"] = doc.project
        if doc.funding_source:
            filters["custom_funding_source"] = doc.funding_source
        assets = frappe.get_list("Asset", filters=filters, fields=["name","location","custodian","gross_purchase_amount"], limit_page_length=0)
        if len(assets) != frappe.db.count("Asset", filters):
            frappe.throw(_("You do not have permission to count every asset in the selected scope."), frappe.PermissionError)
        for a in assets:
            doc.append("items", {"record_type":"Asset","asset":a.name,"book_location":a.location,"book_custodian":a.custodian,
                "book_qty":1,"counted_qty":0,"valuation_rate":a.gross_purchase_amount,"count_confirmed":0})
    if not (doc.get("items") or []):
        frappe.throw(_("No records were found in the selected scope."))
    doc.snapshot_locked = 1
    doc.snapshot_digest = snapshot_hash(doc)
    doc.flags.qorg_loading_snapshot = True
    doc.save()
    return doc


def _stock_rows(doc):
    return [r for r in (doc.get("items") or []) if r.record_type == "Stock Item" and flt(r.variance_qty)]


def _expected_stock(doc):
    if any(r.get("stock_reconciliation") and frappe.db.get_value("Stock Reconciliation", r.stock_reconciliation, "docstatus") != 2 for r in (doc.get("items") or [])):
        frappe.throw(_("A linked stock reconciliation already exists. Review it before generating another."))
    if not doc.snapshot_digest or snapshot_hash(doc) != doc.snapshot_digest:
        frappe.throw(_("This verification has no valid locked snapshot. Use the native reconciliation process after reviewing the historical record."))
    expected = {}
    for r in _stock_rows(doc):
        if not r.count_confirmed or (r.actual_warehouse and r.actual_warehouse != r.book_warehouse):
            frappe.throw(_("Unconfirmed counts or warehouse transfers require separate resolution."))
        if not frappe.db.exists("Warehouse", {"name":r.book_warehouse,"company":doc.company,"is_group":0}):
            frappe.throw(_("Invalid warehouse for the verification Company."))
        item = frappe.db.get_value("Item", r.item_code, ["has_serial_no","has_batch_no"], as_dict=True)
        if not item or item.has_serial_no or item.has_batch_no:
            frappe.throw(_("Serial/batch items require the native reconciliation procedure."))
        row = frappe.db.get_value("Bin", {"item_code":r.item_code,"warehouse":r.book_warehouse}, ["actual_qty","valuation_rate"], as_dict=True, for_update=True)
        if not row or abs(flt(row.actual_qty)-flt(r.book_qty)) > 0.000001 or abs(flt(row.valuation_rate)-flt(r.valuation_rate)) > 0.000001:
            frappe.throw(_("Stock position changed after the snapshot. Recount before reconciliation."))
        if frappe.db.exists("Stock Ledger Entry", {"item_code":r.item_code,"warehouse":r.book_warehouse,"modified":[">",doc.cutoff_datetime]}):
            frappe.throw(_("Stock ledger changed after the snapshot. Recount before reconciliation."))
        key = (r.item_code, r.book_warehouse)
        if key in expected:
            frappe.throw(_("Duplicate stock verification row."))
        expected[key] = (flt(r.counted_qty), flt(r.valuation_rate))
    return expected


@frappe.whitelist()
def get_linked_reconciliation(name):
    source = frappe.get_doc("Physical Verification", name)
    source.check_permission("read")
    rows = frappe.get_list("Stock Reconciliation",
        filters={"custom_qorg_physical_verification": name, "docstatus": ["<", 2]},
        fields=["name", "docstatus"], limit_page_length=1)
    return rows[0] if rows else None


@frappe.whitelist(methods=["POST"])
def create_adjustments(name):
    doc = frappe.get_doc("Physical Verification", name, for_update=True)
    doc.check_permission("write")
    if doc.docstatus != 1:
        frappe.throw(_("Physical Verification must be submitted."))
    if not frappe.has_permission("Stock Reconciliation", "create"):
        frappe.throw(_("Not permitted to create Stock Reconciliation."), frappe.PermissionError)
    existing = frappe.db.get_value("Stock Reconciliation", {"custom_qorg_physical_verification":doc.name,"docstatus":["<",2]}, "name")
    if existing:
        rec = frappe.get_doc("Stock Reconciliation", existing)
        rec.check_permission("read")
        return [{"doctype":rec.doctype,"name":rec.name}]
    expected = _expected_stock(doc)
    if not expected:
        return []
    rec = frappe.new_doc("Stock Reconciliation")
    rec.company = doc.company
    rec.purpose = "Stock Reconciliation"
    timestamp = now_datetime()
    rec.set_posting_time = 1
    rec.posting_date = getdate(timestamp)
    rec.posting_time = str(timestamp.time())
    rec.custom_qorg_physical_verification = doc.name
    for (item, warehouse), (qty, rate) in expected.items():
        rec.append("items", {"item_code":item,"warehouse":warehouse,"qty":qty,"valuation_rate":rate})
    rec.insert()
    return [{"doctype":rec.doctype,"name":rec.name}]


def validate_reconciliation(doc, method=None):
    name = doc.get("custom_qorg_physical_verification")
    previous = doc.get_doc_before_save()
    if previous and previous.get("custom_qorg_physical_verification") and previous.get("custom_qorg_physical_verification") != name:
        frappe.throw(_("The verification source cannot be removed or changed."))
    if not name:
        return
    source = frappe.get_doc("Physical Verification", name, for_update=True)
    source.check_permission("read")
    if source.docstatus != 1 or source.company != doc.company or doc.purpose != "Stock Reconciliation":
        frappe.throw(_("Reconciliation must reference an approved verification in the same Company."))
    if frappe.db.exists("Stock Reconciliation", {"custom_qorg_physical_verification":name,"name":["!=",doc.name or ""],"docstatus":["<",2]}):
        frappe.throw(_("An active reconciliation already exists for this verification."))
    expected = _expected_stock(source)
    actual = {(r.item_code,r.warehouse):(flt(r.qty),flt(r.valuation_rate)) for r in (doc.get("items") or [])}
    if not expected or len(actual) != len((doc.get("items") or [])) or actual != expected:
        frappe.throw(_("Reconciliation items, warehouses, quantities and rates must match the approved count."))
    timestamp = now_datetime()
    if getdate(doc.posting_date) != getdate(timestamp) or not doc.posting_time:
        frappe.throw(_("Generated reconciliation must post on the current date, not a historical date."))
    posted_at = get_datetime(f"{doc.posting_date} {doc.posting_time}")
    if posted_at < get_datetime(source.cutoff_datetime).replace(microsecond=0) or posted_at > timestamp:
        frappe.throw(_("Reconciliation posting time must follow the count snapshot and cannot be in the future."))


def before_cancel_verification(doc):
    if any(r.get("stock_reconciliation") and frappe.db.get_value("Stock Reconciliation", r.stock_reconciliation, "docstatus") != 2 for r in (doc.get("items") or [])) or frappe.db.exists("Stock Reconciliation", {"custom_qorg_physical_verification":doc.name,"docstatus":["<",2]}):
        frappe.throw(_("Cancel or remove the linked reconciliation before cancelling this verification."))
