from pathlib import Path
def test_contract():
 s=(Path(__file__).parents[1]/"provisioning.py").read_text();assert 'get_single("Print Settings")' in s;assert 'page_number_mode":"Show"' in s;assert 'config.set("signature_mappings", [])' not in s;assert 'qorg-browser-print-context' in (Path(__file__).parents[1]/"templates"/"official_memorandum.html").read_text()


def test_letter_head_and_custom_format_contract():
    root=Path(__file__).parents[1]
    signed=(root/"templates"/"official_memorandum.html").read_text(encoding="utf-8")
    manual=(root/"templates"/"official_memorandum_without_signatures.html").read_text(encoding="utf-8")
    provisioning=(root/"provisioning.py").read_text(encoding="utf-8")
    for html in (signed,manual):
        assert 'class="hidden-pdf letter-head-container"' in html
        assert 'id="footer-html" class="visible-pdf universal-footer"' in html
        assert '{{ footer }}' in html
        assert 'frappe.form_dict.get("letterhead")' not in html
    assert '"standard":"No"' in provisioning
