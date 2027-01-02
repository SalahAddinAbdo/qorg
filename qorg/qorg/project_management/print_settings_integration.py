from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed

# Print Settings is a standard Frappe Single DocType. Q Org adds only owned
# Custom Fields and never edits the standard DocType JSON.
CUSTOM_FIELDS = {
    "Print Settings": [
        {
            "fieldname": "qorg_managed_formats_section",
            "label": "Print Configuration",
            "fieldtype": "Section Break",
            "insert_after": "print_style",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_rules",
            "label": "Managed Print Format Rules",
            "fieldtype": "Table",
            "options": "Managed Print Format Rule",
            "insert_after": "qorg_managed_formats_section",
            "description": "Create and manage Q Universal formats. Open a row to configure Audit Information and Attachments.",
            "is_system_generated": 1,
        },
        {"fieldname":"qorg_print_fonts_section","label":"Print Font Families","fieldtype":"Section Break","insert_after":"qorg_rules","is_system_generated":1},
        {"fieldname":"qorg_print_font_ar","label":"Default Arabic Print Font","fieldtype":"Select","options":"\nAlmarai\nNoto Sans Arabic\nInter\nArial\nCairo","insert_after":"qorg_print_fonts_section","is_system_generated":1},
        {"fieldname":"qorg_print_font_column","fieldtype":"Column Break","insert_after":"qorg_print_font_ar","is_system_generated":1},
        {"fieldname":"qorg_print_font_en","label":"Default English Print Font","fieldtype":"Select","options":"\nAlmarai\nNoto Sans Arabic\nInter\nArial\nCairo","insert_after":"qorg_print_font_column","is_system_generated":1},
        {"fieldname":"qorg_browser_numbering_section","label":"Browser Print Page Numbering","fieldtype":"Section Break","insert_after":"qorg_print_font_en","is_system_generated":1},

        # Column 1: number appearance and content.
        {"fieldname":"qorg_enable_browser_page_numbers","label":"Enable Browser Page Numbering","fieldtype":"Check","default":"1","description":"Default policy. An enabled model rule can override this. Save changes; reopening the preview uses the new policy.","insert_after":"qorg_browser_numbering_section","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_position","label":"Default Position","fieldtype":"Select","options":"Top Left\nTop Center\nTop Right\nBottom Left\nBottom Center\nBottom Right","default":"Bottom Center","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_enable_browser_page_numbers","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_anchor","label":"Default Anchor","fieldtype":"Select","options":"Automatic\nPage Edge\nBelow Header\nAbove Footer","default":"Automatic","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_number_position","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_format","label":"Default Format","fieldtype":"Select","options":"Number\nNumber of Total\nPage Number\nPage Number of Total","default":"Page Number of Total","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_number_anchor","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_language","label":"Default Language","fieldtype":"Select","options":"Automatic\nArabic\nEnglish","default":"Automatic","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_number_format","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_font_size","label":"Default Font Size (px)","fieldtype":"Int","default":"10","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_number_language","is_system_generated":1},

        # Column 2: placement and footer relationship.
        {"fieldname":"qorg_browser_numbering_column","fieldtype":"Column Break","insert_after":"qorg_default_page_number_font_size","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_first_page","label":"Show on First Page","fieldtype":"Check","default":"1","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_browser_numbering_column","is_system_generated":1},
        {"fieldname":"qorg_default_offset_unit","label":"Default Offset Unit","fieldtype":"Select","options":"mm\n%","default":"mm","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_number_first_page","is_system_generated":1},
        {"fieldname":"qorg_default_horizontal_offset","label":"Default Horizontal Offset","fieldtype":"Float","default":"0","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_offset_unit","is_system_generated":1},
        {"fieldname":"qorg_default_vertical_offset","label":"Default Vertical Offset","fieldtype":"Float","default":"0","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_horizontal_offset","is_system_generated":1},
        {"fieldname":"qorg_default_safe_edge_margin","label":"Default Safe Edge Margin (mm)","fieldtype":"Float","default":"3","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_vertical_offset","is_system_generated":1},
        {"fieldname":"qorg_default_footer_reserve_height","label":"Default Footer Reserve Height (mm)","fieldtype":"Float","default":"12","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_safe_edge_margin","description":"Reserved height for a fixed Letter Head footer when numbering is anchored Above Footer.","is_system_generated":1},
        {"fieldname":"qorg_default_page_number_footer_gap","label":"Default Page Number Footer Gap (mm)","fieldtype":"Float","default":"3","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_footer_reserve_height","description":"Gap between the page number and the fixed footer.","is_system_generated":1},

        # Column 3: physical page geometry.
        {"fieldname":"qorg_browser_numbering_page_column","fieldtype":"Column Break","insert_after":"qorg_default_page_number_footer_gap","is_system_generated":1},
        {"fieldname":"qorg_default_page_size","label":"Default Page Size","fieldtype":"Select","options":"A4\nA3\nA5\nLetter\nLegal\nTabloid\nCustom","default":"A4","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_browser_numbering_page_column","description":"Fallback paper size when the Print Format does not declare an @page size.","is_system_generated":1},
        {"fieldname":"qorg_default_page_orientation","label":"Default Page Orientation","fieldtype":"Select","options":"Portrait\nLandscape","default":"Portrait","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_size","is_system_generated":1},
        {"fieldname":"qorg_default_page_top_margin","label":"Default Top Print Margin (mm)","fieldtype":"Float","default":"10","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_orientation","is_system_generated":1},
        {"fieldname":"qorg_default_page_bottom_margin","label":"Default Bottom Print Margin (mm)","fieldtype":"Float","default":"10","depends_on":"eval:doc.qorg_enable_browser_page_numbers","insert_after":"qorg_default_page_top_margin","is_system_generated":1},
        {"fieldname":"qorg_default_printable_page_height","label":"Custom Printable Page Height (mm)","fieldtype":"Float","default":"277","depends_on":"eval:doc.qorg_enable_browser_page_numbers && doc.qorg_default_page_size==\"Custom\"","insert_after":"qorg_default_page_bottom_margin","description":"Used only for Custom paper size or as a safe fallback when geometry cannot be detected.","is_system_generated":1},
        {
            "fieldname": "qorg_management_section",
            "label": "Managed Format Actions and Status",
            "fieldtype": "Section Break",
            "insert_after": "qorg_default_printable_page_height",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_apply_formats",
            "label": "Apply Managed Print Formats",
            "fieldtype": "Button",
            "insert_after": "qorg_management_section",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_status_column",
            "fieldtype": "Column Break",
            "insert_after": "qorg_apply_formats",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_last_sync_on",
            "label": "Last Sync On",
            "fieldtype": "Datetime",
            "read_only": 1,
            "insert_after": "qorg_status_column",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_last_sync_summary",
            "label": "Last Sync Summary",
            "fieldtype": "Small Text",
            "read_only": 1,
            "insert_after": "qorg_last_sync_on",
            "is_system_generated": 1,
        },
        {
            "fieldname": "qorg_managed_once",
            "label": "Managed Once",
            "fieldtype": "Check",
            "hidden": 1,
            "read_only": 1,
            "default": "0",
            "insert_after": "qorg_last_sync_summary",
            "is_system_generated": 1,
        },
    ]
}

