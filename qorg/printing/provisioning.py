from __future__ import annotations

from pathlib import Path
import re

import frappe
from frappe import _
from frappe.utils import cint, escape_html, now_datetime

SETTINGS_DOCTYPE = "Print Settings"
RULES_FIELD = "qorg_rules"
MANAGED_PREFIX = "Q Universal - "
LEGACY_PREFIX = "QFAP Universal - "
PROFILE_TEMPLATES = {
    "Q Universal": "universal_dynamic_print_format.html",
    # Accepted only while upgrading existing rule rows.
    "QFAP Universal": "universal_dynamic_print_format.html",
}


def reconcile_printing_after_provisioning():
    """Final, idempotent printing reconciliation for install and migrate.

    This hook must run after every feature provisioner that may create or
    replace Print Format HTML or append managed printing rules. Print Settings
    metadata is provisioned earlier in the lifecycle; repeating that work here
    would add unnecessary migration time.
    """
    result = provision_universal_print_formats(force=True)
    frappe.clear_cache(doctype=SETTINGS_DOCTYPE)
    frappe.clear_cache(doctype="Managed Print Format Rule")
    frappe.clear_cache(doctype="Print Format")
    return result


@frappe.whitelist(methods=["POST"])
def apply_print_format_settings():
    frappe.only_for("System Manager")
    result = provision_universal_print_formats(force=True)
    frappe.msgprint(
        _("Managed print formats applied: {0} enabled/updated, {1} disabled.").format(
            result.get("enabled", 0), result.get("disabled", 0)
        ),
        alert=True,
    )
    return result



_BROWSER_NUMBERING_MARKER = "data-qorg-browser-print-numbering"

def _browser_numbering_bootstrap(doctype, print_format):
    doctype=escape_html(doctype or "")
    print_format=escape_html(print_format or "")
    return (
        f'<div id="qorg-browser-print-context" data-doctype="{doctype}" data-print-format="{print_format}" hidden></div>\n'
        '<link rel="stylesheet" href="/assets/qorg/css/browser_print_page_numbering_v3.css" data-qorg-browser-print-numbering="css">\n'
        '<script src="/assets/qorg/js/browser_print_page_numbering_v3.js" data-qorg-browser-print-numbering="js"></script>'
    )

LEGACY_NUMBERING_ASSETS = {
    "/assets/qorg/js/browser_print_page_numbering.js": "/assets/qorg/js/browser_print_page_numbering_v3.js",
    "/assets/qorg/js/browser_print_page_numbering_v2.js": "/assets/qorg/js/browser_print_page_numbering_v3.js",
    "/assets/qorg/css/browser_print_page_numbering.css": "/assets/qorg/css/browser_print_page_numbering_v3.css",
    "/assets/qorg/css/browser_print_page_numbering_v2.css": "/assets/qorg/css/browser_print_page_numbering_v3.css",
}


def upgrade_numbering_asset_urls(value):
    if not value:
        return value
    for old, new in LEGACY_NUMBERING_ASSETS.items():
        value = value.replace(old, new)
    return value


def _with_browser_numbering(html, doctype, print_format):
    html = upgrade_numbering_asset_urls(html or "")
    if _BROWSER_NUMBERING_MARKER in html:
        # A copied/renamed Print Format may still carry its old document
        # marker. Always replace the generated context with the resolved one.
        marker = _browser_numbering_bootstrap(doctype, print_format).split("\n", 1)[0]
        context = re.compile(r'<div id="qorg-browser-print-context"[^>]*></div>')
        if context.search(html):
            return context.sub(lambda _: marker, html, count=1)
        return marker + "\n" + html
    return f"{_browser_numbering_bootstrap(doctype, print_format)}\n{html}"


def _integrate_target_print_format(rule):
    name = rule.get("target_print_format")
    if not name or not frappe.db.exists("Print Format", name):
        return False
    doc = frappe.get_doc("Print Format", name)
    return _integrate_print_format_document(doc, rule.document_type)


