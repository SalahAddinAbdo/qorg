import frappe
from frappe import _
class EmployeeAdvanceTravelMixin:
 def validate(self):
  super().validate()
  if not self.qorg_travel_request:return
  request=frappe.get_doc("Travel Request",self.qorg_travel_request)
  if self.employee!=request.employee or self.company!=request.company:frappe.throw(_("Travel Request employee and company must match Employee Advance."))
  if self.advance_amount>request.qorg_employee_advance+0.01:frappe.throw(_("Employee Advance exceeds current travel advance eligibility."))
class ExpenseClaimTravelMixin:
 def validate(self):
  super().validate()
  if not self.qorg_travel_request:return
  request=frappe.get_doc("Travel Request",self.qorg_travel_request)
  if self.employee!=request.employee or self.company!=request.company:frappe.throw(_("Travel Request employee and company must match Expense Claim."))
  allowed={row.name for row in frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name},fields=["name"])}
  for row in self.advances or []:
   if row.employee_advance not in allowed:frappe.throw(_("Advance {0} does not belong to Travel Request {1}.").format(row.employee_advance,request.name))
