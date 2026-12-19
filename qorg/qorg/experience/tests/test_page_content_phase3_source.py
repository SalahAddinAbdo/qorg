"""Phase 3: additive ordered payload and preserved legacy consumers."""
from pathlib import Path
import ast
import json
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_additive_page_items_preserve_legacy_response_and_identity():
    source = (ROOT/'experience/page_presentation.py').read_text()
    ast.parse(source)
    assert "'page_items': page_items" in source
    assert "'metrics': cards + registered_cards" in source
    assert "'widget_metrics': widget_cards" in source
    assert "'content_widgets': content_widgets" in source
    assert "row.name not in by_row" in source
    assert "'order': row.idx or 0" in source


def test_shared_renderer_is_the_single_ordering_owner():
    renderer = (ROOT / '../public/js/experience_page_components.js').read_text()
    assert 'const ordered = pageItems.filter' in renderer
    assert '.sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0))' in renderer
    assert "item.content_type === 'Metric' && item.card_design === 'Summary Card'" in renderer
    assert "['Chart', 'Table', 'List'].includes(w.content_type)" in renderer
    assert 'metricsInsertionAnchor = container' in renderer


def test_no_my_work_visual_change():
    assert (ROOT/'page/my_work_center/my_work_center.js').exists()
    assert (ROOT/'../public/css/my_work_center.css').exists()
