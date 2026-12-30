import frappe
from qorg.qorg.enterprise_foundation.custom_fields import create_custom_fields
from qorg.qorg.finance_period_control.permissions import ensure_finance_permissions


def _layout_and_control_fields():
    definitions = {
        "Accounts Settings": [
            {"fieldname":"budget_control_tab","label":"Budget Control","fieldtype":"Tab Break","insert_after":"accounts_settings"},
            {"fieldname":"period_commitment_control_section","label":"Period and Commitment Control","fieldtype":"Section Break","insert_after":"budget_control_tab"},
            {"fieldname":"qorg_enable_period_budget_control","label":"Enable Period Budget Control","fieldtype":"Check","default":"0","insert_after":"period_commitment_control_section"},
            {"fieldname":"qorg_budget_period_basis","label":"Budget Period Basis","fieldtype":"Select","options":"Fiscal Year\nCalendar Month\nCustom Period","default":"Fiscal Year","insert_after":"qorg_enable_period_budget_control","depends_on":"eval:doc.qorg_enable_period_budget_control"},
            {"fieldname":"budget_control_column","label":"","fieldtype":"Column Break","insert_after":"qorg_budget_period_basis"},
            {"fieldname":"qorg_commitment_control_action","label":"Commitment Control Action","fieldtype":"Select","options":"Warn\nStop","default":"Stop","insert_after":"budget_control_column","depends_on":"eval:doc.qorg_enable_period_budget_control"},
        ],
        "Company": [
            {"fieldname":"budget_control_tab","label":"Budget Control","fieldtype":"Tab Break","insert_after":"default_settings"},
            {"fieldname":"default_control_settings_section","label":"Default Control Settings","fieldtype":"Section Break","insert_after":"budget_control_tab"},
            {"fieldname":"qorg_enable_period_budget_control","label":"Enable Period Budget Control","fieldtype":"Check","default":"0","insert_after":"default_control_settings_section"},
            {"fieldname":"qorg_default_budget_period","label":"Default Budget Period","fieldtype":"Link","options":"Budget Period","insert_after":"qorg_enable_period_budget_control","depends_on":"eval:doc.qorg_enable_period_budget_control"},
            {"fieldname":"budget_control_column","label":"","fieldtype":"Column Break","insert_after":"qorg_default_budget_period"},
            {"fieldname":"qorg_commitment_control_action","label":"Commitment Control Action","fieldtype":"Select","options":"Inherit Accounts Settings\nWarn\nStop","default":"Inherit Accounts Settings","insert_after":"budget_control_column","depends_on":"eval:doc.qorg_enable_period_budget_control"},
        ],
        "Project": [
            {"fieldname":"budget_control_section","label":"Budget Control","fieldtype":"Section Break","insert_after":"budgets_tab"},
            {"fieldname":"qorg_budget_control_policy","label":"Budget Control Policy","fieldtype":"Select","options":"Inherit Company\nWarn\nStop\nDisabled","default":"Inherit Company","insert_after":"budget_control_section"},
            {"fieldname":"budget_control_column","label":"","fieldtype":"Column Break","insert_after":"qorg_budget_control_policy"},
            {"fieldname":"qorg_default_budget_period","label":"Default Budget Period","fieldtype":"Link","options":"Budget Period","insert_after":"budget_control_column","depends_on":"eval:doc.qorg_budget_control_policy!='Disabled'"},
        ],
        "Budget": [
            {"fieldname":"synchronization_tab","label":"Synchronization","fieldtype":"Tab Break","hidden":1,"insert_after":"account"},
            {"fieldname":"budget_synchronization_section","hidden":1,"label":"Budget Synchronization","fieldtype":"Section Break","insert_after":"synchronization_tab"},
            {"fieldname":"qorg_managed_budget","hidden":1,"label":"Managed Automatically","fieldtype":"Check","default":"0","read_only":1,"insert_after":"budget_synchronization_section"},
            {"fieldname":"sync_details_column","hidden":1,"label":"","fieldtype":"Column Break","insert_after":"qorg_managed_budget"},
            {"fieldname":"qorg_sync_key","hidden":1,"label":"Synchronization Key","fieldtype":"Data","read_only":1,"unique":1,"insert_after":"sync_details_column"},
            {"fieldname":"qorg_last_synced_on","hidden":1,"label":"Last Synchronized On","fieldtype":"Datetime","read_only":1,"insert_after":"qorg_sync_key"},
        ],
        "Material Request": _material_request_route_fields(),
        "Purchase Order": _procurement_route_fields(),
        "Purchase Invoice": _procurement_route_fields(),
    }
    for rows in definitions.values():
        for row in rows:
            row["module"] = "QOrg"
            row["is_system_generated"] = 1
    return definitions


