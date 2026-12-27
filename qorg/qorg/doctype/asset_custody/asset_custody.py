import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.inventory_asset_custody.asset_control import validate_custody,sync_asset_custody
from qorg.qorg.inventory_asset_custody.custody_lifecycle import validate_issue, link_issue
class AssetCustody(Document):
 def validate(self):
  validate_issue(self);validate_custody(self)
 def before_submit(self):
  frappe.db.get_value("Asset",self.asset,"name",for_update=True);validate_custody(self);validate_issue(self)
  if not self.recipient_declaration: frappe.throw(_("Recipient declaration is required before submitting custody."))
 def on_submit(self): self.db_set("custody_status","Active");link_issue(self,True);sync_asset_custody(self,True)
 def before_cancel(self):
  if self.return_movement:frappe.throw(_("Cancel the Asset return movement before cancelling custody."))
 def on_cancel(self): link_issue(self,False);self.db_set("custody_status","Cancelled");sync_asset_custody(self,False)
