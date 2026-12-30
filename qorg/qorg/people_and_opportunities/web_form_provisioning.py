from __future__ import annotations

import json
from pathlib import Path

import frappe
from qorg.qorg.enterprise_foundation.idempotent_provisioning import (
    create_custom_fields_if_changed,
    normalized_document_state,
    save_document_if_changed,
)

from qorg.qorg.people_and_opportunities.web_form_definitions import WEB_FORMS
from qorg.qorg.enterprise_foundation.web_form_preservation import preserve_existing_web_form
from qorg.qorg.enterprise_foundation.web_form_field_sync import (
    set_if_supported,
    synchronize_web_form_field,
)
from qorg.qorg.people_and_opportunities.web_form_grid_policies import (
    provision_external_profile_grid_policies,
)

LAYOUT_TYPES = {"Page Break", "Section Break", "Column Break"}


def provision_standard_opportunity_web_forms():
    _create_custom_fields_if_changed()
    provision_external_profile_grid_policies()
    result = {"created": [], "updated": [], "preserved": []}
    for definition in WEB_FORMS:
        if frappe.db.exists("DocType", definition["doc_type"]):
            _provision_one(definition, result)
    frappe.clear_cache(doctype="Web Form")
    return result


def merged_web_form_custom_fields():
    """Preserve established final definitions but provision each field once.

    Earlier releases processed both overlapping JSON sources on every migrate,
    causing the same fields to be updated twice. Resolve their existing
    precedence first, then order internal insert_after dependencies.
    """
    data_dir = Path(__file__).resolve().parent / "data"
    merged = {}
    for filename in ("web_form_architecture_custom_fields.json", "web_form_design_custom_fields.json"):
        path = data_dir / filename
        if path.exists():
            for doctype, fields in json.loads(path.read_text(encoding="utf-8")).items():
                definitions = merged.setdefault(doctype, {})
                for field in fields:
                    definitions[field["fieldname"]] = field

    result = {}
    for doctype, definitions in merged.items():
        pending = dict(definitions)
        ordered = []
        while pending:
            ready = [name for name, field in pending.items()
                     if field.get("insert_after") not in pending]
            if not ready:
                raise ValueError(f"Cyclic Web Form custom field ordering for {doctype}")
            for name in ready:
                ordered.append(pending.pop(name))
        result[doctype] = ordered
    return result


def _create_custom_fields_if_changed():
    create_custom_fields_if_changed(merged_web_form_custom_fields(), update=True)


def _provision_one(definition, result):
    name = frappe.db.get_value("Web Form", {"route": definition["route"]}, "name")
    doc = frappe.get_doc("Web Form", name) if name else frappe.new_doc("Web Form")
    if name:
        before_state = normalized_document_state(doc)
        preserve_existing_web_form(doc, definition.get("managed_version"))
        _ensure_required_profile_confirmation(doc)
        _configure_profile_fields(doc)
        if save_document_if_changed(doc, before_state):
            result["preserved"].append(definition["route"])
        return

    _apply_settings(doc, definition)
    _rebuild_fields(doc, definition)
    _configure_profile_fields(doc)
    if doc.meta.has_field("client_script"):
        doc.client_script = ""
    doc.insert(ignore_permissions=True)
    result["created"].append(definition["route"])


def _apply_settings(doc, definition):
    values = {
        "title": definition["title"],
        "route": definition["route"],
        "doc_type": definition["doc_type"],
        "module": "QOrg",
        "is_standard": 0,
        "published": 1,
        "login_required": 1,
        "anonymous": 0,
        "allow_multiple": definition["allow_multiple"],
        "allow_edit": definition["allow_edit"],
        "allow_delete": 0,
        "show_list": definition["show_list"],
        "allow_print": definition["allow_print"],
        "apply_document_permissions": 0,
        "introduction_text": definition["introduction_text"],
        "success_message": definition["success_message"],
        "button_label": definition.get("submit_button_label"),
    }
    for fieldname, value in values.items():
        if doc.meta.has_field(fieldname):
            doc.set(fieldname, value)
    if doc.meta.has_field("key_required"):
        doc.key_required = int(definition.get("key_required", 0))


def _rebuild_fields(doc, definition):
    table_field = next(
        (f.fieldname for f in doc.meta.fields if f.fieldtype == "Table" and f.options == "Web Form Field"),
        None,
    )
    if not table_field:
        frappe.throw("Web Form Field table was not found.")
    child_meta = frappe.get_meta(doc.meta.get_field(table_field).options)
    target_meta = frappe.get_meta(definition["doc_type"])
    doc.set(table_field, [])
    layout_index = 0

    for item in definition["layout"]:
        fieldtype = item.get("fieldtype")
        row = doc.append(table_field, {})
        if fieldtype in LAYOUT_TYPES:
            layout_index += 1
            if fieldtype != "Page Break":
                _set(row, child_meta, "fieldname", f"qorg_layout_{layout_index}")
            _set(row, child_meta, "fieldtype", fieldtype)
            _set(row, child_meta, "label", item.get("label") or "")
            continue

        target = target_meta.get_field(item["fieldname"])
        if not target:
            frappe.throw(
                f"{definition['doc_type']} is missing managed field {item['fieldname']}"
            )
        synchronize_web_form_field(row, child_meta, target, item)

def _set(row, meta, fieldname, value):
    set_if_supported(row, meta, fieldname, value)


def _ensure_required_profile_confirmation(doc):
    """Append only the missing mandatory confirmation; preserve all other layout."""
    if doc.route != "participation-application" or doc.doc_type != "Participation Application":
        return
    if any(row.fieldname == "profile_review_confirmed" for row in doc.web_form_fields):
        return
    target = frappe.get_meta(doc.doc_type).get_field("profile_review_confirmed")
    if not target:
        return
    row = doc.append("web_form_fields", {})
    synchronize_web_form_field(row, frappe.get_meta("Web Form Field"), target)


def _configure_profile_fields(doc):
    """Only correct the managed fields whose values are required or server-derived."""
    if doc.route != "external-profile-form" or doc.doc_type != "External Person":
        return
    for row in doc.web_form_fields:
        if row.fieldname in {"first_name", "primary_email", "privacy_consent", "full_name"}:
            row.reqd = int(row.fieldname != "full_name")
