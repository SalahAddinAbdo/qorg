import json
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, today
from qorg.qorg.shared_cost_allocation.validation import validate_rule


class SharedCostAllocationRule(Document):
    def validate(self):
        validate_rule(self)

    def before_update_after_submit(self):
        frappe.throw(_("Submitted allocation rules are immutable. Amend the rule with a new effective date."))

    def before_submit(self):
        frappe.db.get_value("Company", self.company, "name", for_update=True)
        self.supersession_snapshot = None
        if not self.supersedes_rule:
            return
        old = frappe.get_doc("Shared Cost Allocation Rule", self.supersedes_rule, for_update=True)
        if old.docstatus != 1 or old.status != "Active":
            frappe.throw(_("Only a submitted active allocation rule can be superseded."))
        date = getdate(self.change_effective_date)
        if date != getdate(self.effective_from) or date <= getdate(old.effective_from):
            frappe.throw(_("The change date must match the new effective start and follow the previous start."))
        if date > getdate(today()):
            frappe.throw(_("Keep future rule changes in draft until their effective date."))
        if old.effective_to and date > getdate(add_days(old.effective_to, 1)):
            frappe.throw(_("The new rule must not leave a gap after the previous validity period."))
        if frappe.db.exists("Shared Cost Allocation Run", {
            "allocation_rule": old.name, "docstatus": 1,
            "run_status": ["not in", ["Reversed", "Failed"]],
            "period_end": [">=", date]
        }):
            frappe.throw(_("Reverse or cancel overlapping allocation runs before changing this rule."))
        self.supersession_snapshot = json.dumps({"rule": old.name, "effective_to": str(old.effective_to) if old.effective_to else None})

    def on_submit(self):
        self.db_set("status", "Active", update_modified=False)
        if self.supersedes_rule:
            old = frappe.get_doc("Shared Cost Allocation Rule", self.supersedes_rule)
            old.db_set("status", "Superseded", update_modified=False)
            old.db_set("effective_to", add_days(self.change_effective_date, -1), update_modified=False)

    def before_cancel(self):
        frappe.db.get_value("Company", self.company, "name", for_update=True)
        if frappe.db.exists("Shared Cost Allocation Run", {"allocation_rule": self.name, "docstatus": 1}):
            frappe.throw(_("Submitted allocation runs exist for this rule."))
        if frappe.db.exists("Shared Cost Allocation Rule", {"supersedes_rule": self.name, "docstatus": 1}):
            frappe.throw(_("Cancel the successor rule first."))
        if self.supersedes_rule:
            if not self.supersession_snapshot:
                frappe.throw(_("Historical rule has no supersession snapshot. Create a corrective version instead."))
            snapshot = json.loads(self.supersession_snapshot)
            old = frappe.get_doc("Shared Cost Allocation Rule", self.supersedes_rule, for_update=True)
            if snapshot.get("rule") != old.name or old.docstatus != 1 or old.status != "Superseded":
                frappe.throw(_("The predecessor cannot be safely restored."))
            old.db_set({"status": "Active", "effective_to": snapshot["effective_to"]}, update_modified=False)

    def on_cancel(self):
        self.db_set("status", "Cancelled", update_modified=False)
