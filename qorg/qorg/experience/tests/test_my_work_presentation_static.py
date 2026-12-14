from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / 'page/my_work_center/my_work_center.js'

def test_cards_use_backend_full_counts():
    source = PAGE.read_text()
    assert 'Number(data.total || 0)' in source
    assert 'Number(completeCounts.overdue || 0)' in source
    assert 'Number(providerCounts[c[0]] || 0)' in source
    assert 'Showing a limited set of results' in source

def test_responsibility_section_not_replaced_by_widgets():
    source = PAGE.read_text()
    assert "'mw-responsibilities'" in source and "'mw-attention'" in source
    assert '${boundWidgets.length ? "" :' not in source
    assert 'Additional work views' in source
    assert 'experiencePageComponents?.mount' in source
