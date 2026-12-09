import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def catalog():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:return {r[0]:r[1] for r in csv.reader(h) if len(r)>=2}
def test_projects_results_and_funding_terms_are_translated():
 c=catalog();keys=('Project Budget','Funding Source','Budget Line Code','Implementing Partners','Activity Progress','Approved Funding Amount','Result Statement','Utilization Alerts','Transfer Amount','Project Health')
 assert all(c.get(k) and c[k]!=k for k in keys)
def test_domain_validations_preserve_placeholders():
 c=catalog()
 assert '{0}' in c['Project {0} does not exist.']
 assert '{0}' in c['Allocation percentages must equal 100%. Current total: {0}%. Difference: {1}%.'] and '{1}' in c['Allocation percentages must equal 100%. Current total: {0}%. Difference: {1}%.']
 assert '{0}' in c['Account {0} does not belong to Company {1}.'] and '{1}' in c['Account {0} does not belong to Company {1}.']
def test_catalog_keys_remain_unique():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:keys=[r[0] for r in csv.reader(h) if r]
 assert len(keys)==len(set(keys))
