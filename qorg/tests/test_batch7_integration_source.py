import ast, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_executive_provider_registration_and_profile_disable():
    text = (ROOT / "qorg/experience/executive_brief.py").read_text()
    assert 'from qorg.qorg.experience import attention_providers' in text
    assert 'if provider_config is None:' in text
    assert 'field not in ("docstatus", "name")' in text
    ast.parse(text)

def test_single_settings_standard_access():
    text = (ROOT / "qorg/experience/page_configuration.py").read_text()
    assert 'frappe.db.get_single_value(' in text
    assert 'get_singles_dict' not in text

def test_disabled_pages_and_no_stale_route_filters():
    my_work = (ROOT / "qorg/page/my_work_center/my_work_center.js").read_text()
    executive = (ROOT / "qorg/page/executive_brief/executive_brief.js").read_text()
    assert 'if (data.disabled)' in my_work
    assert 'frappe.route_options = item.filters || {}' in executive
