import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_profile_resolution_and_safe_metadata():
    text=(ROOT/'qorg/experience/widget_registry.py').read_text()
    assert 'effective.get("profile") != profile' in text
    assert 'frappe.get_all("Widget Definition"' in text
    assert '_safe_route(r.route_json)' in text
    assert '_safe_int(override.get("sequence")' in text
    ast.parse(text)

def test_assignment_identity_and_preview_authorization():
    attention=(ROOT/'qorg/experience/attention.py').read_text()
    preview=(ROOT/'qorg/experience/profile_governance.py').read_text()
    assert 'item["provider"] in ("workflow", "todo")' in attention
    assert 'or profile_name:' in preview

def test_unimplemented_fields_disclosed_and_refresh_wired():
    d=json.loads((ROOT/'qorg/doctype/experience_settings/experience_settings.json').read_text())
    fields={f['fieldname']:f for f in d['fields']}
    for name in ('executive_show_actions','page_default_period','preview_allow_draft'):
        assert fields[name]['read_only'] == 1
    for page in ('executive_brief','my_work_center'):
        js=(ROOT/f'qorg/page/{page}/{page}.js').read_text()
        assert 'scheduleRefresh(data.settings || {})' in js
