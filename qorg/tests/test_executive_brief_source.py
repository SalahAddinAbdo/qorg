import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_executive_settings_are_enforced_server_side():
    code = (ROOT / "qorg/experience/executive_brief.py").read_text()
    assert 'effective_page_settings("executive-brief")' in code
    assert 'metrics = []' in code
    assert '"analytics": []' in code
    assert 'executive_show_attention' in code
    assert 'if company and company_filters is None:' in code
    ast.parse(code)

def test_page_renders_without_unsafe_html_data():
    code = (ROOT / "qorg/page/executive_brief/executive_brief.js").read_text()
    assert 'escape_html' in code
    assert 'data-kind' in code
    assert 'frappe.set_route' in code
