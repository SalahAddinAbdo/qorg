import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def catalog():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:return {r[0]:r[1] for r in csv.reader(h) if len(r)>=2}
def test_platform_contract_messages_have_professional_arabic_translations():
 c=catalog()
 for key in ('Document journey','Executive Brief','Experience Preview','Widget Key','Transition Type','More actions','Form progress','Generated under the recipient permissions.'):
  assert key in c and c[key] and c[key]!=key
def test_confirmed_raw_strings_are_wrapped():
 portal=(ROOT/'public/js/external_profile_portal.js').read_text();cv=(ROOT/'qorg/people_and_opportunities/templates/external_person_cv.html').read_text()
 assert '__("Saving...")' in portal and '__("Saved")' in portal and '__("Save Profile")' in portal
 for key in ('Professional Summary','Professional Experience','Training and Certifications'):
  assert f'_("{key}")' in cv
def test_bilingual_print_template_is_explicitly_classified():
 s=(ROOT/'qorg/experience/translation_audit.py').read_text()
 assert 'BILINGUAL_TEMPLATE_PATHS' in s and 'candidate_reference_check_questionnaire.html' in s
 assert "'querySelector' in line_text" in s
def test_arabic_catalog_has_no_duplicate_keys():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:keys=[r[0] for r in csv.reader(h) if r]
 assert len(keys)==len(set(keys))