FIELD_CHAIN = (
    ("qorg_managed_formats_section", "print_style"),
    ("qorg_rules", "qorg_managed_formats_section"),
    ("qorg_print_fonts_section", "qorg_rules"),
    ("qorg_print_font_ar", "qorg_print_fonts_section"),
    ("qorg_print_font_column", "qorg_print_font_ar"),
    ("qorg_print_font_en", "qorg_print_font_column"),
    ("qorg_browser_numbering_section", "qorg_print_font_en"),
    ("qorg_enable_browser_page_numbers", "qorg_browser_numbering_section"),
    ("qorg_default_page_number_position", "qorg_enable_browser_page_numbers"),
    ("qorg_default_page_number_anchor", "qorg_default_page_number_position"),
    ("qorg_default_page_number_format", "qorg_default_page_number_anchor"),
    ("qorg_default_page_number_language", "qorg_default_page_number_format"),
    ("qorg_default_page_number_font_size", "qorg_default_page_number_language"),
    ("qorg_browser_numbering_column", "qorg_default_page_number_font_size"),
    ("qorg_default_page_number_first_page", "qorg_browser_numbering_column"),
    ("qorg_default_offset_unit", "qorg_default_page_number_first_page"),
    ("qorg_default_horizontal_offset", "qorg_default_offset_unit"),
    ("qorg_default_vertical_offset", "qorg_default_horizontal_offset"),
    ("qorg_default_safe_edge_margin", "qorg_default_vertical_offset"),
    ("qorg_default_footer_reserve_height", "qorg_default_safe_edge_margin"),
    ("qorg_default_page_number_footer_gap", "qorg_default_footer_reserve_height"),
    ("qorg_browser_numbering_page_column", "qorg_default_page_number_footer_gap"),
    ("qorg_default_page_size", "qorg_browser_numbering_page_column"),
    ("qorg_default_page_orientation", "qorg_default_page_size"),
    ("qorg_default_page_top_margin", "qorg_default_page_orientation"),
    ("qorg_default_page_bottom_margin", "qorg_default_page_top_margin"),
    ("qorg_default_printable_page_height", "qorg_default_page_bottom_margin"),
    ("qorg_management_section", "qorg_default_printable_page_height"),
    ("qorg_apply_formats", "qorg_management_section"),
    ("qorg_status_column", "qorg_apply_formats"),
    ("qorg_last_sync_on", "qorg_status_column"),
    ("qorg_last_sync_summary", "qorg_last_sync_on"),
    ("qorg_managed_once", "qorg_last_sync_summary"),
)

