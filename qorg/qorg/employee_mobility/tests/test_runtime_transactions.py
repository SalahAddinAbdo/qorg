import frappe
from frappe.tests import IntegrationTestCase
class TestMobilityRuntime(IntegrationTestCase):
 def test_required_standard_meta(self):
  for doctype in ("Travel Request","Employee Advance","Expense Claim","Payment Entry","Vehicle","Vehicle Log","Asset Maintenance","Asset Repair","Attendance Request"):
   self.assertTrue(frappe.db.exists("DocType",doctype),doctype)
 def test_owned_doctypes_are_standard(self):
  for doctype in ("Employee Time Permission","Travel Report","Vehicle Request","Vehicle Trip","Vehicle Inspection","Trip Feedback","Driver Profile","Inspection Template"):
   self.assertFalse(frappe.get_meta(doctype).custom,doctype)
 def test_workflows_registered(self):
  for name in ("Time Permission","Travel Request Flow","Travel Report Flow","Vehicle Request Flow","Vehicle Trip Flow","Vehicle Inspection Flow","Trip Feedback Flow"):
   self.assertTrue(frappe.db.exists("Workflow",name),name)
 def test_notifications_registered(self):
  for name in ("Time Approval","Time Result","Time Exception","Time Action","Travel Approval","Travel Ready","Report Due","Settlement Due","Fleet Approval","Trip Overdue","Unsafe Vehicle","Low Rating","Vehicle Assignment","Feedback Request"):
   self.assertTrue(frappe.db.exists("Notification",name),name)