def _integrate_print_format_document(doc, document_type):
    """Inject runtime context into one database-managed Jinja Print Format."""
    if doc.doc_type != document_type or not doc.custom_format or not doc.html:
        return False
    # Standard formats owned by another app are version-controlled and must not
    # be rewritten from Print Settings. User-created custom formats are Standard=No.
    if doc.standard == "Yes" and doc.module != "QOrg":
        return False
    changed = False
    if doc.standard == "Yes" and doc.module == "QOrg":
        doc.standard = "No"
        changed = True
    revised = _with_browser_numbering(doc.html, document_type, doc.name)
    if revised != doc.html:
        doc.html = revised
        changed = True
    if changed:
        doc.save(ignore_permissions=True)
    return changed


def _integrate_document_print_formats(document_type):
    """Embed the fallback bootstrap in compatible custom Jinja formats.

    Builder and standard formats are intentionally not rewritten. They are
    covered at runtime by the globally included print-view assets and the same
    blank-target DocType rule resolved by get_effective_settings().
    """
    names = frappe.get_all(
        "Print Format",
        filters={"doc_type": document_type, "disabled": 0, "custom_format": 1},
        pluck="name",
        order_by="name asc",
        limit_page_length=0,
    )
    changed = 0
    for name in names:
        doc = frappe.get_doc("Print Format", name)
        changed += int(_integrate_print_format_document(doc, document_type))
    return changed

def provision_universal_print_formats(force=False):
    """Synchronize managed formats directly from the standard Print Settings."""
    if not frappe.get_meta(SETTINGS_DOCTYPE).has_field(RULES_FIELD):
        return {"enabled": 0, "disabled": 0, "skipped": True}

    settings = frappe.get_single(SETTINGS_DOCTYPE)
    rules = list(settings.get(RULES_FIELD) or [])
    if not rules and not cint(settings.get("qorg_managed_once")) and not force:
        return {"enabled": 0, "disabled": 0, "skipped": True}

    migrate_legacy_print_formats()
    enabled_names = set()
    enabled_count = 0
    integrated_count = 0

    for rule in rules:
        if not cint(rule.enabled):
            continue
        _validate_rule(rule)
        if rule.get("target_print_format"):
            integrated_count += int(_integrate_target_print_format(rule))
            continue
        # Blank target means the numbering policy applies to every compatible
        # custom Print Format linked to this DocType, not only Q Universal.
        integrated_count += _integrate_document_print_formats(rule.document_type)
        profile = "Q Universal"
        if rule.get("print_profile") != profile:
            frappe.db.set_value(rule.doctype, rule.name, "print_profile", profile, update_modified=False)
            rule.print_profile = profile
        name = _format_name(rule.document_type)
        template = _read_template(profile)
        html = _profile_header(rule) + "\n" + template
        html = _with_browser_numbering(html, rule.document_type, name)
        _upsert_print_format(name, rule.document_type, html, rule)
        _set_default(rule.document_type, name, cint(rule.set_as_default))
        enabled_names.add(name)
        enabled_count += 1

    disabled_count = _disable_unselected_formats(enabled_names)
    summary = _("{0} enabled/updated; {1} custom formats integrated; {2} disabled").format(
        enabled_count, integrated_count, disabled_count
    )
    frappe.db.set_single_value(SETTINGS_DOCTYPE, "qorg_last_sync_on", now_datetime())
    frappe.db.set_single_value(SETTINGS_DOCTYPE, "qorg_last_sync_summary", summary)
    frappe.db.set_single_value(SETTINGS_DOCTYPE, "qorg_managed_once", 1)
    frappe.clear_cache(doctype="Print Format")
    return {
        "enabled": enabled_count,
        "integrated": integrated_count,
        "disabled": disabled_count,
        "skipped": False,
    }


def migrate_legacy_print_formats():
    """Rename existing QFAP Universal formats and preserve DocType defaults."""
    rows = frappe.get_all(
        "Print Format",
        filters={"name": ["like", LEGACY_PREFIX + "%"]},
        fields=["name", "doc_type"],
        limit_page_length=0,
    )
    for row in rows:
        suffix = row.name[len(LEGACY_PREFIX):]
        new_name = MANAGED_PREFIX + suffix
        if frappe.db.exists("Print Format", new_name):
            _replace_default(row.doc_type, row.name, new_name)
            frappe.delete_doc("Print Format", row.name, ignore_permissions=True, force=True)
            continue
        frappe.rename_doc("Print Format", row.name, new_name, force=True)
        _replace_default(row.doc_type, row.name, new_name)