OBSOLETE_LAYOUT_FIELDS = (
    "qorg_print_section",
    "qorg_actions_section",
    "qorg_sync_section",
    "qorg_sync_column",
)



_GRID_PROPERTY_SETTERS = (
    ("include_workflow_status", "in_list_view"),
    ("include_workflow_status", "columns"),
    ("include_signatures", "in_list_view"),
    ("include_signatures", "columns"),
)

def reconcile_managed_print_rule_grid():
    deleted=0
    for fieldname, prop in _GRID_PROPERTY_SETTERS:
        name=f"Managed Print Format Rule-{fieldname}-{prop}"
        if frappe.db.exists("Property Setter",name):
            frappe.delete_doc("Property Setter",name,ignore_permissions=True,force=True)
            deleted+=1
    if deleted:
        frappe.clear_cache(doctype="Managed Print Format Rule")
    return deleted

def provision_print_settings():
    reconcile_managed_print_rule_grid()
    """Provision Q Org fields on the standard Print Settings DocType safely."""
    _remove_obsolete_layout_fields()
    create_custom_fields_if_changed(CUSTOM_FIELDS, update=True)
    _force_owned_field_definitions()
    _configure_rule_fields()
    sync_print_font_options()
    frappe.clear_cache(doctype="Print Settings")
    frappe.clear_cache(doctype="Managed Print Format Rule")


def _remove_obsolete_layout_fields():
    for fieldname in OBSOLETE_LAYOUT_FIELDS:
        name = "Print Settings-" + fieldname
        if frappe.db.exists("Custom Field", name):
            frappe.delete_doc(
                "Custom Field", name, ignore_permissions=True, force=True
            )


def _force_owned_field_definitions():
    """Correct existing site metadata left by earlier layout versions."""
    by_name = {
        row["fieldname"]: row
        for row in CUSTOM_FIELDS["Print Settings"]
    }
    for fieldname, insert_after in FIELD_CHAIN:
        name = "Print Settings-" + fieldname
        definition = by_name[fieldname]
        if not frappe.db.exists("Custom Field", name):
            continue
        values = {
            "label": definition.get("label") or "",
            "fieldtype": definition["fieldtype"],
            "insert_after": insert_after,
            "options": definition.get("options") or "",
            "description": definition.get("description") or "",
            "read_only": int(definition.get("read_only") or 0),
            "hidden": int(definition.get("hidden") or 0),
            "default": definition.get("default") or "",
            "depends_on": definition.get("depends_on") or "",
            "mandatory_depends_on": definition.get("mandatory_depends_on") or "",
            "read_only_depends_on": definition.get("read_only_depends_on") or "",
            "collapsible": int(definition.get("collapsible") or 0),
            "collapsible_depends_on": definition.get("collapsible_depends_on") or "",
            "is_system_generated": 1,
            "module": "QOrg",
        }
        frappe.db.set_value(
            "Custom Field", name, values, update_modified=False
        )


