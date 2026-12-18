"""Regression contracts for compact My Work Center and safe record navigation."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PUBLIC=ROOT.parent/'public'

def test_todo_opens_exact_permitted_record():
    provider=(ROOT/'experience/attention_providers.py').read_text()
    assert 'route = ["Form", "ToDo", row.name]' in provider
    assert 'route = ["List", "ToDo", "List"]' not in provider
    js=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    assert "if (route[0] === 'List') return false" in js

def test_compact_workspace_metric_and_responsive_header():
    css=(PUBLIC/'css/experience_shared_pages.css').read_text()
    assert 'block-size:auto;padding:16px 18px' in css
    assert 'flex-direction:column;align-items:flex-start' in css
    assert '@media(max-width:900px)' in css
    assert 'min-height:0' in css
    assert '.mw-item:hover .mw-open-label' in css
    assert '--qorg-wp-primary' in css and '--qorg-wp-secondary' in css
