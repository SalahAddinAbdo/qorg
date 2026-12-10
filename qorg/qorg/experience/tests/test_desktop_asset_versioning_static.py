from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HOOKS=(ROOT/'hooks.py').read_text()
RUNTIME=ROOT/'public/js/qorg_smart_desktop_v223.js'

def test_desktop_runtime_uses_a_new_versioned_public_url():
    assert "/assets/qorg/js/qorg_smart_desktop_v223.js" in HOOKS
    assert "/assets/qorg/js/qorg_smart_desktop.js" not in HOOKS
    assert RUNTIME.exists()
    assert not (ROOT/'public/js/qorg_smart_desktop_v220.js').exists()

def test_versioned_runtime_exposes_diagnostics_before_async_work():
    source=RUNTIME.read_text()
    marker=source.index('window.qorgSmartDesktop')
    api_call=source.index('frappe.call')
    assert marker < api_call
    assert 'version: "2.2.3"' in source
    assert 'document.documentElement.dataset.qorgSmartDesktop = "2.2.3"' in source
