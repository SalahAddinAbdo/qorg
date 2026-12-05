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
