import frappe
from frappe.model.document import Document
from frappe.utils import cint

from qorg.qorg.experience.cache import clear_experience_cache


class ExperienceSettings(Document):
    def validate(self):
        from qorg.qorg.experience.page_presentation import validate_page_rows
        validate_page_rows(self)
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
