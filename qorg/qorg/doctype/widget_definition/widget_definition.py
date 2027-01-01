from __future__ import annotations
import json,re
import frappe
from frappe import _
from frappe.model.document import Document
KEY=re.compile(r"^[a-z][a-z0-9_]{1,63}$")
class WidgetDefinition(Document):
    def validate(self):
        if not KEY.fullmatch(self.widget_key or ""): frappe.throw(_("Widget Key must use lowercase letters, numbers and underscores."))
        method=(self.provider_method or "").strip()
        from qorg.qorg.experience.widget_source_contract import approved_provider
        source_type = self.get('data_source_type') or 'Registered Provider'
        approved = approved_provider(source_type, self.widget_type)
        if approved:
            if method and method != approved:
                frappe.throw(_("This source requires its approved provider."))
            self.provider_method = approved
            method = approved
        elif not method.startswith("qorg.") or "._" in method:
            frappe.throw(_("Choose a supported source or approved provider."))
        if int(self.stale_after_seconds or 0) not in range(60,86401): frappe.throw(_("Stale After must be between 60 and 86400 seconds."))
        if int(self.item_limit or 5) not in range(1, 51):
            frappe.throw(_("Maximum Items must be between 1 and 50."))
        from qorg.qorg.experience.widget_registry import BUILTINS
        if self.widget_key in BUILTINS:
            trusted = BUILTINS[self.widget_key]
            if method != trusted['provider']:
                frappe.throw(_("Built-in widgets must use their approved provider."))
            if self.widget_type != trusted['type']:
                frappe.throw(_("Built-in widget type must match the approved definition."))
            if self.placement and self.placement != trusted['placement']:
                frappe.throw(_("Built-in widget placement must match the approved definition."))
        if self.get('work_provider_key'):
            from qorg.qorg.experience import attention_providers  # noqa: F401
            from qorg.qorg.experience.attention import get_provider_registry
            if method != 'qorg.qorg.experience.attention.collect_attention':
                frappe.throw(_('Work sources require the approved attention provider.'))
            if self.get('work_provider_key') not in get_provider_registry():
                frappe.throw(_('Choose a registered work source.'))
            if self.get('data_source_type') != 'Registered Provider' or self.widget_type not in ('List', 'Attention'):
                frappe.throw(_('Work sources require Registered Provider and List or Attention.'))
        if self.widget_key in BUILTINS and self.get('data_source_type') in ('DocType', 'Report', 'Multiple DocTypes'):
            frappe.throw(_('Built-in widgets cannot change their registered source type.'))
        if self.get('data_source_type') == 'DocType' and self.widget_type == 'List':
            from qorg.qorg.experience.widget_record_list import validate_record_list
            try:
                validate_record_list(self)
            except ValueError as exc:
                frappe.throw(_(str(exc)))
        if self.widget_type == 'Chart':
            import re
            for field in ('chart_color_1', 'chart_color_2', 'chart_color_3'):
                color = self.get(field)
                if color and not re.fullmatch(r'#[0-9A-Fa-f]{6}', color):
                    frappe.throw(_('Chart colors must be six-digit hex colors.'))
        if self.get('data_source_type') == 'DocType' and self.widget_type != 'List':
            if method != 'qorg.qorg.experience.widget_data_sources.get_metric':
                frappe.throw(_('DocType metrics must use the approved generic source provider.'))
            from qorg.qorg.experience.widget_data_sources import validate_source
            validate_source(self)
        if self.get('data_source_type') == 'Multiple DocTypes':
            if self.widget_type != 'Metric' or method != 'qorg.qorg.experience.widget_multi_sources.get_multi_metric':
                frappe.throw(_('Multiple DocTypes support only Metric with the approved provider.'))
            if self.widget_key in BUILTINS:
                frappe.throw(_('Built-in widgets cannot change their registered source type.'))
            from qorg.qorg.experience.widget_multi_sources import validate_sources, resolve_sources
            try:
                validate_sources(resolve_sources(self))
            except ValueError as exc:
                frappe.throw(_(str(exc)))
        if self.get('data_source_type') == 'Report':
            if self.widget_type != 'Metric':
                frappe.throw(_('Report sources currently support Metric widgets only.'))
            if method != 'qorg.qorg.experience.widget_data_sources.get_report_metric':
                frappe.throw(_('Reports must use the approved report adapter.'))
            from qorg.qorg.experience.widget_data_sources import validate_report_source
            validate_report_source(self)
        if self.metric_filter_field and self.get('data_source_type') != 'DocType':
            from qorg.qorg.experience.indicator_filters import validate_metric_definition
            validate_metric_definition(self)
        if self.route_json:
            try: value=json.loads(self.route_json)
            except Exception: frappe.throw(_("Default Route must be valid JSON."))
            if not isinstance(value,list): frappe.throw(_("Default Route must be a JSON list."))

