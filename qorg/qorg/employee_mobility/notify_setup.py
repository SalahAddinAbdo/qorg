from __future__ import annotations

import frappe
from frappe import _

EVENT_FIELDS = {
    "Value Change": ("value_changed",),
    "Days Before": ("date_changed", "days_in_advance"),
    "Days After": ("date_changed", "days_in_advance"),
    "Minutes Before": ("datetime_changed", "minutes_offset"),
    "Minutes After": ("datetime_changed", "minutes_offset"),
}


def provision_notifications(specs):
    result = []
    for spec in specs:
        _validate_spec(spec)
        existing = frappe.db.exists("Notification", spec["name"])
        if existing:
            result.append({"name": spec["name"], "status": "preserved"})
            continue
        doc = frappe.new_doc("Notification")
        doc.update({
            "name": spec["name"],
            "enabled": spec.get("enabled", 1),
            "channel": "Email",
            "document_type": spec["doctype"],
            "event": spec["event"],
            "condition_type": "Python",
            "condition": spec.get("condition") or "",
            "subject": spec["subject"],
            "message": spec["message"],
            "message_type": "HTML",
            "is_standard": 0,
            "module": "QOrg",
        })
        for field in EVENT_FIELDS.get(spec["event"], ()):
            doc.set(field, spec.get(field))
        for recipient in spec["recipients"]:
            doc.append("recipients", recipient)
        doc.flags.ignore_permissions = True
        doc.insert()
        result.append({"name": doc.name, "status": "created"})
    return result


def _validate_spec(spec):
    required = ("name", "doctype", "event", "subject", "message", "recipients")
    missing = [key for key in required if not spec.get(key)]
    if missing:
        frappe.throw(_("Notification specification is missing: {0}.").format(", ".join(missing)))
    if not frappe.db.exists("DocType", spec["doctype"]):
        frappe.throw(_("Notification DocType does not exist: {0}.").format(spec["doctype"]))
    meta = frappe.get_meta(spec["doctype"])
    for field in EVENT_FIELDS.get(spec["event"], ()):
        if spec.get(field) in (None, ""):
            frappe.throw(_("Notification {0} requires {1}.").format(spec["name"], field))
    value_field = spec.get("value_changed")
    date_field = spec.get("date_changed") or spec.get("datetime_changed")
    for fieldname in filter(None, (value_field, date_field)):
        if not meta.has_field(fieldname):
            frappe.throw(_("Notification {0} references missing field {1}.{2}.").format(spec["name"], spec["doctype"], fieldname))
    if spec["event"] in ("Minutes Before", "Minutes After") and int(spec.get("minutes_offset") or 0) < 10:
        frappe.throw(_("Notification {0} requires a minutes offset of at least 10.").format(spec["name"]))
    for recipient in spec["recipients"]:
        document_field = recipient.get("receiver_by_document_field")
        role = recipient.get("receiver_by_role")
        if not document_field and not role and not recipient.get("receiver_by_role"):
            frappe.throw(_("Notification {0} has an empty recipient row.").format(spec["name"]))
        if document_field and document_field != "owner" and not meta.has_field(document_field):
            frappe.throw(_("Notification {0} references missing recipient field {1}.{2}.").format(spec["name"], spec["doctype"], document_field))
        if role and not frappe.db.exists("Role", role):
            frappe.throw(_("Notification {0} references missing role {1}.").format(spec["name"], role))


def repair_default_trigger(spec, previous):
    """Repair only the untouched trigger of an application-owned notification.

    Users may customize recipients, delivery channels, text or enabled status;
    none of those fields are changed. Custom triggers are preserved.
    """
    name = spec["name"]
    fields = ("module", "is_standard", "document_type", "condition_type",
              "event", "value_changed", "condition")
    row = frappe.db.get_value("Notification", name, list(fields), as_dict=True)
    if not row:
        return "missing"
    if (row.module != "QOrg" or row.is_standard
            or row.document_type != spec["doctype"] or row.condition_type != "Python"):
        return "customized"
    new = {key: spec.get(key) or "" for key in ("event", "value_changed", "condition")}
    current = {key: row.get(key) or "" for key in new}
    if current == new:
        return "unchanged"
    old = {key: previous.get(key) or "" for key in new}
    if current != old:
        return "customized"
    _validate_spec(spec)
    frappe.db.set_value("Notification", name, new)
    frappe.clear_document_cache("Notification", name)
    frappe.client_cache.delete_keys("notifications::")
    return "updated"


def default_recipient_route(notification, spec):
    """True only for the original app-owned recipient routing, not custom rules."""
    if (notification.module != "QOrg" or notification.is_standard
            or notification.document_type != spec["doctype"]
            or notification.condition_type != "Python"
            or notification.get("send_to_all_assignees")):
        return False
    def route(row):
        return tuple(row.get(key) or "" for key in
                     ("receiver_by_document_field", "receiver_by_role", "condition", "cc", "bcc"))
    return sorted(map(route, notification.get("recipients") or [])) == sorted(map(route, spec["recipients"]))
