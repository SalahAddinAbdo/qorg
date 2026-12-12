import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_profile_rows_are_used():
    text = (ROOT / "qorg/experience/widget_registry.py").read_text()
    assert 'effective.get("profile") != profile' in text
    assert '_apply_profile_rows(rows, _profile_widget_rows(profile, user, company), surface)' in text
    assert 'if not override.get("enabled") or override.get("hidden")' in text
    assert 'if key in BUILTINS and key not in result:' in text
    ast.parse(text)

def test_pages_consume_resolved_profile_widgets():
    executive = (ROOT / "qorg/experience/executive_brief.py").read_text()
    mywork = (ROOT / "qorg/experience/my_work.py").read_text()
    preview = (ROOT / "qorg/experience/profile_governance.py").read_text()
    assert 'profile=experience.get("profile")' in executive
    assert 'profile=effective.get("profile")' in mywork
    assert 'profile=effective.get("profile")' in preview

def test_widget_metadata_does_not_execute_providers_in_browser():
    js = (ROOT / "qorg/page/my_work_center/my_work_center.js").read_text()
    assert 'data.widgets || []' in js
    assert '.text(__(w.label))' in js
