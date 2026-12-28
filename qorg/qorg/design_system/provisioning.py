import frappe

from qorg.qorg.design_system.service import SETTINGS

LOGIN_DEFAULT_FIELDS = (
    'primary_color',
    'secondary_color',
    'border_radius',
    'large_border_radius',
    'page_background_color',
    'surface_color',
    'control_background_color',
    'primary_text_color',
    'muted_text_color',
    'border_color',
    'font_source',
    'font_weights',
    'fallback_font_family',
    'font_size_xs',
    'font_size_sm',
    'font_size_base',
    'font_size_lg',
    'font_size_h6',
    'font_size_h5',
    'font_size_h4',
    'font_size_h3',
    'font_size_h2',
    'font_size_h1',
    'font_size_display',
    'body_line_height',
    'paragraph_line_height',
    'heading_line_height',
    'show_language_action',
    'show_checkin_action',
    'enable_login_experience',
    'show_login_language_switcher',
    'login_background_position',
    'login_overlay_strength',
    'login_text_color',
    'login_visual_title',
    'login_visual_subtitle',
    'login_form_title',
    'login_form_subtitle',
    'login_image_panel_width',
    'login_slide_interval',
    'login_return_label',
    'login_return_url',
)


def provision_login_experience():
    if not frappe.db.exists("DocType", SETTINGS):
        return
    doc = frappe.get_single(SETTINGS)
    changed = False
    for fieldname in LOGIN_DEFAULT_FIELDS:
        field = doc.meta.get_field(fieldname)
        if not field or doc.get(fieldname) not in (None, "") or field.default in (None, ""):
            continue
        value = field.default
        if field.fieldtype in ("Int", "Check"):
            value = int(value)
        elif field.fieldtype == "Float":
            value = float(value)
        doc.set(fieldname, value)
        changed = True
    if changed:
        doc.flags.ignore_permissions = True
        doc.save()
    frappe.clear_cache()


def provision_theme_tokens():
    if not frappe.db.exists("DocType", SETTINGS):
        return
    doc = frappe.get_single(SETTINGS)
    changed = False
    for field in doc.meta.fields:
        if field.default in (None, "") or doc.get(field.fieldname) not in (None, ""):
            continue
        if field.fieldtype in ("Color", "Int", "Float", "Data", "Select", "Check"):
            doc.set(field.fieldname, field.default)
            changed = True
    if changed:
        doc.flags.ignore_permissions = True
        doc.save()
    frappe.clear_cache()
