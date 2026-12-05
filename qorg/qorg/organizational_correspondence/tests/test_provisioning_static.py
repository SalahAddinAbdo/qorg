from pathlib import Path

def test_translation_and_order_contract():
    root=Path(__file__).parents[1]
    html=(root/"templates"/"official_memorandum.html").read_text()
    assert '{{ _("Details") }}' in html
    assert '{{ _("Amount") }}' in html
    assert '{{ _("Currency") }}' in html
    assert html.find('data-block') < html.find('<p class="closing">')
    assert '.official-memo.rtl .memo-subject,.official-memo.rtl .salutation,.official-memo.rtl .closing{text-align:center}' in html
    assert 'text-decoration:underline' in html


def test_frappe_print_language_contract():
    root=Path(__file__).parents[2]
    meta=(root/"doctype"/"official_memorandum"/"official_memorandum.json").read_text()
    assert '"fieldtype": "Link"' in meta and '"options": "Language"' in meta and '"default": "ar"' in meta
    template=(Path(__file__).parents[1]/"templates"/"official_memorandum.html").read_text()
    assert 'print_lang = frappe.lang or doc.language or "en"' in template
    assert '_(currency_title)' in template
    assert 'content_lang' not in template
