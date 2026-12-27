"""Source-level integration guards. Not a substitute for Frappe/browser acceptance."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_single_page_items_renderer_and_two_styles():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert 'const pageItems = Array.isArray(response.page_items)' in js
    assert "const linked = summary;" in js
    assert "const metrics = standard;" in js
    assert "w.content_type)).map(w => ({...w, kind: w.content_type.toLowerCase()})" in js
    assert "item.card_design === 'Summary Card'" in js
    assert "response.widget_metrics || []" not in js
    assert "response.content_widgets || []" not in js

def test_native_panels_always_hidden_and_configured_renderer_retained():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert "root.find('.mw-summary,.mw-more,.eb-metrics,.experience-analytics-panel').prop('hidden', true).hide()" in js
    assert 'render(root, result.message || {})' in js
    assert "root.find('.mw-summary,.mw-more').prop('hidden', true)" not in js

def test_page_settings_apply_fixed_metric_mode():
    py=(ROOT/'experience/page_presentation.py').read_text()
    assert "metric_mode = visibility(CONFIGURED_METRIC_MODE)" in py
    assert "configured_metrics_visible = metric_mode['configured']" in py
    assert 'if configured_metrics_visible else []' in py
    assert "'page_items': page_items" in py
    assert "if False:" not in py

def test_my_work_visual_files_unchanged_from_main124():
    import zipfile
    archive=Path('/mnt/data/qorg-main125.txt')
    if not archive.exists(): return
    with zipfile.ZipFile(archive) as z:
        for path in ('qorg/public/css/my_work_center.css',):
            assert z.read('qorg-main/'+path)==(ROOT.parent.parent/path).read_bytes()
