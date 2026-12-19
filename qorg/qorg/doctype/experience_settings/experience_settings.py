import frappe
from frappe.model.document import Document
from frappe.utils import cint

from qorg.qorg.experience.cache import clear_experience_cache


class ExperienceSettings(Document):
    def validate(self):
        from qorg.qorg.experience.page_presentation import validate_page_rows
        validate_page_rows(self)
        if cint(self.get('my_work_page_cards_managed')):
            from qorg.qorg.experience.page_content_reconciliation import reconcile_my_work
            audit = reconcile_my_work(
                [row.as_dict() for row in (self.get('my_work_page_metrics') or [])],
                {field: self.get(field) for field in (
                    'my_work_show_workflow', 'my_work_show_tasks', 'my_work_show_overdue',
                    'my_work_show_alerts', 'my_work_show_current_user_documents',
                    'my_work_show_owned_drafts')})
            if not audit['ready_for_native_card_retirement']:
                frappe.throw('My Work card migration requires explicit coverage of all registered work indicators. Review the read-only reconciliation report first.')
        ttl = cint(self.cache_ttl)
        if ttl < 60 or ttl > 300:
            frappe.throw("Configuration Cache Duration must be between 60 and 300 seconds.")
        depth = cint(self.max_inheritance_depth)
        if depth < 1 or depth > 10:
            frappe.throw("Maximum Profile Inheritance Depth must be between 1 and 10.")
        if self.default_device_class not in {"Desktop", "Tablet", "Mobile"}:
            frappe.throw("Default Device Class must be Desktop, Tablet, or Mobile.")
        if self.default_profile:
            if not frappe.db.exists("Experience Profile", self.default_profile):
                frappe.throw("Default Experience Profile does not exist.")
            status, enabled = frappe.db.get_value("Experience Profile", self.default_profile, ["status", "enabled"])
            if status != "Active" or not cint(enabled):
                frappe.throw("Default Experience Profile must be active.")

    def on_update(self):
        clear_experience_cache(doctype=self.doctype, name=self.name)
