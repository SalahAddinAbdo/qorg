"""Resolve Web Form presentation without replacing native Frappe form behavior."""
from __future__ import annotations

import re

import frappe
from frappe.utils import cint


def resolve_presentation(form, settings):
    mode = form.get("qorg_web_form_design_mode") or "Use Global Setting"
    global_enabled = settings.get("qorg_enable_enhanced_web_form_design")
    enabled = mode == "Enhanced Design" or (
        mode == "Use Global Setting" and (global_enabled is None or bool(cint(global_enabled)))
    )
    if not enabled:
        return {"enhanced": False}

    def width(value):
        n = cint(value)
        return n if 760 <= n <= 1600 else None

    def choice(local, global_field, positive, negative, default):
        selected = form.get(local)
        if selected == positive:
            return True
        if selected == negative:
            return False
        value = settings.get(global_field)
        return default if value is None else bool(cint(value))

    header = form.get("qorg_web_form_header_style_override")
    if header not in ("Hero", "Standard"):
        header = settings.get("qorg_web_form_header_style") or "Hero"

    company = form.get("qorg_web_form_branding_company")
    use_company = settings.get("qorg_web_form_use_company_branding")
    if not company and (use_company is None or cint(use_company)):
        company = settings.get("qorg_web_form_default_company")

    return {
        "enhanced": True,
        "width": width(form.get("qorg_web_form_max_content_width_override"))
                 or width(settings.get("qorg_web_form_max_content_width")) or 1180,
        "hero": header == "Hero",
        "sticky": choice("qorg_web_form_sticky_actions_mode", "qorg_web_form_sticky_actions",
                         "Enable", "Disable", False),
        "hide_child_name": choice("qorg_web_form_child_name_mode", "qorg_web_form_hide_child_row_name",
                                  "Hide", "Show", True),
        "company": company,
        "sidebar": bool(cint(form.get("show_sidebar"))),
    }


def _hex(value):
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else None


def _contrast_text(color):
    def linear(component):
        value = component / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    luminance = .2126 * r + .7152 * g + .0722 * b
    return "#000000" if luminance > .179 else "#ffffff"


def presentation_for_form(form, *, is_list=False):
    config = resolve_presentation(form, frappe.get_single("Website Settings"))
    if not config["enhanced"]:
        return config
    company = config.pop("company", None)
    if company:
        # Reuse the company's existing managed communication identity; never
        # expose company names, account information or arbitrary CSS to visitors.
        meta = frappe.get_meta("Company")
        fields = [f for f in ("custom_print_primary_color", "custom_print_accent_color") if meta.has_field(f)]
        colors = frappe.db.get_value("Company", company, fields, as_dict=True) if fields else None
        if colors:
            primary = _hex(colors.get("custom_print_primary_color"))
            accent = _hex(colors.get("custom_print_accent_color"))
            if primary:
                config.update(primary=primary, button_text=_contrast_text(primary))
            if accent:
                config["accent"] = accent
    notice_mode = form.get("qorg_web_form_privacy_notice_mode") or "Use Global Setting"
    is_people_form = form.get("route") in {
        "external-profile-form", "participation-application", "employment-application"
    }
    website = frappe.get_single("Website Settings")
    global_notice = website.get("qorg_web_form_show_privacy_notice")
    if not is_list and (notice_mode == "Show" or (
        notice_mode == "Use Global Setting" and is_people_form
        and (global_notice is None or cint(global_notice))
    )):
        # Only configured public text, never an invented policy or HTML.
        from qorg.qorg.people_and_opportunities.settings import settings
        notice = settings().get("privacy_notice")
        if isinstance(notice, str) and notice.strip():
            config["privacy_notice"] = notice.strip()[:4000]
    return config


class WebFormPresentationMixin:
    def get_context(self, context):
        result = super().get_context(context)
        # Native Frappe serializes web_form_doc for both form and list.
        if context.get("web_form_doc"):
            config = presentation_for_form(self, is_list=bool(frappe.form_dict.is_list))
            context.web_form_doc["qorg_presentation"] = config
            # Frappe v16's native form stylesheet requires main.container.
            # Width is applied inside that container, never by removing it.
            if config["enhanced"]:
                context.full_width = False
        return result
