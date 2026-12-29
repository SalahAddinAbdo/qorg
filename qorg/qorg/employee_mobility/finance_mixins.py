import frappe
from frappe import _
from frappe.utils import flt
from .travel_state import is_open_submitted
from .travel_finance import _advance_limits, employee_costs, _validate_report


def _travel(doc):
    name=doc.get("qorg_travel_request")
    if not name:return None
    frappe.db.get_value("Travel Request",name,"name",for_update=True)
    request=frappe.get_doc("Travel Request",name)
    if doc.employee!=request.employee or doc.company!=request.company:
        frappe.throw(_("Travel Request employee and company must match the financial document."))
    if not is_open_submitted(request):
        frappe.throw(_("Finance documents require an open submitted Travel Request."))
    return request


class EmployeeAdvanceTravelMixin:
    def validate(self):
        super().validate()
        request=_travel(self)
        if not request:return
        if request.qorg_returned and self.is_new():frappe.throw(_("Cannot create a new advance after return."))
        rows=frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"currency":self.currency,"name":["!=",self.name or ""],"docstatus":["<",2]},pluck="name")
        if rows:frappe.throw(_("A travel advance already exists in this currency."))
        limit=flt(_advance_limits(request).get(self.currency))
        if flt(self.advance_amount)<=0 or flt(self.advance_amount)>limit+0.005:
            frappe.throw(_("Employee Advance exceeds approved travel eligibility in this currency."))


class ExpenseClaimTravelMixin:
    def validate(self):
        super().validate()
        request=_travel(self)
        if not request:return
        if not request.qorg_returned:frappe.throw(_("Travel must be returned before creating an Expense Claim."))
        _validate_report(request,self.get("qorg_travel_report"))
        if self.get("approval_status")!="Rejected" and frappe.db.exists("Expense Claim",{"qorg_travel_request":request.name,"currency":self.currency,"name":["!=",self.name or ""],"docstatus":["<",2],"status":["!=","Rejected"]}):
            frappe.throw(_("An active travel Expense Claim already exists in this currency."))
        allowed={row.name for row in frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"employee":self.employee,"company":self.company,"currency":self.currency,"docstatus":1},fields=["name"])}
        for row in self.advances or []:
            if row.employee_advance not in allowed:frappe.throw(_("Advance {0} does not belong to this travel and currency.").format(row.employee_advance))
        if self.docstatus == 1 and self.get("approval_status") == "Approved":
            from .travel_finance import validate_payment_allocations
            validate_payment_allocations(self)
        limits={r.name:(r,amount) for r,amount in employee_costs(request)}
        seen=set()
        for row in self.expenses or []:
            key=row.get("qorg_travel_cost_row")
            if not key or key not in limits or key in seen:
                frappe.throw(_("Use the Travel Request to create the claim with unique approved cost references."))
            seen.add(key)
            cost,limit=limits[key]
            if cost.qorg_currency!=self.currency or cost.expense_type!=row.expense_type or flt(row.sanctioned_amount)>limit+0.005:
                frappe.throw(_("Expense Claim row exceeds or differs from its approved travel cost."))
        if self.get("approval_status")!="Rejected" and self.meta.has_field("custom_cost_distributions"):
            from .cost_distribution import sync_claim
            sync_claim(self,request)
