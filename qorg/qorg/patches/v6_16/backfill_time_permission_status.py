"""Initialize operational status without changing legacy workflow states or balances."""
import frappe
from qorg.qorg.employee_mobility.time_state import status_for


def execute():
    if not frappe.db.has_column("Employee Time Permission", "permission_status"):
        return
    # An unset field on an upgraded DocType is expected. Do not overwrite
    # already initialized operational status, even when workflow is stale.
    for row in frappe.get_all("Employee Time Permission",
        filters={"permission_status": ["is", "not set"]},
        fields=["name", "docstatus", "permission_status", "workflow_state", "reconciliation_status", "processing_status"],
        limit_page_length=0):
        frappe.db.set_value("Employee Time Permission", row.name, "permission_status",
                            status_for(row), update_modified=False)
