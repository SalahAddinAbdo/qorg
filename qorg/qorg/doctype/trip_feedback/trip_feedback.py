import frappe
from frappe import _
from frappe.model.document import Document
class TripFeedback(Document):
 def validate(self):
  if not self.items:frappe.throw(_("Add at least one Feedback Item."))
  total=sum(row.weight or 0 for row in self.items)
  if abs(total-100)>0.001:frappe.throw(_("Feedback weights must equal 100%. Current total: {0}; difference: {1}.").format(total,100-total))
  score=0
  for row in self.items:
   if row.rating<1 or row.rating>5:frappe.throw(_("Rating must be between 1 and 5 in row {0}.").format(row.idx))
   row.weighted_score=(row.rating*row.weight)/100;score+=row.weighted_score
  self.overall_rating=score
  threshold=frappe.db.get_single_value("Fleet Settings","rating_threshold") or 3
  self.follow_up_required=1 if self.safety_incident or score<threshold else 0
 def before_insert(self):
  if frappe.db.exists("Trip Feedback",{"vehicle_trip":self.vehicle_trip,"reviewer":self.reviewer,"docstatus":["<",2]}):frappe.throw(_("Feedback already exists for this reviewer and trip."))
