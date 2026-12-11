import frappe

SETTINGS = "Q Org Design System Settings"
OLD_CHILD = "Q Org Quick Create Item"
NEW_CHILD = "Q Org Desktop Shortcut"
FIELD = "desktop_home_shortcuts"


def migrate_desktop_shortcuts_v243():
    """Move legacy create-only desktop rows to the unified shortcut child table once."""
    if not all(frappe.db.exists("DocType", dt) for dt in (SETTINGS, OLD_CHILD, NEW_CHILD)):
        return
    existing = frappe.get_all(NEW_CHILD, filters={"parent": SETTINGS, "parentfield": FIELD}, pluck="name")
    if existing:
        return
    old_rows = frappe.get_all(
        OLD_CHILD,
        filters={"parent": SETTINGS, "parentfield": FIELD},
        fields=["name", "enabled", "reference_doctype", "display_label", "menu_group", "is_favorite", "icon", "sequence", "description"],
        order_by="idx asc",
    )
    if not old_rows:
        return
    doc = frappe.get_single(SETTINGS)
    doc.set(FIELD, [])
    for row in old_rows:
        doc.append(FIELD, {
            "enabled": row.enabled,
            "action_type": "New Document",
            "reference_doctype": row.reference_doctype,
            "display_label": row.display_label,
            "menu_group": row.menu_group,
            "is_favorite": row.is_favorite,
            "icon": row.icon,
            "sequence": row.sequence,
            "description": row.description,
        })
    doc.flags.ignore_permissions = True
    doc.save()
