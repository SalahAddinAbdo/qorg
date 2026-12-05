from __future__ import annotations

import hashlib
import json
from pathlib import Path

import frappe
from frappe import _

from qorg.qorg.signatures.provisioning import provision_signature_fields

DOCTYPE = "Official Memorandum"
SIGNED = "Official Memorandum"
MANUAL = "Official Memorandum - Without Signatures"
CONFIGURATION = "Official Memorandum Signatures"
ROLES = ("Memorandum First Signatory", "Memorandum Second Signatory")
PRINT_FORMATS = {
    SIGNED: "official_memorandum.html",
    MANUAL: "official_memorandum_without_signatures.html",
}
MAPPING_DEFAULTS = {
    ROLES[0]: {
        "signature_required": 1,
        "signature_role_description": "Primary Official Memorandum Signatory",
    },
    ROLES[1]: {
        "signature_required": 0,
        "signature_role_description": "Secondary Official Memorandum Signatory",
    },
}


def provision_official_memorandum():
    """Reconcile memorandum records without overwriting user-owned settings."""
    _provision_roles()
    for name, template_name in PRINT_FORMATS.items():
        _reconcile_print_format(name, template_name)
    config = _reconcile_signature_configuration()
    provision_signature_fields(config)
    _reconcile_numbering_rules()


def _provision_roles():
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({
                "doctype": "Role",
                "role_name": role,
                "desk_access": 1,
            }).insert(ignore_permissions=True)


def _template_path(template_name):
    return Path(__file__).parent / "templates" / template_name


def _managed_template_hashes():
    path = Path(__file__).parent / "managed_template_hashes.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _content_hash(value):
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def _legacy_managed_template(html):
    """Recognize only structures shipped by older QOrg memorandum releases.

    Do not use qorg-memo-letter-head as a marker because old releases also
    left that selector in harmless CSS after the visible block was removed.
    """
    if not html:
        return False
    structural_markers = (
        'frappe.form_dict.get("letterhead")',
        "doc.project or doc.department",
        'class="meta"',
        'class="subject"',
    )
    return any(marker in html for marker in structural_markers)


def _reconcile_print_format(name, template_name):
    html = _template_path(template_name).read_text(encoding="utf-8")
    defaults = {
        "doc_type": DOCTYPE,
        "module": "QOrg",
        "standard": "No",
        "custom_format": 1,
        "print_format_type": "Jinja",
        "html": html,
        "disabled": 0,
        "print_format_builder": 0,
    }
    if not frappe.db.exists("Print Format", name):
        frappe.get_doc({"doctype": "Print Format", "name": name, **defaults}).insert(
            ignore_permissions=True
        )
        return

    doc = frappe.get_doc("Print Format", name)
    if doc.doc_type and doc.doc_type != DOCTYPE:
        frappe.throw(
            _("Print Format {0} belongs to {1}; expected {2}.").format(
                name, doc.doc_type, DOCTYPE
            )
        )

    changed = False
    if doc.standard == "Yes" and doc.module == "QOrg" and name in PRINT_FORMATS:
        doc.standard = "No"
        changed = True

    for fieldname in ("doc_type", "module", "print_format_type"):
        if doc.get(fieldname) in (None, ""):
            doc.set(fieldname, defaults[fieldname])
            changed = True

    current_hash = _content_hash(doc.html)
    managed_hashes = set(_managed_template_hashes().get(name) or [])
    if not doc.html or current_hash in managed_hashes or _legacy_managed_template(doc.html):
        if doc.html != html:
            doc.html = html
            changed = True

    if changed:
        doc.flags.ignore_permissions = True
        doc.save(ignore_permissions=True)


def _new_mapping_values(role):
    role_defaults = MAPPING_DEFAULTS[role]
    return {
        "signature_role": role,
        "signature_role_description": role_defaults["signature_role_description"],
        "auto_create_fields": 1,
        "enabled": 1,
        "hide_generated_fields": 0,
        "signature_required": role_defaults["signature_required"],
        "allow_signature_replacement": 1,
        "include_signature_notes": 1,
        "allow_signature_date_edit_after_submit": 0,
        "print_as_manual_signature": 0,
        "hide_signature_from_print": 0,
    }


def _reconcile_signature_configuration():
    if not frappe.db.exists("Employee Signature Configuration", CONFIGURATION):
        config = frappe.new_doc("Employee Signature Configuration")
        config.configuration_name = CONFIGURATION
        config.document_type = DOCTYPE
        config.print_format = SIGNED
        config.priority = 100
        config.enabled = 1
        config.print_all_signatures_as_manual = 0
        for role in ROLES:
            config.append("signature_mappings", _new_mapping_values(role))
        config.insert(ignore_permissions=True)
        return config

    config = frappe.get_doc("Employee Signature Configuration", CONFIGURATION)
    if config.document_type and config.document_type != DOCTYPE:
        frappe.throw(
            _("Signature Configuration {0} belongs to {1}; expected {2}.").format(
                CONFIGURATION, config.document_type, DOCTYPE
            )
        )

    changed = False
    for fieldname, default in (
        ("configuration_name", CONFIGURATION),
        ("document_type", DOCTYPE),
        ("print_format", SIGNED),
    ):
        if config.get(fieldname) in (None, ""):
            config.set(fieldname, default)
            changed = True

    existing_by_role = {
        row.signature_role: row
        for row in config.signature_mappings
        if row.signature_role
    }
    for role in ROLES:
        row = existing_by_role.get(role)
        if row is None:
            config.append("signature_mappings", _new_mapping_values(role))
            changed = True
            continue
        for fieldname, default in _new_mapping_values(role).items():
            if fieldname != "signature_role" and row.get(fieldname) in (None, ""):
                row.set(fieldname, default)
                changed = True

    if changed:
        config.flags.ignore_permissions = True
        config.save(ignore_permissions=True)
    return config


def _new_numbering_rule_values(print_format, include_signatures):
    return {
        "enabled": 1,
        "document_type": DOCTYPE,
        "target_print_format": print_format,
        "page_number_mode": "Show",
        "page_number_position": "Use Global",
        "page_number_anchor": "Use Global",
        "page_number_format": "Use Global",
        "page_number_language": "Automatic",
        "page_number_first_page": "Use Global",
        "include_letter_head": 1,
        "include_signatures": include_signatures,
        "include_attachments": 1,
    }


def _reconcile_numbering_rules():
    if not frappe.db.exists("DocType", "Managed Print Format Rule"):
        return
    if not frappe.get_meta("Print Settings").has_field("qorg_rules"):
        return

    settings = frappe.get_single("Print Settings")
    rows = list(settings.get("qorg_rules") or [])
    changed = False
    for print_format, include_signatures in ((SIGNED, 1), (MANUAL, 0)):
        matches = [
            row
            for row in rows
            if row.document_type == DOCTYPE
            and row.target_print_format == print_format
        ]
        if not matches:
            settings.append(
                "qorg_rules",
                _new_numbering_rule_values(print_format, include_signatures),
            )
            changed = True
            continue

        row = matches[0]
        for fieldname, default in _new_numbering_rule_values(
            print_format, include_signatures
        ).items():
            if fieldname in ("document_type", "target_print_format"):
                continue
            if row.get(fieldname) in (None, ""):
                row.set(fieldname, default)
                changed = True

    if changed:
        settings.flags.ignore_permissions = True
        settings.save(ignore_permissions=True)
