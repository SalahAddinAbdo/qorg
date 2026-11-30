from qorg.qorg.project_management.runtime.readiness_check import run
import json
result=run()
print(json.dumps(result, indent=2, default=str))
if not result["ok"]: raise SystemExit(1)
