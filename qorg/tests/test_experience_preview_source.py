import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_preview_uses_existing_page_settings_and_widget_registry():
    source = (ROOT / "qorg/experience/profile_governance.py").read_text()
    assert 'effective_page_settings("experience-preview")' in source
    assert 'resolve_widgets(surface=page_name' in source
    assert '"page_health": _page_health(' in source
    ast.parse(source)

def test_preview_is_read_only_and_escapes_data():
    source = (ROOT / "qorg/page/experience_preview/experience_preview.js").read_text()
    assert 'escape_html' in source
    assert 'preview_effective_experience' in source
    assert 'Read-only effective configuration' in source
    assert 'frappe.db.set_value' not in source
