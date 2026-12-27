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

def test_selected_modes_gate_configured_metric_rows():
    source = (ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "configured_metrics_visible = doc.get(f'{prefix}_page_metrics_mode') != 'Hide'" in source
    assert 'if configured_metrics_visible else []' in source
    assert 'if not configured_metrics_visible:' not in source
    assert "action_mode['configured']" in source
    assert 'seen_widgets = set()' not in source

def test_executive_native_metrics_and_chart_respect_mode():
    source = (ROOT/'qorg/experience/executive_brief.py').read_text()
    assert 'metrics = []' in source
    assert '"analytics": []' in source
    js = (ROOT/'qorg/page/executive_brief/executive_brief.js').read_text()
    assert 'showNativeAnalytics' not in js
    assert 'experiencePageComponents?.mount' in js
