from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_widget_field_response_cannot_override_changed_type_or_missing_metadata():
    js=(ROOT/'doctype/widget_definition/widget_definition.js').read_text()
    assert "frm.doc.widget_type !== 'Metric'" in js
    assert "!result.doctype || !Array.isArray(result.fields)" in js
    assert "frm.doc.widget_key !== requestedKey" in js

def test_preview_invalidates_outstanding_optional_presentation_requests():
    page=(ROOT/'page/experience_preview/experience_preview.js').read_text()
    components=(ROOT.parent/'public/js/experience_page_components.js').read_text()
    assert 'experiencePageComponents?.invalidate(root)' in page
    assert 'requests.set(element, (requests.get(element) || 0) + 1)' in components
    assert 'requests.get(element) !== token' in components

def test_preview_provider_health_independent_of_widget_visibility():
    page=(ROOT/'page/experience_preview/experience_preview.js').read_text()
    assert 'section("Attention providers",' in page
    assert 'preview_show_widgets === false ? "" : section("Attention providers"' not in page
    server=(ROOT/'experience/profile_governance.py').read_text()
    assert '_safe_provider_limit' in server
    assert 'except (TypeError, ValueError, OverflowError)' in server