def _replace_default(doctype, old_name, new_name):
    current = frappe.db.get_value("DocType", doctype, "default_print_format") or ""
    if current == old_name:
        frappe.db.set_value("DocType", doctype, "default_print_format", new_name, update_modified=False)


def _validate_rule(rule):
    if not frappe.db.exists("DocType", rule.document_type):
        frappe.throw(_("Document Type does not exist: {0}").format(rule.document_type))
    meta = frappe.get_meta(rule.document_type)
    if meta.istable or meta.issingle or meta.is_virtual:
        frappe.throw(_("Document Type is not eligible for managed printing: {0}").format(rule.document_type))
    if (rule.get("print_profile") or "Q Universal") not in PROFILE_TEMPLATES:
        frappe.throw(_("Unsupported Print Profile: {0}").format(rule.print_profile))


def _read_template(profile):
    path = Path(__file__).parent / "templates" / PROFILE_TEMPLATES[profile]
    from qorg.printing.typography import packaged_font_faces
    import json
    faces = packaged_font_faces()
    html = path.read_text(encoding="utf-8")
    return html.replace("{# QORG_PACKAGED_FONT_FACES #}", "\n".join(css for group in faces.values() for css in group)).replace(
        "{# QORG_PACKAGED_FONT_NAMES #}", "{% set qorg_packaged_font_names = " + json.dumps(list(faces)) + " %}"
    )


def _profile_header(rule):
    values = {
        "qorg_include_letter_head": cint(rule.include_letter_head),
        "qorg_include_workflow_status": cint(rule.include_workflow_status),
        "qorg_include_signatures": cint(rule.include_signatures),
        "qorg_include_audit_information": cint(rule.include_audit_information),
        "qorg_include_attachments": cint(rule.include_attachments),
    }
    lines = ["{# Managed by Q Org Print Settings. Do not edit this generated copy. #}"]
    for key, value in values.items():
        lines.append("{% set " + key + " = " + ("true" if value else "false") + " %}")
    return "\n".join(lines)


def _format_name(doctype):
    return MANAGED_PREFIX + doctype


def _upsert_print_format(name, doctype, html, rule=None):
    values = {
        "doc_type": doctype,
        "print_format_type": "Jinja",
        "custom_format": 1,
        "disabled": 0,
        "html": html,
        "module": "QOrg",
        "standard": "No",
    }
    meta = frappe.get_meta("Print Format")
    if meta.has_field("pdf_generator") and rule:
        field = meta.get_field("pdf_generator")
        options = [x.strip() for x in (field.options or "").splitlines() if x.strip()]
        policy = rule.get("pdf_renderer_policy") or "Automatic"
        preferred = "Chromium" if policy in ("Automatic", "Chromium") else policy
        aliases = {"Chromium": ("chrome", "Chromium", "Chrome"), "PlutoPrint": ("PlutoPrint",)}
        selected = next((x for x in aliases.get(preferred, ()) if x in options), None)
        if selected:
            values["pdf_generator"] = selected
    if frappe.db.exists("Print Format", name):
        doc = frappe.get_doc("Print Format", name)
        for fieldname, value in values.items():
            doc.set(fieldname, value)
        doc.save(ignore_permissions=True)
    else:
        frappe.get_doc({"doctype": "Print Format", "name": name, **values}).insert(ignore_permissions=True)


def _set_default(doctype, format_name, enabled):
    current = frappe.db.get_value("DocType", doctype, "default_print_format") or ""
    if enabled and current != format_name:
        frappe.db.set_value("DocType", doctype, "default_print_format", format_name, update_modified=False)
    elif not enabled and current == format_name:
        frappe.db.set_value("DocType", doctype, "default_print_format", "", update_modified=False)


def _disable_unselected_formats(enabled_names):
    disabled = 0
    managed = frappe.get_all(
        "Print Format",
        filters={"name": ["like", MANAGED_PREFIX + "%"]},
        fields=["name", "doc_type", "disabled"],
        limit_page_length=0,
    )
    for row in managed:
        if row.name in enabled_names:
            continue
        if not cint(row.disabled):
            frappe.db.set_value("Print Format", row.name, "disabled", 1, update_modified=False)
            disabled += 1
        _set_default(row.doc_type, row.name, False)
    return disabled
