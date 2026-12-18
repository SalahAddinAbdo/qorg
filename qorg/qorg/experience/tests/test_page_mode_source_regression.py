"""Regression contracts for mode-controlled page data and native analytics."""
from pathlib import Path
import runpy
ROOT = Path(__file__).resolve().parents[3]
visibility = runpy.run_path(str(ROOT/'qorg/experience/page_modes.py'))['visibility']

def test_four_modes():
    assert visibility('Extend Defaults') == {'native': True, 'configured': True}
    assert visibility('Defaults Only') == {'native': True, 'configured': False}
    assert visibility('Configured Only') == {'native': False, 'configured': True}
    assert visibility('Hide') == {'native': False, 'configured': False}

def test_server_does_not_calculate_hidden_rows():
    source = (ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "if not configured_metrics_visible:" in source
    assert 'rows = []' in source
    assert "action_mode['configured']" in source
    assert 'seen_widgets = set()' in source

def test_executive_native_metrics_and_chart_respect_mode():
    source = (ROOT/'qorg/experience/executive_brief.py').read_text()
    assert "native_enabled = visibility(native_mode)['native']" in source
    assert "if native_enabled and settings.get('executive_show_metrics', True)" in source
    assert "analytics_metrics = metrics if native_enabled" in source
    js = (ROOT/'qorg/page/executive_brief/executive_brief.js').read_text()
    assert 'showNativeAnalytics = settings.executive_show_analytics === true && analytics.length > 0' in js