def _procurement_route_fields():
    common = [
        {"fieldname":"procurement_route_section","label":"Procurement Route and Approval","fieldtype":"Section Break","insert_after":"procurement_control_tab"},
        {"fieldname":"qorg_procurement_method","label":"Approved Procurement Method","fieldtype":"Link","options":"Procurement Method","in_standard_filter":1,"read_only_depends_on":"eval:doc.qorg_route_inherited","insert_after":"procurement_route_section"},
        {"fieldname":"qorg_route_source","label":"Route Source","fieldtype":"Select","options":"Material Request\nProcurement Process\nAward Decision\nPurchase Order\nStandalone Document\nFramework Call Off","read_only":1,"insert_after":"qorg_procurement_method"},
        {"fieldname":"qorg_route_inherited","label":"Route Inherited","fieldtype":"Check","read_only":1,"hidden":1,"insert_after":"qorg_route_source"},
        {"fieldname":"route_source_column","label":"","fieldtype":"Column Break","insert_after":"qorg_route_inherited"},
        {"fieldname":"qorg_procurement_process","label":"Procurement Process","fieldtype":"Link","options":"Procurement Process","read_only":1,"in_standard_filter":1,"insert_after":"route_source_column"},
        {"fieldname":"qorg_award_decision","label":"Award Decision","fieldtype":"Link","options":"Award Decision","read_only":1,"in_standard_filter":1,"insert_after":"qorg_procurement_process"},
        {"fieldname":"route_approval_section","label":"Exception Approval","fieldtype":"Section Break","insert_after":"qorg_award_decision"},
        {"fieldname":"qorg_route_approval_status","label":"Approval Status","fieldtype":"Select","options":"Not Required\nPending\nApproved\nRejected","read_only":1,"in_standard_filter":1,"insert_after":"route_approval_section"},
        {"fieldname":"qorg_route_reason","label":"Exception Reason","fieldtype":"Small Text","insert_after":"qorg_route_approval_status","read_only_depends_on":"eval:doc.qorg_route_inherited"},
        {"fieldname":"route_approval_column","label":"","fieldtype":"Column Break","insert_after":"qorg_route_reason"},
        {"fieldname":"qorg_route_approval_reference","label":"Approval Reference","fieldtype":"Data","insert_after":"route_approval_column","read_only_depends_on":"eval:doc.qorg_route_inherited"},
        {"fieldname":"qorg_route_approved_by","label":"Approved By","fieldtype":"Link","options":"User","read_only":1,"insert_after":"qorg_route_approval_reference"},
        {"fieldname":"qorg_route_approved_on","label":"Approved On","fieldtype":"Datetime","read_only":1,"insert_after":"qorg_route_approved_by"},
    ]
    return common


def _material_request_route_fields():
    return [
        {"fieldname":"procurement_planning_tab","label":"Procurement Planning","fieldtype":"Tab Break","insert_after":"terms_tab"},
        {"fieldname":"route_planning_section","label":"Procurement Route","fieldtype":"Section Break","insert_after":"procurement_planning_tab"},
        {"fieldname":"qorg_route_approval_status","label":"Route Approval Status","fieldtype":"Select","options":"Not Required\nPending\nApproved\nRejected","read_only":1,"in_standard_filter":1,"insert_after":"custom_procurement_method"},
        {"fieldname":"qorg_route_reason","label":"Exception Reason","fieldtype":"Small Text","insert_after":"qorg_route_approval_status"},
        {"fieldname":"route_planning_column","label":"","fieldtype":"Column Break","insert_after":"qorg_route_reason"},
        {"fieldname":"qorg_route_approval_reference","label":"Approval Reference","fieldtype":"Data","insert_after":"route_planning_column"},
        {"fieldname":"qorg_route_approved_by","label":"Approved By","fieldtype":"Link","options":"User","read_only":1,"insert_after":"qorg_route_approval_reference"},
        {"fieldname":"qorg_route_approved_on","label":"Approved On","fieldtype":"Datetime","read_only":1,"insert_after":"qorg_route_approved_by"},
    ]


