"""Rename application-owned models before Frappe synchronises their new definitions.

Use Frappe's rename service (including table, metadata, link and customisation
updates); never create a second table or merge into a pre-existing model.
"""
from __future__ import annotations

import frappe

# Child models first. The standard Frappe Report Filter is intentionally not used.
MODEL_RENAMES = (
    ("Q Org Desktop Shortcut", "Desktop Shortcut"),
    ("Q Org Login Slide", "Login Slide"),
    ("Q Org Open Item", "Open Item"),
    ("Q Org Quick Create Item", "Quick Create Item"),
    ("QOrg Contract Allowed Party", "Allowed Contract Party"),
    ("QOrg Contract Approval Role", "Contract Approval Role"),
    ("QOrg Contract Party", "Contract Party"),
    ("QOrg Report Filter", "Managed Report Filter"),
    ("QOrg Widget Filter", "Widget Filter"),
    ("QOrg Widget Source", "Widget Source"),
    ("QOrg Work Content", "Work Content"),
    ("Q Org Design Preset", "Design Preset"),
    ("QOrg Contract Type", "Contract Type"),
    ("Q Org Design System Settings", "Design System Settings"),
)

LEARNING_RECORD_RENAMES = (
    ("Email Template", "QOrg Training Action", "Training Follow-up Action"),
    ("Email Template", "QOrg Training Result", "Training Result Notice"),
    ("Email Template", "QOrg Evaluation Assignment", "Evaluation Assignment Notice"),
    ("Email Template", "QOrg Appraisal Result", "Appraisal Result Notice"),
    ("Notification", "QOrg Training Follow-up Due", "Training Follow-up Due"),
    ("Notification", "QOrg Evaluation Assignment Due", "Evaluation Assignment Due"),
    ("Notification", "QOrg Appraisal Finalized", "Appraisal Finalized"),
)

PROJECT_LABELS = (
    "Project Progress Update Overdue", "Closure Action Overdue",
    "Approved Change Pending Implementation", "Compliance Deliverable Overdue",
    "Compliance Deliverable Due Soon", "Risk Review Overdue", "Critical Project Risk",
)


def _model_metadata(name):
    return frappe.db.get_value("DocType", name, ["module", "custom", "issingle", "is_virtual"], as_dict=True)


def _preflight_models():
    """Abort before any DDL on collisions or existing non-application models."""
    pending = []
    for old, new in MODEL_RENAMES:
        source, target = _model_metadata(old), _model_metadata(new)
        if source and (source.module != "QOrg" or source.custom):
            frappe.throw(f"Cannot rename non-application DocType {old}.")
        if target and (target.module != "QOrg" or target.custom):
            frappe.throw(f"Target DocType {new} is already owned by another module.")
        if source and (target or frappe.db.table_exists(new)):
            frappe.throw(f"Cannot rename {old}: target {new} already exists. Resolve the collision; no merge was performed.")
        if source:
            if not (source.issingle or source.is_virtual or frappe.db.table_exists(old)):
                frappe.throw(f"Source table {old} is missing; restore the site before continuing.")
            pending.append((old, new))
        elif target and not (target.issingle or target.is_virtual or frappe.db.table_exists(new)):
            frappe.throw(f"Target table {new} is missing; restore or repair the previous migration before continuing.")
    return pending


def _project_records():
    """Choose the exact existing managed project-template predecessor.

    Do not merge distinct linked rules or overwrite a user-created target.
    Unreferenced historical versions remain subject to the existing cleanup.
    """
    result = []
    has_rules = frappe.db.exists("DocType", "Project Notification Rule") and frappe.db.has_column("Project Notification Rule", "notification_record")
    for label in PROJECT_LABELS:
        old_names = ("QOrg - " + label, "QFAP - " + label)
        candidates = [name for name in old_names if frappe.db.exists("Notification", name)]
        if not candidates:
            continue
        referenced = [name for name in candidates if has_rules and frappe.db.exists(
            "Project Notification Rule", {"notification_record": name}
        )]
        if len(referenced) > 1:
            frappe.throw(f"Multiple linked legacy project notification templates for {label}. Select one before migration.")
        # If already canonical, unlinked historical duplicates can be cleaned by the existing provisioner.
        target = "Project - " + label
        if frappe.db.exists("Notification", target) and not referenced:
            continue
        source = referenced[0] if referenced else candidates[0]
        result.append(("Notification", source, target))
    return result


def _preflight_records():
    records = []
    for doctype, old, new in (*LEARNING_RECORD_RENAMES, *_project_records()):
        if not frappe.db.exists(doctype, old):
            continue
        if frappe.db.exists(doctype, new):
            frappe.throw(f"Cannot rename {doctype} {old}: target {new} exists. No merge was performed.")
        records.append((doctype, old, new))
    return records


def _rename_model(old, new):
    meta = frappe.get_meta(old, cached=False)
    single_children = [field.options for field in meta.get_table_fields()] if meta.issingle else []
    # The public v16 wrapper does not accept ignore_permissions.
    # migrate runs as Administrator; preserve native rename permission checks.
    frappe.rename_doc("DocType", old, new, force=True, rebuild_search=False, show_alert=False)
    # Native rename updates child parenttype, but for Single documents the
    # actual parent name is the DocType itself. Preserve their stored rows.
    for child in set(single_children):
        if not frappe.db.table_exists(child):
            continue
        frappe.db.set_value(child, {"parent": old, "parenttype": new},
                            "parent", new, update_modified=False)
        frappe.db.set_value(child, {"parent": old, "parenttype": old},
                            {"parent": new, "parenttype": new}, update_modified=False)
    frappe.clear_cache(doctype=new)


def execute():
    pending = _preflight_models()
    records = _preflight_records()
    # Source paths have already been renamed in Git. Do not permit developer
    # mode's DocType rename helper to rewrite files during the patch.
    developer_mode = frappe.conf.get("developer_mode")
    frappe.conf.developer_mode = 0
    try:
        for old, new in pending:
            _rename_model(old, new)
        for doctype, old, new in records:
            frappe.rename_doc(doctype, old, new, force=True,
                              rebuild_search=False, show_alert=False)
        if frappe.db.exists("DocType", "Model Control Entry") and frappe.db.has_column("Model Control Entry", "ownership_type"):
            frappe.db.set_value("Model Control Entry", {"ownership_type": "QOrg Standard"},
                                "ownership_type", "Extension Standard", update_modified=False)
    finally:
        frappe.conf.developer_mode = developer_mode
    frappe.clear_cache()
