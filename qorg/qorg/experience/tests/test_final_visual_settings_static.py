from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PUBLIC=ROOT.parent/'public'
def test_visual_tokens_and_native_cards():
    css=(PUBLIC/'css/experience_page_components.css').read_text()
    for token in ('--experience-unified-radius','--experience-unified-gap','--experience-button-height','.mw-card','.experience-executive-metrics > button','[dir="rtl"]'):
        assert token in css
    api=(ROOT/'experience/page_presentation.py').read_text()
    assert "'button_height':" in api
    assert "SECTIONS = {" in api and "'page_items': page_items" in api

def test_technical_widget_fields_are_progressively_disclosed():
    script=(ROOT/'doctype/widget_definition/widget_definition.js').read_text()
    assert "frm.toggle_display(field, visible)" in script
    assert "frm.remove_custom_button" in script
    assert "frm.trigger('load_metric_fields')" in script

def test_preview_is_explicit_sample_not_fake_live_data():
    script=(ROOT/'page/experience_preview/experience_preview.js').read_text()
    assert 'ep-component-sample' in script
    assert 'Header preview' in script
    assert 'Quick action preview' in script
    assert 'Local preview only. No settings are saved.' in script
