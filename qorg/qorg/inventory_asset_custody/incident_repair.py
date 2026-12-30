"""Link an incident-originated repair without changing native Asset Repair posting."""
import frappe
from frappe import _

FIELD = "custom_asset_incident"


def _lock_incident(name):
    return frappe.db.get_value(
        "Asset Incident", name, ["name", "asset", "company", "decision", "docstatus", "asset_repair"],
        as_dict=True, for_update=True,
    )


def _active_repair(incident, exclude=None):
    if not frappe.get_meta("Asset Repair").has_field(FIELD):
        return None
    filters = {FIELD: incident, "docstatus": ["<", 2]}
    if exclude:
        filters["name"] = ["!=", exclude]
    return frappe.db.get_value("Asset Repair", filters, "name", for_update=True)


def validate_repair(doc, method=None):
    name = doc.get(FIELD)
    previous = doc.get_doc_before_save()
    if previous and previous.get(FIELD) and previous.get(FIELD) != name:
        frappe.throw(_("Cancel the linked Asset Repair before changing its incident."))
    if not name:
        return
    incident = _lock_incident(name)
    frappe.get_doc("Asset Incident", name).check_permission("read")
    if not incident or incident.docstatus == 2 or incident.decision != "Repair":
        frappe.throw(_("Only an active asset incident with a Repair decision can create an Asset Repair."))
    if incident.asset != doc.asset or incident.company != doc.company:
        frappe.throw(_("The linked Asset Repair belongs to another asset or company."))
    if _active_repair(name, doc.name):
        frappe.throw(_("The incident already has an active Asset Repair."))
    # Respect a manually linked legacy repair, even if it has no backlink.
    linked = incident.asset_repair
    if linked and linked != doc.name:
        state = frappe.db.get_value("Asset Repair", linked, "docstatus", for_update=True)
        if state is not None and state != 2:
            frappe.throw(_("The incident already has an active Asset Repair."))


def link_repair(doc, method=None):
    name = doc.get(FIELD)
    if not name or doc.docstatus == 2:
        return
    # Lock acquired at validation; repeat for direct event calls as well.
    incident = _lock_incident(name)
    if incident and incident.asset_repair != doc.name:
        frappe.db.set_value("Asset Incident", name, "asset_repair", doc.name, update_modified=False)


def release_repair(doc, method=None):
    name = doc.get(FIELD)
    if not name:
        return
    incident = _lock_incident(name)
    # Release only our own reference, never a subsequent replacement.
    # Runs before native cancel/delete link checks, in the same transaction.
    if incident and incident.asset_repair == doc.name:
        frappe.db.set_value("Asset Incident", name, "asset_repair", None, update_modified=False)


def validate_incident(doc):
    if doc.is_new() or not frappe.get_meta("Asset Repair").has_field(FIELD):
        return
    # Use the same incident lock as repair creation to serialize changes.
    _lock_incident(doc.name)
    repair_name = _active_repair(doc.name)
    if not repair_name:
        return
    repair = frappe.db.get_value("Asset Repair", repair_name, ["asset", "company"], as_dict=True)
    if doc.decision != "Repair" or doc.asset != repair.asset or doc.company != repair.company:
        frappe.throw(_("Cancel the linked Asset Repair before changing its incident."))
    if doc.asset_repair and doc.asset_repair != repair_name:
        frappe.throw(_("The incident already has an active Asset Repair."))
    doc.asset_repair = repair_name


def guard_cancel_incident(doc):
    _lock_incident(doc.name)
    if _active_repair(doc.name):
        frappe.throw(_("Cancel or delete the linked Asset Repair before cancelling the incident."))
    if doc.asset_repair:
        state = frappe.db.get_value("Asset Repair", doc.asset_repair, "docstatus", for_update=True)
        if state is not None and state != 2:
            frappe.throw(_("Cancel or delete the linked Asset Repair before cancelling the incident."))