def _configure_rule_fields():
    if not frappe.db.exists("DocType", "Managed Print Format Rule"):
        frappe.throw(_("Managed Print Format Rule is not installed."))

    properties = {
        "print_profile": {
            "options": "Q Universal",
            "default": "Q Universal",
            "read_only": "1",
            "in_list_view": "1",
            "columns": "2",
        },
        "document_type": {"in_list_view": "1", "columns": "3"},
        "enabled": {"in_list_view": "1", "columns": "1"},
        "set_as_default": {
            "label": "Default", "in_list_view": "1", "columns": "1"
        },
        "include_letter_head": {
            "label": "Letter Head", "in_list_view": "1", "columns": "1"
        },
        "include_workflow_status": {
            "label": "Workflow", "in_list_view": "1", "columns": "1"
        },
        "include_signatures": {
            "label": "Signatures", "in_list_view": "1", "columns": "1"
        },
        "include_audit_information": {
            "label": "Audit Information", "in_list_view": "0"
        },
        "include_attachments": {
            "label": "Attachments", "in_list_view": "0"
        },
    }
    for fieldname, field_properties in properties.items():
        for property_name, value in field_properties.items():
            _set_property(
                "Managed Print Format Rule", fieldname, property_name, value
            )


def _set_property(doctype, fieldname, property_name, value):
    name = doctype + "-" + fieldname + "-" + property_name
    property_type = (
        "Int"
        if property_name in ("read_only", "in_list_view", "columns")
        else "Text"
    )
    values = {
        "doctype_or_field": "DocField",
        "doc_type": doctype,
        "field_name": fieldname,
        "property": property_name,
        "property_type": property_type,
        "value": str(value),
    }
    if frappe.db.exists("Property Setter", name):
        doc = frappe.get_doc("Property Setter", name)
        for key, item in values.items():
            doc.set(key, item)
        doc.save(ignore_permissions=True)
    else:
        frappe.get_doc(
            {"doctype": "Property Setter", "name": name, **values}
        ).insert(ignore_permissions=True)


def sync_print_font_options(design_settings=None):
    """Keep server Select validation and the client catalog in agreement.

    Update only the two app-owned fields and the two child options. The type
    stays Select, which avoids an unsupported Select→Autocomplete migration.
    """
    from qorg.printing.font_options import available_print_fonts
    from qorg.qorg.design_system.service import SETTINGS

    fields = ("qorg_print_font_ar", "qorg_print_font_en")
    if not frappe.db.exists("DocType", SETTINGS) or not all(
        frappe.db.exists("Custom Field", "Print Settings-" + name) for name in fields
    ) or not frappe.db.exists("DocType", "Managed Print Format Rule"):
        return

    print_settings = frappe.get_single("Print Settings")
    catalog = available_print_fonts(settings=design_settings, print_settings=print_settings)
    changed = False
    for name, lang in zip(fields, ("ar", "en")):
        options = "\n" + "\n".join(catalog[lang])
        custom = "Print Settings-" + name
        if frappe.db.get_value("Custom Field", custom, "options") != options:
            frappe.db.set_value("Custom Field", custom, "options", options, update_modified=False)
            changed = True
        prop = "Managed Print Format Rule-" + name + "-options"
        if frappe.db.get_value("Property Setter", prop, "value") != options:
            _set_property("Managed Print Format Rule", name, "options", options)
            changed = True
    if changed:
        frappe.clear_cache(doctype="Print Settings")
        frappe.clear_cache(doctype="Managed Print Format Rule")


