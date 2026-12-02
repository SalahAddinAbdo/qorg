from __future__ import annotations

import json
from pathlib import Path
import frappe
from frappe.utils import now_datetime
from qorg.qorg.employee_mobility import audit, import_audit, migration, provisioning


def run_runtime(output_path=None,provision=False):
    result={"generated_on":str(now_datetime()),"site":frappe.local.site,"provision_requested":bool(provision)}
    result["imports"]=import_audit.audit_imports()
    result["migration_dry_run"]=migration.dry_run()
    if provision and result["imports"]["passed"] and result["migration_dry_run"]["passed"]:
        result["provisioning"]=provisioning.provision()
    result["runtime"]=audit.audit_runtime()
    result["notifications"]=import_audit.audit_notifications()
    result["snapshot"]=migration.snapshot()
    result["passed"]=all(result[key]["passed"] for key in ("imports","migration_dry_run","runtime","notifications"))
    if output_path:Path(output_path).write_text(json.dumps(result,indent=2,default=str),encoding="utf-8")
    return result


def compare_runs(before_path,after_path,output_path=None):
    before=json.loads(Path(before_path).read_text());after=json.loads(Path(after_path).read_text())
    comparison=migration.compare(before["snapshot"],after["snapshot"])
    comparison["before_passed"]=before.get("passed");comparison["after_passed"]=after.get("passed");comparison["passed"]=all(comparison.values())
    if output_path:Path(output_path).write_text(json.dumps(comparison,indent=2),encoding="utf-8")
    return comparison


def transaction_smoke():
    checks=[]
    for doctype in ("Employee Time Permission","Time Permission Policy","Travel Report","Vehicle Request","Vehicle Trip","Vehicle Inspection","Trip Feedback"):
        meta=frappe.get_meta(doctype);checks.append({"doctype":doctype,"passed":bool(meta and not meta.custom),"is_submittable":bool(meta.is_submittable)})
    for doctype in ("Travel Request","Employee Advance","Expense Claim","Vehicle","Vehicle Log","Attendance Request","Payment Entry","Asset Repair","Asset Maintenance"):
        checks.append({"doctype":doctype,"passed":bool(frappe.db.exists("DocType",doctype)),"standard_reuse":True})
    return {"passed":all(row["passed"] for row in checks),"checks":checks}