def _compatibility_cleanup():
    # Old layout sections are retained as records only so upgrades are nondestructive, but hidden.
    old_sections = {
        "Accounts Settings":"qorg_budget_control_section",
        "Company":"qorg_budget_control_section",
        "Project":"qorg_budget_control_section",
        "Budget":"qorg_sync_section",
        "Purchase Order":"qorg_direct_procurement_section",
        "Purchase Invoice":"qorg_direct_procurement_section",
    }
    for dt, fieldname in old_sections.items():
        name = frappe.db.get_value("Custom Field", {"dt":dt,"fieldname":fieldname}, "name")
        if name:
            frappe.db.set_value("Custom Field", name, {"hidden":1,"label":""}, update_modified=False)
    obsolete = {
        "Purchase Order": ("qorg_direct_procurement_section", "direct_procurement_section", "qorg_direct_procurement", "qorg_direct_procurement_reason", "qorg_direct_approval_reference"),
        "Purchase Invoice": ("qorg_direct_procurement_section", "direct_procurement_section", "qorg_direct_procurement", "qorg_direct_procurement_reason", "qorg_direct_approval_reference"),
    }
    for dt, fieldnames in obsolete.items():
        for fieldname in fieldnames:
            name = frappe.db.get_value("Custom Field", {"dt":dt,"fieldname":fieldname}, "name")
            if name:
                frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
    mr_positions = {
        "custom_procurement_policy_rule": "route_planning_section",
        "custom_procurement_method": "custom_procurement_policy_rule",
        "qorg_route_approval_status": "custom_procurement_method",
    }
    for fieldname, insert_after in mr_positions.items():
        name = frappe.db.get_value("Custom Field", {"dt":"Material Request","fieldname":fieldname}, "name")
        if name:
            frappe.db.set_value("Custom Field", name, "insert_after", insert_after, update_modified=False)
    for row in frappe.get_all("Custom Field", filters={"fieldtype":"Column Break"}, fields=["name","label"]):
        if row.label:
            frappe.db.set_value("Custom Field", row.name, "label", "", update_modified=False)


def execute():
    create_custom_fields({k: v for k, v in _layout_and_control_fields().items() if k != "Company"}, update=True)
    _compatibility_cleanup()
    ensure_finance_permissions()
    frappe.clear_cache()


def provision_active_control_fields():
    """Install the current Project and procurement controls on fresh and upgraded sites.

    Historical patches are not run on a fresh install. Do not recreate the
    retired Company/Accounts Settings configuration or native Budget fields,
    and do not run the historical destructive compatibility cleanup here.
    """
    from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed

    definitions = _layout_and_control_fields()
    active = {dt: definitions[dt] for dt in ("Project", "Material Request", "Purchase Order", "Purchase Invoice")}
    # On sites where the historic route section already exists, retain its
    # placement; for a new site supply a dedicated tab and anchor the section.
    for dt in ("Purchase Order", "Purchase Invoice"):
        meta = frappe.get_meta(dt)
        if not meta.has_field("procurement_control_tab") and not meta.has_field("procurement_route_section"):
            active[dt].insert(0, {"fieldname":"procurement_control_tab",
                "label":"Procurement Control","fieldtype":"Tab Break",
                "insert_after":meta.fields[-1].fieldname})
    # Do not reset existing working layouts on every migration. The only
    # existing field requiring semantic repair is Route Source: invoices have
    # always emitted "Purchase Order", which the select omitted.
    pending = {}
    for dt, rows in active.items():
        meta = frappe.get_meta(dt)
        for row in rows:
            existing = meta.get_field(row["fieldname"])
            if not existing:
                if row["fieldname"] == "procurement_route_section" and not any(
                    r["fieldname"] == "procurement_control_tab" for r in rows
                ) and not meta.has_field("procurement_control_tab"):
                    row["insert_after"] = meta.fields[-1].fieldname
                pending.setdefault(dt, []).append(row)
            elif row["fieldname"] == "qorg_route_source" and any(value not in (existing.options or "").splitlines() for value in ("Purchase Order", "Framework Call Off")):
                field = frappe.db.get_value("Custom Field", {"dt":dt,"fieldname":row["fieldname"]}, "name")
                if field:
                    current = frappe.get_doc("Custom Field", field)
                    options = (current.options or "").splitlines()
                    current.options = "\n".join([*options, *(value for value in ("Purchase Order", "Framework Call Off") if value not in options)])
                    current.save(ignore_permissions=True)
    return create_custom_fields_if_changed(pending, update=True)
