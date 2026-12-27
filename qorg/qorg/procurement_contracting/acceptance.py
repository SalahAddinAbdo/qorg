"""Acceptance is measured in PO transaction currency, before tax."""
import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.enterprise_foundation.feature_gates import procurement_gate_enabled


def process_for_order(order):
    award = frappe.db.get_value("Award Decision", {"purchase_order": order.name, "docstatus": 1, "decision": "Approved"}, "procurement_process")
    if award:
        return award
    requests = {row.material_request for row in (order.get("items") or []) if row.material_request}
    processes = {frappe.db.get_value("Procurement Process", {"material_request": name}, "name") for name in requests}
    processes.discard(None)
    # Ambiguous mixed-process orders cannot use one acceptance pool.
    if len(processes) > 1:
        frappe.throw(_("Purchase Order spans multiple procurement processes; use separate orders for acceptance."))
    return next(iter(processes), None)


def accepted_total(order, exclude=None):
    rows = frappe.db.sql(
        """select accepted_amount from `tabProcure Acceptance`
        where purchase_order=%s and docstatus=1 and accepted=1 and name!=%s for update""",
        (order, exclude or ""),
    )
    return sum(flt(row[0]) for row in rows)


def invoiced_total(order, exclude=None):
    rows = frappe.db.sql(
        """select i.net_amount, p.currency from `tabPurchase Invoice Item` i
        inner join `tabPurchase Invoice` p on p.name=i.parent
        where i.purchase_order=%s and p.docstatus=1 and p.name!=%s for update""",
        (order.name, exclude or ""),
    )
    if any(currency != order.currency for _, currency in rows):
        frappe.throw(_("Existing invoice currency differs from the purchase order; review the acceptance balance before proceeding."))
    return sum(flt(amount) for amount, _ in rows)


def lock_order(name):
    if not frappe.db.get_value("Purchase Order", name, "name", for_update=True):
        frappe.throw(_("Purchase Order does not exist."))
    return frappe.get_doc("Purchase Order", name)


def requires_acceptance(ptype, settings):
    return (
        ptype in ("Services", "Consultancy") and settings.qorg_require_acceptance_before_service_invoice
        or ptype == "Works" and settings.qorg_require_certification_before_works_invoice
    )


def validate_acceptance_source(doc):
    if not doc.purchase_order or not doc.procurement_process:
        return
    order = lock_order(doc.purchase_order)
    process = frappe.get_doc("Procurement Process", doc.procurement_process)
    if order.docstatus != 1 or process_for_order(order) != process.name:
        frappe.throw(_("Acceptance must reference a submitted order belonging to the selected procurement process."))
    if order.company != process.company or order.currency != process.currency:
        frappe.throw(_("Purchase order and procurement process must use the same company and currency."))
    if doc.accepted and accepted_total(order.name, doc.name) + flt(doc.accepted_amount) - flt(order.net_total) > 0.000001:
        frappe.throw(_("Cumulative acceptance cannot exceed the purchase order net total before tax."))


def before_cancel_acceptance(doc):
    if not doc.accepted:
        return
    order = lock_order(doc.purchase_order)
    if not procurement_gate_enabled(order, "enforce_receipt_and_acceptance_controls"):
        return
    settings = frappe.get_single("Buying Settings")
    ptype = frappe.db.get_value("Procurement Process", doc.procurement_process, "procurement_type")
    if requires_acceptance(ptype, settings) and invoiced_total(order) - accepted_total(order.name, doc.name) > 0.000001:
        frappe.throw(_("Reverse the dependent invoice amounts before cancelling this acceptance."))


def validate_purchase_invoice(doc, method=None):
    if not procurement_gate_enabled(doc, "enforce_receipt_and_acceptance_controls") or doc.get("is_return"):
        return
    settings = frappe.get_single("Buying Settings")
    for name in sorted({row.purchase_order for row in (doc.get("items") or []) if row.purchase_order}):
        order = lock_order(name)
        process = process_for_order(order)
        if not process:
            continue
        ptype = frappe.db.get_value("Procurement Process", process, "procurement_type")
        rows = [row for row in (doc.get("items") or []) if row.purchase_order == name]
        if ptype == "Goods" and settings.qorg_require_receipt_before_goods_invoice and any(not row.purchase_receipt for row in rows):
            frappe.throw(_("Purchase Receipt is required before invoicing goods for Purchase Order {0}").format(name))
        if requires_acceptance(ptype, settings):
            if doc.currency != order.currency:
                frappe.throw(_("Invoices under acceptance control must use the Purchase Order currency."))
            available = accepted_total(name) - invoiced_total(order, doc.name)
            if sum(flt(row.net_amount) for row in rows) - available > 0.000001:
                frappe.throw(_("Invoice exceeds the unbilled approved acceptance for Purchase Order {0}.").format(name))
