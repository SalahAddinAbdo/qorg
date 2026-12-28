from __future__ import annotations
import frappe
from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed

EXCLUDED_MODULES={"Core","Desk","Workflow","Email","Printing","Integrations","Data Migration","Custom"}
EXCLUDED_NAMES={"Dynamic Link","DocType Link","DocType Action","Workflow Document State","Workflow Transition","Notification Recipient","Email Template","Custom Field"}

def _eligible_child_doctypes():
    rows=frappe.get_all("DocType",filters={"istable":1,"custom":0},fields=["name","module"])
    return sorted(row.name for row in rows if row.name not in EXCLUDED_NAMES and row.module not in EXCLUDED_MODULES)

def page_break_compatibility_issue(doctype, meta):
    """Known optional integration metadata conflicts; do not customize upstream schema.

    The optional print field triggers validation of every field on the child
    DocType. Report this exact incompatibility before attempting any write.
    Exceptions expire when the upstream metadata or optional dependency is fixed.
    """
    if doctype == "Salary Slip Loan":
        # HRMS ships this child table even without the optional Lending app.
        # Adding an unrelated Custom Field validates its Link options, which
        # may point to DocTypes not installed on this site.
        for fieldname, target in (("loan", "Loan"), ("loan_repayment_entry", "Loan Repayment"),
                                  ("loan_product", "Loan Product")):
            field = meta.get_field(fieldname)
            if field and field.fieldtype == "Link" and field.options == target:
                if not frappe.db.exists("DocType", target):
                    return {"doctype": doctype, "field": fieldname, "target": target,
                            "reason": "optional_lending_doctype_missing"}
        return None
    if doctype != "Bank Transaction Rule Accounts":
        return None
    party = meta.get_field("party")
    pointer = meta.get_field("party_type")
    if (party and party.fieldtype == "Dynamic Link" and party.options == "party_type"
            and pointer and pointer.fieldtype == "Link" and pointer.options == "Party Type"):
        return {
            "doctype": doctype,
            "field": "party",
            "pointer": "party_type",
            "pointer_options": "Party Type",
            "reason": "upstream_dynamic_link_pointer",
        }
    return None


def provision_printable_child_row_page_breaks():
    result={"created_or_updated":[],"adopted":[],"excluded":[],"conflicts":[]}
    definition={"fieldname":"page_break","label":"Page Break After This Row","fieldtype":"Check","default":"0","allow_on_submit":1,"print_hide":1,"in_list_view":0,"in_standard_filter":0,"is_system_generated":1,"module":"QOrg","description":"Starts a new printed page after this row when supported by the selected print format."}
    for doctype in _eligible_child_doctypes():
        meta=frappe.get_meta(doctype)
        existing=meta.get_field("page_break")
        if existing and existing.fieldtype!="Check":
            result["conflicts"].append({"doctype":doctype,"fieldtype":existing.fieldtype}); continue
        if existing and not frappe.db.exists("Custom Field",f"{doctype}-page_break"):
            result["adopted"].append(doctype); continue
        issue = page_break_compatibility_issue(doctype, meta)
        if issue:
            # Preserve any existing page_break value/field; only defer the
            # optional customization on this incompatible upstream model.
            result["excluded"].append(doctype)
            result["conflicts"].append(issue)
            frappe.logger("qorg").warning(
                "Deferred optional page_break for %s: %s (%s).",
                doctype, issue["reason"], issue["field"]
            )
            continue
        create_custom_fields_if_changed({doctype:[definition]},update=True)
        result["created_or_updated"].append(doctype)
    return result