def validate_print_settings(doc, method=None):
    # Never permit arbitrary CSS or URL fragments in font names.
    from qorg.printing.typography import is_valid_font_family
    for item in [doc, *(doc.get("qorg_rules") or [])]:
        for fieldname in ("qorg_print_font_ar", "qorg_print_font_en"):
            value = item.get(fieldname)
            if value and not is_valid_font_family(value):
                frappe.throw(_("Invalid print font family: {0}").format(value))
            if isinstance(value, str):
                item.set(fieldname, value.strip())
    footer_reserve_value = doc.get("qorg_default_footer_reserve_height")
    footer_gap_value = doc.get("qorg_default_page_number_footer_gap")
    printable_height_value = doc.get("qorg_default_printable_page_height")
    top_margin_value = doc.get("qorg_default_page_top_margin")
    bottom_margin_value = doc.get("qorg_default_page_bottom_margin")
    footer_reserve = flt(12 if footer_reserve_value in (None, "") else footer_reserve_value)
    footer_gap = flt(3 if footer_gap_value in (None, "") else footer_gap_value)
    printable_height = flt(277 if printable_height_value in (None, "") else printable_height_value)
    top_margin = flt(10 if top_margin_value in (None, "") else top_margin_value)
    bottom_margin = flt(10 if bottom_margin_value in (None, "") else bottom_margin_value)
    if not 0 <= footer_reserve <= 40:
        frappe.throw(_("Default footer reserve height must be between 0 and 40 mm."))
    if not 0 <= footer_gap <= 15:
        frappe.throw(_("Default page-number footer gap must be between 0 and 15 mm."))
    if not 100 <= printable_height <= 500:
        frappe.throw(_("Custom printable page height must be between 100 and 500 mm."))
    if not 0 <= top_margin <= 100 or not 0 <= bottom_margin <= 100:
        frappe.throw(_("Default top and bottom print margins must each be between 0 and 100 mm."))
    sizes = {"A3": (297, 420), "A4": (210, 297), "A5": (148, 210),
             "Letter": (215.9, 279.4), "Legal": (215.9, 355.6), "Tabloid": (279.4, 431.8)}
    paper = sizes.get(doc.get("qorg_default_page_size") or "A4")
    if paper:
        page_height = paper[0 if doc.get("qorg_default_page_orientation") == "Landscape" else 1]
        if top_margin + bottom_margin > page_height - 20:
            frappe.throw(_("Top and bottom print margins leave too little printable space."))

    font_size = flt(doc.get("qorg_default_page_number_font_size") or 10)
    if not 8 <= font_size <= 24:
        frappe.throw(_("Default page-number font size must be between 8 and 24 px."))
    safe_margin = flt(doc.get("qorg_default_safe_edge_margin"))
    if not 0 <= safe_margin <= 15:
        frappe.throw(_("Default safe edge margin must be between 0 and 15 mm."))
    unit = doc.get("qorg_default_offset_unit") or "mm"
    limit = 20 if unit == "%" else 30
    if any(abs(flt(doc.get(field))) > limit for field in
           ("qorg_default_horizontal_offset", "qorg_default_vertical_offset")):
        frappe.throw(_("Default page-number offsets must be between -{0} and {0} ({1}).").format(limit, unit))
    for row in doc.get("qorg_rules") or []:
        if row.target_print_format and frappe.db.get_value("Print Format", row.target_print_format, "doc_type") != row.document_type:
            frappe.throw(_("Print Format {0} does not belong to DocType {1}.").format(row.target_print_format,row.document_type))
        if row.page_number_font_size and not 8 <= row.page_number_font_size <= 24:
            frappe.throw(_("Page-number font size must be between 8 and 24 px."))
        if row.position_adjustment_mode == "Custom" and row.offset_unit == "%" and (abs(row.horizontal_offset or 0)>20 or abs(row.vertical_offset or 0)>20): frappe.throw(_("Percentage page-number offsets must be between -20 and 20."))
        if row.position_adjustment_mode == "Custom" and row.offset_unit == "mm" and (abs(row.horizontal_offset or 0)>30 or abs(row.vertical_offset or 0)>30): frappe.throw(_("Millimetre page-number offsets must be between -30 and 30."))
        if row.position_adjustment_mode == "Custom" and not 0 <= (row.safe_edge_margin or 0) <= 15: frappe.throw(_("Safe edge margin must be between 0 and 15 mm."))
    seen = set()
    for row in doc.get("qorg_rules") or []:
        if not row.get("document_type"):
            frappe.throw(
                _("Document Type is required in row {0}.").format(row.idx)
            )
        key = (row.document_type, row.target_print_format or "")
        if key in seen:
            frappe.throw(
                _("Document Type {0} and Print Format {1} are duplicated.").format(
                    row.document_type, row.target_print_format or _("All Print Formats")
                )
            )
        seen.add(key)
        row.print_profile = "Q Universal"


@frappe.whitelist(methods=["POST"])
def apply_print_formats():
    from qorg.printing.provisioning import apply_print_format_settings

    return apply_print_format_settings()
