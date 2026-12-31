"""One native Purchase Order per approved Framework Call Off.

The call-off reserves the framework ceiling; posting and cancellation of orders
continues through ERPNext and the existing Budget Line event pipeline.
"""
import frappe
from frappe import _
from frappe.utils import flt, getdate
from .contract_engine import lock_framework, validate_framework_call_off

FIELD = "custom_framework_call_off"


def _locked_call_off(name):
    # Same lock order as call-off submission/cancellation: agreement first.
    agreement_name = frappe.db.get_value("Framework Call Off", name, "framework_agreement")
    if not agreement_name:
        frappe.throw(_("Framework Call Off does not exist."))
    agreement = lock_framework(agreement_name)
    call_off = frappe.get_doc("Framework Call Off", name, for_update=True)
    if call_off.framework_agreement != agreement.name:
        frappe.throw(_("Framework Call Off changed. Reload the document."))
    return call_off, agreement


def validate_order(doc, method=None):
    name = doc.get(FIELD)
    old = doc.get_doc_before_save() if not doc.is_new() else None
    if old and old.get(FIELD) and old.get(FIELD) != name:
        frappe.throw(_("Cancel or delete this Purchase Order before changing its Framework Call Off."))
    if not name:
        return
    call_off, agreement = _locked_call_off(name)
    call_off.check_permission("read")
    agreement.check_permission("read")
    if call_off.docstatus != 1 or call_off.status not in ("Validated", "Purchase Order Created"):
        frappe.throw(_("Select a submitted Framework Call Off that is open for ordering."))
    validate_framework_call_off(call_off)
    if call_off.purchase_order and call_off.purchase_order != doc.name:
        frappe.throw(_("This Framework Call Off already has a linked Purchase Order."))
    if (doc.company, doc.supplier, doc.currency) != (call_off.company, call_off.supplier, call_off.currency):
        frappe.throw(_("Purchase Order company, supplier and currency must match the Framework Call Off."))
    if not getdate(call_off.call_off_date) <= getdate(doc.transaction_date) <= getdate(agreement.valid_to):
        frappe.throw(_("Purchase Order date must be on or after the Call Off date and within framework validity."))
    for row in doc.get("items") or []:
        if call_off.project and (row.get("project") or doc.get("project")) != call_off.project:
            frappe.throw(_("Purchase Order project must match the Framework Call Off."))
        mr = row.get("material_request")
        if not mr and row.get("material_request_item"):
            mr = frappe.db.get_value("Material Request Item", row.material_request_item, "parent")
        if (mr or None) != (call_off.material_request or None):
            frappe.throw(_("Every Purchase Order row must match the Call Off Material Request, if specified."))
    # Do not leave a hidden unused part of the approved reservation: adjust the
    # call-off through its own cancel/recreate cycle when the order total differs.
    precision = doc.precision("grand_total")
    if flt(doc.grand_total, precision) != flt(call_off.amount, precision):
        frappe.throw(_("Purchase Order Grand Total must equal the approved Framework Call Off amount."))
    return call_off, agreement


def link_order(doc, method=None):
    if not doc.get(FIELD) or doc.docstatus == 2:
        return
    call_off, _agreement = _locked_call_off(doc.get(FIELD))
    if call_off.purchase_order and call_off.purchase_order != doc.name:
        frappe.throw(_("This Framework Call Off already has a linked Purchase Order."))
    frappe.db.set_value("Framework Call Off", call_off.name,
                        {"purchase_order": doc.name, "status": "Purchase Order Created"})


def release_order(doc, method=None):
    if not doc.get(FIELD):
        return
    call_off, _agreement = _locked_call_off(doc.get(FIELD))
    if call_off.purchase_order == doc.name and call_off.docstatus == 1:
        frappe.db.set_value("Framework Call Off", call_off.name,
                            {"purchase_order": None, "status": "Validated"})


@frappe.whitelist(methods=["POST"])
def make_purchase_order(source_name):
    call_off, agreement = _locked_call_off(source_name)
    call_off.check_permission("read")
    agreement.check_permission("read")
    frappe.has_permission("Purchase Order", ptype="create", throw=True)
    if call_off.docstatus != 1 or call_off.purchase_order or call_off.status != "Validated":
        frappe.throw(_("Select a submitted Framework Call Off without a linked Purchase Order."))
    validate_framework_call_off(call_off)
    if call_off.material_request:
        from erpnext.stock.doctype.material_request.material_request import make_purchase_order as map_request
        request = frappe.get_doc("Material Request", call_off.material_request)
        request.check_permission("read")
        order = map_request(request.name, args={"supplier":call_off.supplier})
        if call_off.project:
            from .material_request import material_request_row_project
            source_rows = {row.name: row for row in request.get("items") or []}
            order.set("items", [
                row for row in order.items
                if material_request_row_project(request, source_rows.get(row.get("material_request_item"), row)) == call_off.project
            ])
        if not order.items:
            frappe.throw(_("No open Material Request items match this Call Off."))
    else:
        order = frappe.new_doc("Purchase Order")
    order.update({FIELD:call_off.name, "company":call_off.company, "supplier":call_off.supplier,
                  "currency":call_off.currency, "project":call_off.project})
    source_method = frappe.db.get_value("Procurement Process", agreement.procurement_process, "procurement_method")
    if call_off.material_request:
        source_method = frappe.db.get_value("Material Request", call_off.material_request, "custom_procurement_method")
    if source_method and frappe.db.get_value("Procurement Method", source_method, "procurement_mode") == "Framework":
        order.qorg_procurement_method = source_method
    return order
