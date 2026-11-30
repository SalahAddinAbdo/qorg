import json
from qorg.qorg.project_management.runtime.full_audit import run
result=run()
print(json.dumps(result,indent=2,default=str))
if not result["ok"]: raise SystemExit(1)
