from frappe import _
import frappe
from qorg.qorg.project_management.grant_settings import grant_settings, validate_funding_agreement

def validate_project_grants(doc, method=None):
    settings=grant_settings(doc.company)
    if not settings.enabled:return
    rows=list(doc.get("custom_funding_sources") or [])
    approved=[row for row in rows if row.funding_status in ("Approved","Partially Approved")]
    primary=[row for row in approved if row.is_primary_donor]
    if len(primary)>1: frappe.throw(_("Only one approved funding source may be marked as primary."))
    for row in approved:
        if settings.require_funding_agreement and not row.funding_agreement:
            frappe.throw(_("Funding Agreement is required for approved funding source row {0}.").format(row.idx))
        if row.funding_agreement:
            validate_funding_agreement(row.funding_agreement,doc.company,doc.name if not doc.is_new() else None,doc.expected_start_date)
