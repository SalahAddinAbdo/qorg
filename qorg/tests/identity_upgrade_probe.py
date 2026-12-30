"""Verifies a real upgrade from the preceding source revision; CI site only."""
import frappe


def verify():
    if frappe.local.site != "qorg-upgrade-ci.localhost":
        frappe.throw("Identity upgrade fixture is restricted to the disposable CI site.")
    from qorg.qorg.patches.v6_16.rename_professional_models import MODEL_RENAMES
    for old, new in MODEL_RENAMES:
        assert not frappe.db.exists("DocType", old), old
        assert frappe.db.exists("DocType", new), new
    assert frappe.db.exists("Design Preset", "Identity Migration Probe")
    assert frappe.db.get_single_value("Design System Settings", "login_form_title") == "Identity migration probe"
    row = frappe.db.get_value("Login Slide", {"title": "Identity upgrade child probe"},
                              ["parent", "parenttype", "parentfield"], as_dict=True)
    assert row and row.parent == row.parenttype == "Design System Settings" and row.parentfield == "login_slides", row
    assert any(r.title == "Identity upgrade child probe" for r in frappe.get_single("Design System Settings").login_slides)
    assert frappe.get_meta("Contract").get_field("qorg_contract_type").options == "Contract Type"
    assert frappe.get_meta("Widget Definition").get_field("report_filter_rows").options == "Managed Report Filter"
    # Standard schema sync must remove the old single-column unique
    # constraints while preserving a normal lookup index and all history.
    for doctype, field in (("Travel Report", "travel_request"), ("Vehicle Trip", "vehicle_request"), ("Funding Agreement", "agreement_reference")):
        assert not frappe.get_meta(doctype).get_field(field).unique, (doctype, field)
        assert not frappe.db.get_column_index("tab" + doctype, field, unique=True), (doctype, field)
        assert frappe.db.get_column_index("tab" + doctype, field, unique=False), (doctype, field)
    return {"verified": True, "models": len(MODEL_RENAMES), "history_indexes": 3}
