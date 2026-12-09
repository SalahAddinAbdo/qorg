import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def catalog():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:return {r[0]:r[1] for r in csv.reader(h) if len(r)>=2}
def test_high_frequency_doctype_metadata_has_arabic():
 c=catalog();keys=('Accepted','Account','Additional Details','Cost Center','Evaluation Criteria','Funding Source','Procurement Process','Workflow State','Verification Method','Project Change Request')
 assert all(c.get(k) and c[k]!=k for k in keys)
def test_metadata_descriptions_preserve_meaning_and_catalog_uniqueness():
 c=catalog()
 assert c['Starts a new printed page after this row in managed print formats.'].startswith('يبدأ صفحة')
 assert c['Use Global inherits Experience Settings; Show or Hide overrides it for this profile.']
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:keys=[r[0] for r in csv.reader(h) if r]
 assert len(keys)==len(set(keys))
