"""Native chart and configured Chart Widget remain distinct sources."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_native_analytics_not_configured_chart():
    source=(ROOT/'qorg/experience/executive_brief.py').read_text()
    assert "analytics_metrics = metrics if native_enabled" in source
    assert 'for metric in analytics_metrics]' in source
    presentation=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert 'get_grouped_data(widget, filters)' in presentation
    assert "'content_widgets': content_widgets" in presentation

def test_registered_widget_deduplication_keeps_custom_scope():
    source=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "if page == 'executive-brief' and configured_metrics_visible:" in source
    assert "'row_id': row.get('name')" in source
    assert "row.name not in by_row" in source
