from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
def test_section_tables_and_no_redundant_models():
 d=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
 f={x['fieldname']:x for x in d['fields']}
 for prefix in ('executive','my_work','preview'):
  assert f[prefix+'_page_sections']['options']=='Experience Page Section'
  assert bool(f[prefix+'_page_sections'].get('hidden')) == (prefix == 'preview')
 assert set(d['field_order'])==set(f)
 child=json.loads((ROOT/'doctype/experience_page_section/experience_page_section.json').read_text())
 assert child['istable']==1
 assert {'section_key','enabled','sequence'}==set(child['field_order'])
def test_all_pages_tagged_and_layout_applied():
 js=(ROOT/'../public/js/experience_page_components.js').read_text()
 assert 'applySections(root, response.sections || [])' in js
 assert 'Fixed page layouts' in js
 for name in ('my_work_center','executive_brief','experience_preview'):
  source=(ROOT/f'page/{name}/{name}.js').read_text()
  assert 'data-page-section' in source
  assert 'experiencePageComponents?.mount' in source
