"""Upgrade stored print-format references before retiring the legacy implementations."""
import frappe
from qorg.printing.provisioning import upgrade_numbering_asset_urls


def execute():
    if not frappe.db.exists("DocType", "Print Format"):
        return
    fields = ["name", "html", "css", "module", "standard"]
    updates = []
    for row in frappe.get_all("Print Format", fields=fields, limit_page_length=0):
        changed = {key: upgrade_numbering_asset_urls(row.get(key)) for key in ("html", "css")
                   if upgrade_numbering_asset_urls(row.get(key)) != row.get(key)}
        if not changed:
            continue
        if row.standard == "Yes" and row.module != "QOrg":
            frappe.throw(f"Print Format {row.name} is owned by another application and references obsolete numbering assets. Update its source first.")
        updates.append((row.name, changed))
    for name, values in updates:
        # Preserve exact custom HTML/CSS, avoiding revalidation or HTML sanitisation.
        frappe.db.set_value("Print Format", name, values, update_modified=False)
    if updates:
        frappe.clear_cache(doctype="Print Format")
