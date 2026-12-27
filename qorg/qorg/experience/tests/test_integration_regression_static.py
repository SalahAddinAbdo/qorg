from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ASSETS=ROOT.parent/'public'

def test_unchanged_native_assets_and_hook_registration():
    hooks=(ROOT.parent/'hooks.py').read_text()
    assert "'/assets/qorg/js/qorg_smart_desktop_v249.js'" in hooks
    assert "'/assets/qorg/js/workspace_presentation_v239.js'" in hooks
    assert "'/assets/qorg/js/experience_page_components.js'" in hooks

def test_work_item_navigation_is_indexed_within_each_visible_group():
    text=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    assert 'data-work-index' in text and 'data-work-group' in text
    assert 'index < rows.length' in text
    assert 'visible.find(i =>' not in text

def test_transient_optional_api_failure_does_not_destroy_native_content():
    text=(ASSETS/'js/experience_page_components.js').read_text()
    assert 'catch (error)' in text
    assert "root.find('.mw-summary,.mw-more,.eb-metrics,.experience-analytics-panel').remove()" in text
    assert "root.find('.mw-responsibilities,.mw-attention').remove()" not in text
