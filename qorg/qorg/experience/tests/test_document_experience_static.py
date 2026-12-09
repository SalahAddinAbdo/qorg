from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]

def test_document_experience_assets_are_registered_after_component_layer():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    assert "/assets/qorg/js/document_experience.js" in hooks
    assert "/assets/qorg/css/document_experience.css" in hooks
    assert hooks.index("experience_component_runtime.js") < hooks.index("document_experience.js")
    assert hooks.index("experience_components_v2.css") < hooks.index("document_experience.css")

def test_document_experience_is_metadata_driven_and_permission_neutral():
    client = (ROOT / "public/js/document_experience.js").read_text(encoding="utf-8")
    server = (ROOT / "qorg/experience/document_experience.py").read_text(encoding="utf-8")
    for doctype in ("Project", "Material Request", "Purchase Order", "Asset", "Asset Custody", "Travel Report"):
        assert f'"{doctype}"' in server
    assert '$(document).on("form-refresh"' in client
    assert 'frappe.has_permission(doctype, "read", name)' in server
    assert "set_df_property" not in client and "set_value" not in client and "add_custom_button" not in client
    assert ".save(" not in server and "db.set_value" not in server

def test_document_experience_uses_neutral_labels_and_accessible_scoped_css():
    client = (ROOT / "public/js/document_experience.js").read_text(encoding="utf-8")
    css = (ROOT / "public/css/document_experience.css").read_text(encoding="utf-8")
    assert '__("Document context")' in client
    assert "QOrg" not in client and "Q Org" not in client
    assert "html.qorg-surface-form" in css
    assert "border-inline-start" in css
    assert "padding-inline-start" in css
    assert "@media (max-width: 767px)" in css
    assert "!important" not in css
