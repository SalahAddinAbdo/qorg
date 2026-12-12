from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_server_side_provider_controls():
    text = (ROOT / "qorg/experience/my_work.py").read_text()
    assert 'permitted = set()' in text
    assert 'my_work_show_tasks' in text and 'my_work_show_alerts' in text
    assert 'selected = [entry for entry in selected' in text

def test_provenance_and_action_kinds():
    text = (ROOT / "qorg/experience/attention.py").read_text()
    assert 'available_action_kinds' in text
    assert 'key in row.get("source_providers"' in text

def test_actual_ui_controls():
    js = (ROOT / "qorg/page/my_work_center/my_work_center.js").read_text()
    assert 'settings.my_work_show_actions' in js
    assert 'settings.my_work_show_overdue' in js
    assert 'settings.page_card_columns' in js
    assert 'settings.page_density' in js
