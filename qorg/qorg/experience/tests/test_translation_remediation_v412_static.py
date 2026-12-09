import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_operational_ui_translation_tranche_two():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:c={r[0]:r[1] for r in csv.reader(h) if len(r)>=2}
 keys=('Actions','Employee Lifecycle','Asset Custody','Project Workplans','Supplier Portal','Attendance Request','Vehicle Trip','Organization Overview','Unsaved Changes','Reset Filters')
 assert all(c.get(k) and c[k]!=k for k in keys)
def test_catalog_remains_unique():
 with (ROOT/'translations/ar.csv').open(encoding='utf-8-sig',newline='') as h:keys=[r[0] for r in csv.reader(h) if r]
 assert len(keys)==len(set(keys))
