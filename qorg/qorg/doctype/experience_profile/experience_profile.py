from __future__ import annotations

import re
import frappe
from frappe.model.document import Document
from frappe.utils import cint

from qorg.qorg.experience.registry import get_feature_definition
from qorg.qorg.experience.cache import clear_experience_cache
from qorg.qorg.experience import attention_providers  # noqa: F401


class ExperienceProfile(Document):
    def before_validate(self):
        # Frappe may re-apply User Defaults (including Company) during insert.
        # Only the trusted first-install provisioner sets this transient flag.
        if self.flags.get("qorg_provisioning_site_default") and self.is_site_default:
            self.company = None

    def validate(self):
        self.priority = cint(self.priority)
        if self.priority < 0 or self.priority > 10000:
            frappe.throw("Priority must be between 0 and 10000.")
        if self.is_site_default and self.company:
            frappe.throw("A Site Default profile cannot also be restricted to a Company.")
        self.status = self.status or ("Active" if self.enabled else "Inactive")
        self.enabled = 1 if self.status == "Active" else 0
        self.device_class = self.device_class or "Any"
        self.attention_provider_mode = self.attention_provider_mode or ("Use Configured Rows" if self.attention_providers else "Inherit")
        if self.attention_provider_mode == "Use Configured Rows" and not self.attention_providers:
            self.attention_provider_mode = "Disable All"
        self.version = (self.version or "1.0").strip()
        if not re.fullmatch(r"\d+\.\d+", self.version):
            frappe.throw("Version must use major.minor format, for example 1.0.")
        if self._active_configuration_changed() and not (self.change_note or "").strip():
            frappe.throw("Change Note is required when changing an active profile configuration.")
        self._validate_dates()
        self._validate_site_default()
        self._validate_inheritance()
        self._validate_unique_rows()
        self._validate_modules()
        self._validate_journey_profiles()

    def _active_configuration_changed(self):
        if self.is_new() or self.status != "Active":
            return False
        before = self.get_doc_before_save()
        if not before:
            return False
        scalar_fields = (
            "status", "priority", "company", "is_site_default", "effective_from", "effective_to",
            "inherits_from", "language", "device_class", "landing_workspace", "density", "theme_mode",
            "card_variant", "mobile_layout", "show_mobile_navigation", "show_company_selector",
            "show_quick_actions", "show_open_items", "show_attention_center",
        )
        if any(before.get(fieldname) != self.get(fieldname) for fieldname in scalar_fields):
            return True
        old_provider_mode = before.get("attention_provider_mode") or ("Use Configured Rows" if before.get("attention_providers") else "Inherit")
        if old_provider_mode != self.attention_provider_mode:
            return True
        child_contracts = {
            "roles": ("role",), "users": ("user",),
            "modules": ("enabled", "module_key", "label", "workspace", "feature_key", "sequence", "show_on_mobile"),
            "attention_providers": ("enabled", "provider_key", "sequence", "item_limit"),
        }
        for fieldname, columns in child_contracts.items():
            old = [tuple(row.get(column) for column in columns) for row in before.get(fieldname) or []]
            new = [tuple(row.get(column) for column in columns) for row in self.get(fieldname) or []]
            if old != new:
                return True
        return False

    def _validate_dates(self):
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            frappe.throw("Effective To cannot be before Effective From.")


    def _validate_site_default(self):
        if not (self.is_site_default and self.status == "Active"):
            return
        existing = frappe.db.get_value(
            "Experience Profile",
            {"is_site_default": 1, "status": "Active", "name": ["!=", self.name]},
            "name",
        )
        if existing:
            frappe.throw(f"Only one active Site Default profile is allowed. Existing profile: {existing}.")

    def _validate_inheritance(self):
        if not self.inherits_from:
            return
        if self.inherits_from == self.name:
            frappe.throw("An Experience Profile cannot inherit from itself.")
        visited = {self.name}
        current = self.inherits_from
        depth = 0
        max_depth = max(1, min(cint(frappe.db.get_single_value("Experience Settings", "max_inheritance_depth") or 5), 10))
        while current:
            if current in visited:
                frappe.throw("Experience Profile inheritance contains a cycle.")
            visited.add(current)
            depth += 1
            if depth > max_depth:
                frappe.throw(f"Experience Profile inheritance cannot exceed {max_depth} levels.")
            current = frappe.db.get_value("Experience Profile", current, "inherits_from")

    def _validate_unique_rows(self):
        for fieldname, key in (("roles", "role"), ("users", "user"), ("modules", "module_key"), ("attention_providers", "provider_key"), ("journey_profiles", "journey")):
            values = [row.get(key) for row in self.get(fieldname) or [] if row.get(key)]
            if len(values) != len(set(values)):
                frappe.throw(f"Duplicate values are not allowed in {fieldname}.")

    def _validate_modules(self):
        for row in self.modules or []:
            row.sequence = cint(row.sequence)
            if row.sequence < 0:
                frappe.throw("Experience Profile Module Sequence cannot be negative.")
            if row.feature_key and not get_feature_definition(row.feature_key):
                frappe.throw(f"Unknown Experience Feature Key: {row.feature_key}")
            if row.workspace and not frappe.db.exists("Workspace", row.workspace):
                frappe.throw(f"Workspace does not exist: {row.workspace}")
        from qorg.qorg.experience.attention import get_provider_registry
        valid_providers = get_provider_registry()
        for row in self.attention_providers or []:
            row.sequence = cint(row.sequence)
            row.item_limit = cint(row.item_limit)
            if row.sequence < 0:
                frappe.throw("Attention Provider Sequence cannot be negative.")
            if row.provider_key not in valid_providers:
                frappe.throw(f"Unknown Attention Provider: {row.provider_key}")
            if row.item_limit < 1 or row.item_limit > 50:
                frappe.throw("Attention Provider Item Limit must be between 1 and 50.")

    def _validate_journey_profiles(self):
        for row in self.journey_profiles or []:
            row.sequence = cint(row.sequence)
            if row.sequence < 0:
                frappe.throw("Journey Profile Display Order cannot be negative.")
            if not frappe.db.exists("Document Journey", {"name": row.journey, "enabled": 1}):
                frappe.throw(f"Enabled Document Journey does not exist: {row.journey}")
            valid = set(frappe.get_all("Journey Stage", filters={"parent": row.journey, "parenttype": "Document Journey", "enabled": 1}, pluck="stage_key", limit_page_length=0))
            def keys(value):
                return [item.strip() for line in str(value or "").splitlines() for item in line.split(",") if item.strip()]
            hidden, order = keys(row.hidden_stage_keys), keys(row.stage_order)
            unknown = (set(hidden) | set(order)) - valid
            if unknown:
                frappe.throw(f"Unknown Journey Stage Keys for {row.journey}: {', '.join(sorted(unknown))}")
            if len(order) != len(set(order)):
                frappe.throw(f"Custom Stage Order contains duplicate keys for {row.journey}.")

    def on_update(self):
        clear_experience_cache(doctype=self.doctype, name=self.name)

    def on_trash(self):
        clear_experience_cache(doctype=self.doctype, name=self.name)
