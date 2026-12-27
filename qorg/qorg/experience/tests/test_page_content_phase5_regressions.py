"""Phase 5 targeted regression guards; runtime acceptance still required."""
from pathlib import Path
import ast
import subprocess
import zipfile
ROOT=Path(__file__).resolve().parents[2]

def test_all_configured_rows_can_reuse_same_widget():
    source=(ROOT/'experience/page_presentation.py').read_text()
    ast.parse(source)
    assert 'seen_widgets' not in source
    assert 'seen_executive' not in source
    assert 'native_metrics_visible' not in source
    assert "'row_id': row.get('name')" in source

def test_both_card_styles_share_one_navigation_resolver():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert 'function resolvedDestination(item)' in js
    assert js.count('const destination = resolvedDestination(item);') == 2
    assert js.count('activateDestination(root, destination)') == 3
    assert "else card.prop('disabled', true).attr('aria-disabled', 'true')" in js
    assert "if (!destination) button.prop('disabled', true)" in js
    assert "frappe.route_options = {...destination.filters};" in js

def test_native_metrics_stay_hidden_on_optional_request_failure():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert "root.find('.mw-summary,.mw-more,.eb-metrics,.experience-analytics-panel').prop('hidden', true).hide()" in js
    mount=js[js.index('async function mount'):]
    assert mount.index('hideNativeMetricContainers(root);') < mount.index('await (options.prefetched')
    assert "root.prepend(notice)" in mount

def test_my_work_js_css_untouched():
    archive=Path('/mnt/data/qorg-main125.txt')
    if not archive.exists(): return
    with zipfile.ZipFile(archive) as z:
        for path in ('qorg/public/css/my_work_center.css',):
            assert z.read('qorg-main/'+path)==(ROOT.parent.parent/path).read_bytes()

def test_js_syntax():
    p=ROOT/'../public/js/experience_page_components.js'
    result=subprocess.run(['node','--check',str(p)],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
