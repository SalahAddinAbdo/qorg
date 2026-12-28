"""Runtime-safe final acceptance diagnostics; read-only and System Manager only."""
import frappe
from qorg.qorg.experience.navigation_audit import audit_navigation_files
from qorg.printing.provisioning import upgrade_numbering_asset_urls

@frappe.whitelist()
def run():
    frappe.only_for("System Manager")
    hooks={k:frappe.get_hooks(k) for k in ("app_include_js","app_include_css","web_include_js","web_include_css")}
    flat={k:[str(x) for group in v for x in (group if isinstance(group,(list,tuple)) else [group])] for k,v in hooks.items()}
    duplicates={k:sorted({x for x in values if values.count(x)>1}) for k,values in flat.items()}
    legacy=[]
    if frappe.db.exists("DocType","Print Format"):
        for row in frappe.get_all("Print Format",filters={"custom_format":1},fields=["name","html","css"],limit_page_length=0):
            if any(upgrade_numbering_asset_urls(row.get(key)) != row.get(key) for key in ("html", "css")):
                legacy.append(row.name)
    return {"navigation":audit_navigation_files(),"duplicate_assets":duplicates,"legacy_print_formats":legacy,"ok":not any(duplicates.values()) and not legacy}
