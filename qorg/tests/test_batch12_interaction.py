from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_quick_actions_reuse_existing_permission_filtered_menu():
    source=(ROOT/'qorg/experience/my_work.py').read_text()
    assert 'from qorg.qorg.design_system.api import get_quick_create_menu' in source
    assert 'get_quick_create_menu().get("items")' in source
    js=(ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    assert 'data.quick_actions.forEach' in js
    assert 'frappe.new_doc(item.doctype)' in js
    assert 'My Workspaces' not in js

def test_widget_filters_use_selected_category():
    js=(ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    assert 'w.items.filter(i => currentFilter === "all"' in js
    assert 'No items match this view.' in js
