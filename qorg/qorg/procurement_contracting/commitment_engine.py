import frappe
from frappe.utils import flt, nowdate
STAGES={"Requested":"requested","Reserved":"reserved","Ordered":"ordered","Contracted":"contracted","Accepted":"accepted","Invoiced":"invoiced","Paid":"paid"}


def _single_budget_line(material_request):
    if not material_request:
        return None
    meta = frappe.get_meta("Material Request Item")
    if not meta.has_field("budget_line"):
        return None
    values = frappe.get_all("Material Request Item", filters={"parent": material_request, "parenttype": "Material Request"}, pluck="budget_line")
    values = {value for value in values if value}
    return next(iter(values)) if len(values) == 1 else None

def rebuild_ledger(doc):
    totals={v:0 for v in STAGES.values()}
    for row in doc.entries:
        field=STAGES.get(row.stage)
        if field: totals[field]+=flt(row.amount)*(1 if row.direction=="Increase" else -1)
    for field,value in totals.items(): doc.set(field,value)

def record(process, stage, reference_doctype, reference_name, amount,
           direction="Increase", remarks=None, budget_line=None):
    if stage not in STAGES or direction not in ("Increase", "Decrease"):
        frappe.throw("Invalid commitment stage or direction.")
    if not frappe.db.get_value("Procurement Process", process, "name", for_update=True):
        frappe.throw("Procurement Process not found.")
    name = frappe.db.get_value("Commitment Ledger", {"procurement_process": process}, "name", for_update=True)
    if not name and direction == "Decrease":
        return None
    ledger = frappe.get_doc("Commitment Ledger", name) if name else frappe.new_doc("Commitment Ledger")
    if not name:
        p = frappe.get_doc("Procurement Process", process)
        ledger.update({"company": p.company, "project": p.project, "currency": p.currency,
                       "procurement_process": p.name, "material_request": p.material_request,
                       "budget_line": budget_line or _single_budget_line(p.material_request)})
    events = [row for row in ledger.entries or []
              if row.reference_doctype == reference_doctype and row.reference_name == reference_name
              and row.stage == stage]
    if any(row.direction == direction for row in events):
        return ledger.name
    if direction == "Decrease":
        original = next((row for row in events if row.direction == "Increase"), None)
        if original is None:
            return ledger.name
        amount = original.amount
    if flt(amount) < 0:
        frappe.throw("Commitment amount cannot be negative.")
    if budget_line and not ledger.get("budget_line"):
        ledger.budget_line = budget_line
    ledger.append("entries", {"stage": stage, "posting_date": nowdate(),
                              "reference_doctype": reference_doctype, "reference_name": reference_name,
                              "amount": amount, "direction": direction, "remarks": remarks})
    rebuild_ledger(ledger)
    ledger.save(ignore_permissions=True)
    return ledger.name
