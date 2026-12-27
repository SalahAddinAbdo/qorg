"""Source contract checks for the cumulative My Work Center integration patch.
These do not replace Frappe runtime, browser, permissions or responsive acceptance.
"""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT.parent / 'public'


def test_click_filter_keeps_actionable_records():
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    assert 'data-filter=' in js
    assert 'mw-open-selected' in js
    assert "routeTo(visible[0])" in js
    assert 'data-work-index' in js
    assert "frappe.set_route(...route)" in js


def test_refresh_lifecycle_and_optional_page_presentation():
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    for token in ('page_refresh_seconds', 'visibilitychange', 'refreshQueued',
                  'disposed', 'clearTimeout(refreshTimer)', 'experiencePageComponents?.mount'):
        assert token in js
    shared = (PUBLIC / 'js/experience_page_components.js').read_text()
    for token in ('get_page_presentation', 'modeVisibility', 'response.my_work_cards_managed === true',
                  '.mw-summary', 'response.page_items'):
        assert token in shared


def test_widget_options_have_server_and_browser_consumers():
    meta = json.loads((ROOT / 'doctype/widget_definition/widget_definition.json').read_text())
    fields = {row['fieldname'] for row in meta['fields']}
    for field in ('widget_purpose', 'display_style', 'item_limit', 'show_empty_state',
                  'show_item_count', 'show_item_actions'):
        assert field in fields
    registry = (ROOT / 'experience/widget_registry.py').read_text()
    runtime = (ROOT / 'experience/widget_runtime.py').read_text()
    browser = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    for field in ('display_style', 'item_limit', 'show_empty_state', 'show_item_count', 'show_item_actions'):
        assert field in registry
        assert field in runtime
    for field in ('display_style', 'show_empty_state', 'show_item_count', 'show_item_actions'):
        assert field in browser
    assert 'preview_widget' in runtime
    assert 'BUILTINS' in (ROOT / 'doctype/widget_definition/widget_definition.py').read_text()


def test_approved_widget_presets_match_registry_contract():
    from pathlib import Path
    registry = (ROOT / 'experience/widget_registry.py').read_text()
    editor = (ROOT / 'doctype/widget_definition/widget_definition.js').read_text()
    assert 'qorg.qorg.experience.executive_brief.build_executive_brief' in registry
    assert 'qorg.qorg.experience.executive_brief.build_executive_brief' in editor
    assert 'get_executive_brief' not in editor
    validator = (ROOT / 'doctype/widget_definition/widget_definition.py').read_text()
    assert "method != trusted['provider']" in validator
    assert "self.placement != trusted['placement']" in validator


def test_no_dead_timer_and_empty_widget_state():
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    assert 'let timer = null' not in js
    assert 'genuineEmpty' in js
    assert 'if (!unique.length && !genuineEmpty) return' in js
    assert 'validRoute(i)' in js
