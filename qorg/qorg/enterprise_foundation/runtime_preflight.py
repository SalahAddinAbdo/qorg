from __future__ import annotations
import importlib
import frappe
from qorg.qorg.enterprise_foundation.settings_reconciliation import build_settings_reconciliation_report
REQUIRED_DOCTYPES=("Company Feature Settings","Budget Control Settings","Travel Settings","Fleet Settings","Accountability Settings","Task Management Settings","Feature Control Center","Employee Signature Configuration","Managed Print Format Rule")
REQUIRED_MODULES=("qorg.qorg.enterprise_foundation.effective_settings","qorg.qorg.attendance.settings","qorg.qorg.employee_mobility.settings","qorg.qorg.project_management.grant_settings","qorg.qorg.signatures.resolver")
@frappe.whitelist()
def run_settings_runtime_preflight():
    frappe.only_for("System Manager")
    checks=[]
    for doctype in REQUIRED_DOCTYPES:
        exists=bool(frappe.db.exists("DocType",doctype));checks.append({"check":"doctype","target":doctype,"ok":exists})
    for module in REQUIRED_MODULES:
        try:importlib.import_module(module);checks.append({"check":"import","target":module,"ok":True})
        except Exception as exc:checks.append({"check":"import","target":module,"ok":False,"error":str(exc)})
    settings_count=frappe.db.count("Company Feature Settings");company_count=frappe.db.count("Company")
    checks.append({"check":"company_settings_count","target":"Company Feature Settings","ok":settings_count==company_count,"companies":company_count,"settings":settings_count})
    reconciliation=build_settings_reconciliation_report()
    checks.append({"check":"reconciliation","target":"settings","ok":reconciliation["ok"],"items":reconciliation["items"]})
    return {"ok":all(item["ok"] for item in checks),"checks":checks,"reconciliation":reconciliation}
