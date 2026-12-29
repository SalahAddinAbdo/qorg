from __future__ import annotations
from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled

import frappe
from frappe import _
from frappe.utils import flt

EPSILON = 0.000001
ISSUE_PURPOSES = {"Material Issue", "Material Transfer"}


def issued(material_request_item, current=""):
    """Net issue in stock UOM, tracing returns to their original issue row."""
    return flt(frappe.db.sql("""
        select coalesce(sum(
            case when ifnull(se.custom_return_against_stock_entry, '') = ''
                 then abs(sed.transfer_qty) else -abs(sed.transfer_qty) end
        ), 0)
        from `tabStock Entry Detail` sed
        join `tabStock Entry` se on se.name = sed.parent
        left join `tabStock Entry Detail` original
          on original.name = sed.custom_return_against_stock_entry_detail
          and original.parent = se.custom_return_against_stock_entry
        where se.docstatus = 1 and se.name != %s
          and ((se.purpose in ('Material Issue','Material Transfer')
                and ifnull(se.custom_return_against_stock_entry,'') = ''
                and sed.material_request_item = %s)
               or (ifnull(se.custom_return_against_stock_entry,'') != ''
                   and original.material_request_item = %s))
    """, (current, material_request_item, material_request_item))[0][0])


SOURCE_FIELDS = ["name", "parent", "item_code", "qty", "transfer_qty", "stock_uom",
                 "s_warehouse", "t_warehouse", "batch_no", "serial_no", "material_request_item"]


def _original_detail(row, parent_stock_entry):
    detail_name = row.get("custom_return_against_stock_entry_detail")
    if detail_name:
        original = frappe.db.get_value("Stock Entry Detail", detail_name, SOURCE_FIELDS, as_dict=True)
        if not original or original.parent != parent_stock_entry:
            frappe.throw(_("Row {0}: original Stock Entry Detail does not belong to the selected Stock Entry.").format(row.idx))
        return original
    matches = frappe.get_all("Stock Entry Detail", filters={"parent": parent_stock_entry, "item_code": row.item_code},
                             fields=SOURCE_FIELDS, limit=2)
    if len(matches) != 1:
        frappe.throw(_("Row {0}: select Return Against Stock Entry Detail because the original entry has multiple matching rows.").format(row.idx))
    row.custom_return_against_stock_entry_detail = matches[0].name
    return matches[0]


def _request(name, company, purpose):
    request = frappe.db.get_value("Material Request", name,
        ["docstatus", "status", "company", "material_request_type"], as_dict=True)
    if not request or request.docstatus != 1 or request.status == "Stopped":
        frappe.throw(_("Material Request {0} must be submitted and open before issue.").format(name))
    if request.company != company or request.material_request_type != purpose:
        frappe.throw(_("Material Request {0} must match the Company and Stock Entry purpose.").format(name))


def _lock(doc):
    # Serialize remaining quantity checks on submission, not when saving a draft.
    source = doc.get("custom_return_against_stock_entry")
    if source:
        frappe.db.get_value("Stock Entry", source, "name", for_update=True)
    requests = {doc.get("custom_material_request")} | {row.get("material_request") for row in doc.get("items")}
    for name in sorted(n for n in requests if n):
        frappe.db.get_value("Material Request", name, "name", for_update=True)
    for name in sorted({row.get("material_request_item") for row in doc.get("items")} - {None, ""}):
        frappe.db.get_value("Material Request Item", name, "name", for_update=True)


