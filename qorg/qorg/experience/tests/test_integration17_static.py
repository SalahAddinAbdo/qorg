from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
def test_exact_executive_count_and_filter_parity():
    source=(ROOT/'experience/executive_brief.py').read_text()
    assert 'fields=[{"COUNT": "name", "as": "value"}]' in source
    assert 'limit_page_length=501' not in source
    assert '"value": value' in source
    assert '"filters": filters' in source

def test_content_modes_preserve_default_and_configurable_options():
    d=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    fields={x['fieldname']:x for x in d['fields']}
    for prefix in ('executive','my_work','preview'):
        for kind in ('actions','metrics'):
            mode=f'{prefix}_page_{kind}_mode'
            assert fields[mode]['default']=='Extend Defaults'
            assert fields[mode]['options'].splitlines()==['Extend Defaults','Defaults Only','Configured Only','Hide']
    js=(ROOT.parent/'public/js/experience_page_components.js').read_text()
    assert 'function modeVisibility(mode)' in js
    assert "value === 'Extend Defaults' || value === 'Defaults Only'" in js
    assert "value === 'Extend Defaults' || value === 'Configured Only'" in js
