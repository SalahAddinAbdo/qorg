import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MODES=('Extend Defaults','Defaults Only','Configured Only','Hide')
def test_all_six_page_modes_are_valid_and_default_to_extend():
    settings=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    fields={f.get('fieldname'):f for f in settings['fields']}
    for page in ('executive','my_work','preview'):
        for kind in ('actions','metrics'):
            field=fields[f'{page}_page_{kind}_mode']
            assert field['fieldtype']=='Select'
            assert field['options'].split('\n')==list(MODES)
            assert field['default']=='Extend Defaults'
def test_mode_controller_preserves_both_independent_categories():
    js=(ROOT.parent/'public/js/experience_page_components.js').read_text()
    assert 'function modeVisibility(mode)' in js
    assert 'const visibility = modeVisibility(modes[kind])' in js
    assert "native.prop('hidden', !visibility.native)" in js
    assert "configured.prop('hidden', !visibility.configured)" in js