def validate_stock_entry(doc, method=None):
    enabled = company_gate_enabled(doc, "enable_inventory_acceptance_controls")
    parent = doc.get("custom_return_against_stock_entry")
    if not enabled and not parent:
        return
    if method == "before_submit":
        _lock(doc)
    if enabled:
        _validate_activity(doc.get("project"), doc.get("custom_workplan_activity"))
    material_request = doc.get("custom_material_request")
    if parent:
        source = frappe.get_doc("Stock Entry", parent)
        source.check_permission("read")
        expected = {"Material Issue": "Material Receipt", "Material Transfer": "Material Transfer"}.get(source.purpose)
        if source.docstatus != 1 or source.company != doc.company or expected != doc.purpose or source.get("custom_return_against_stock_entry"):
            frappe.throw(_("Return must reverse a submitted original issue or transfer in the same Company."))
    elif enabled and material_request and doc.purpose in ISSUE_PURPOSES:
        _request(material_request, doc.company, doc.purpose)

    pending_requests = {}
    pending_returns = {}
    for row in doc.get("items"):
        quantity = abs(flt(row.transfer_qty))
        if parent:
            original = _original_detail(row, parent)
            if original.item_code != row.item_code or original.stock_uom != row.stock_uom:
                frappe.throw(_("Row {0}: return item and stock UOM must match the original Stock Entry Detail.").format(row.idx))
            if source.purpose == "Material Transfer" and row.s_warehouse != original.t_warehouse:
                frappe.throw(_("Row {0}: return must originate from the receiving warehouse of the original transfer.").format(row.idx))
            if row.get("material_request_item") or row.get("material_request"):
                frappe.throw(_("Row {0}: use Return Against Stock Entry Detail, not a new Material Request link on a return.").format(row.idx))
            prior = flt(frappe.db.sql("""
                select coalesce(sum(abs(sed.transfer_qty)), 0)
                from `tabStock Entry Detail` sed
                join `tabStock Entry` se on se.name = sed.parent
                where se.docstatus = 1 and se.custom_return_against_stock_entry = %s
                  and se.name != %s and sed.custom_return_against_stock_entry_detail = %s
            """, (parent, doc.name or "", original.name))[0][0])
            pending_returns[original.name] = pending_returns.get(original.name, 0) + quantity
            if prior + pending_returns[original.name] > abs(flt(original.transfer_qty)) + EPSILON:
                frappe.throw(_("Row {0}: return quantity exceeds the original issued stock quantity.").format(row.idx))
            if original.batch_no and row.get("batch_no") and row.batch_no != original.batch_no:
                frappe.throw(_("Row {0}: Batch Number must match the original issue.").format(row.idx))
            if original.serial_no and row.get("serial_no") and not set(row.serial_no.split()).issubset(set(original.serial_no.split())):
                frappe.throw(_("Row {0}: Serial Numbers must belong to the original issue.").format(row.idx))
        elif enabled and doc.purpose in ISSUE_PURPOSES:
            if not row.get("material_request_item"):
                if material_request or row.get("material_request"):
                    frappe.throw(_("Row {0}: select the Material Request Item to track issue quantities.").format(row.idx))
                continue
            item = frappe.db.get_value("Material Request Item", row.material_request_item,
                ["parent", "item_code", "stock_uom", "stock_qty"], as_dict=True)
            if not item or item.parent != row.get("material_request") or (material_request and item.parent != material_request) or item.item_code != row.item_code or item.stock_uom != row.stock_uom:
                frappe.throw(_("Row {0}: Material Request Item must match its request, item and stock UOM.").format(row.idx))
            _request(item.parent, doc.company, doc.purpose)
            pending_requests[row.material_request_item] = pending_requests.get(row.material_request_item, 0) + quantity
            if issued(row.material_request_item, doc.name or "") + pending_requests[row.material_request_item] > flt(item.stock_qty) + EPSILON:
                frappe.throw(_("Row {0}: exceeds approved Material Request stock quantity.").format(row.idx))


def update_material_request(doc, method=None):
    parent = doc.get("custom_return_against_stock_entry")
    if not parent and not company_gate_enabled(doc, "enable_inventory_acceptance_controls"):
        return
    names = {doc.get("custom_material_request")}
    for row in doc.get("items"):
        if row.get("material_request"):
            names.add(row.material_request)
        if parent and row.get("custom_return_against_stock_entry_detail"):
            source = frappe.db.get_value("Stock Entry Detail", row.custom_return_against_stock_entry_detail, "material_request")
            if source:
                names.add(source)
    for name in sorted(n for n in names if n):
        if frappe.db.get_value("Material Request", name, "material_request_type") != "Material Issue":
            continue
        rows = frappe.get_all("Material Request Item", filters={"parent": name}, fields=["name", "stock_qty"])
        values = [max(issued(row.name), 0) for row in rows]
        status = "Fully Issued" if rows and all(values[i] >= flt(rows[i].stock_qty) - EPSILON for i in range(len(rows))) else "Partially Issued" if any(values) else "Not Issued"
        frappe.db.set_value("Material Request", name, "custom_issue_status", status, update_modified=False)


def guard_cancel_stock_entry(doc, method=None):
    frappe.db.get_value("Stock Entry", doc.name, "name", for_update=True)
    if frappe.db.exists("Stock Entry", {"docstatus": 1, "custom_return_against_stock_entry": doc.name}):
        frappe.throw(_("Cancel submitted return entries before cancelling the original Stock Entry."))
    if frappe.db.exists("Stock Handover", {"stock_entry": doc.name, "docstatus": 1}):
        frappe.throw(_("Cancel the submitted Stock Handover before cancelling its Stock Entry."))


def _validate_activity(project, activity):
    if not activity:
        return
    if not frappe.db.exists("Project Workplan Activity", activity):
        frappe.throw(_("Activity Reference {0} does not exist.").format(activity))
    activity_project = frappe.db.get_value("Project Workplan Activity", activity, "project")
    if project and activity_project and activity_project != project:
        frappe.throw(_("Activity Reference must belong to Project {0}.").format(project))


def validate_material_request_activity(doc, method=None):
    if not company_gate_enabled(doc, "enable_project_results_framework"):
        return
    if getattr(doc, "material_request_type", None) != "Material Issue":
        return
    _validate_activity(getattr(doc, "project", None), getattr(doc, "custom_workplan_activity", None))
