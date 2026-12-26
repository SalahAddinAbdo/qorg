import frappe
from frappe import _
from frappe.model.document import Document
class TripFeedback(Document):
 def validate(self):
  trip=frappe.get_doc("Vehicle Trip",self.vehicle_trip)
  if trip.docstatus!=1 or trip.trip_status!="Closed" or self.reviewer not in {r.employee for r in trip.passengers or []}:frappe.throw(_("Feedback is limited to employee passengers of a closed trip."))
  self.vehicle,self.driver=trip.vehicle,trip.driver
  self.reviewer_user=frappe.db.get_value("Employee",self.reviewer,"user_id")
  if not self.items:frappe.throw(_("Add at least one Feedback Item."))
  total=sum(row.weight or 0 for row in self.items)
  if abs(total-100)>0.001:frappe.throw(_("Feedback weights must equal 100%. Current total: {0}; difference: {1}.").format(total,100-total))
  score=0
  for row in self.items:
   if row.weight is None or row.weight<0:frappe.throw(_("Feedback weights cannot be negative."))
   if not row.rating and self.docstatus==0:continue
   if row.rating<1 or row.rating>5:frappe.throw(_("Rating must be between 1 and 5 in row {0}.").format(row.idx))
   row.weighted_score=(row.rating*row.weight)/100;score+=row.weighted_score
  if any(not row.rating for row in self.items):
   self.overall_rating=0;self.follow_up_required=0;return
  self.overall_rating=score
  threshold=frappe.db.get_single_value("Fleet Settings","rating_threshold") or 3
  self.follow_up_required=1 if self.safety_incident or score<threshold else 0
 def before_submit(self):
  if any(not row.rating for row in self.items):frappe.throw(_("Complete every feedback rating before submission."))
 def before_insert(self):
  frappe.db.get_value("Vehicle Trip",self.vehicle_trip,"name",for_update=True)
  if frappe.db.exists("Trip Feedback",{"vehicle_trip":self.vehicle_trip,"reviewer":self.reviewer,"docstatus":["<",2]}):frappe.throw(_("Feedback already exists for this reviewer and trip."))
