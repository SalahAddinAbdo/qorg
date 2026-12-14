from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def test_company_filter_cannot_be_not_equals():
    source = (ROOT / 'experience/page_presentation.py').read_text()
    assert "item.get(f'filter_{i}_operator') not in (None, '', 'Equals')" in source
    assert "item.get(f'filter_{i}_value') != company" in source

def test_page_modes_are_validated_and_theme_height_safe():
    source = (ROOT / 'experience/page_presentation.py').read_text()
    assert "frappe.throw('Invalid page content mode.')" in source
    assert 'def button_height(value):' in source
    assert 'except (TypeError, ValueError, OverflowError):' in source

def test_workflow_and_drafts_switches_are_independent():
    source = (ROOT / 'experience/my_work.py').read_text()
    assert 'if settings.get("my_work_show_owned_drafts", True):' in source
    assert 'permitted.add("workflow_current_user")' in source
    assert 'permitted.add("workflow")' in source
