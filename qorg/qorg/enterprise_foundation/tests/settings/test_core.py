import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_p0_integrity():
 h=(ROOT.parent/"hooks.py").read_text();assert '_events["validate"] = "qorg.qorg.employee_mobility.settings_events' not in h
 assert 'get_value("Company",company,"qorg_default_budget_period")' not in (ROOT/"finance_period_control/service.py").read_text()
 a=(ROOT/"enterprise_foundation/settings_audit.py").read_text();ast.parse(a);assert 'frappe.only_for("System Manager")' in a and 'configuration_a' in a
def test_p1_budget_line_consumers_and_decisions():
 s=(ROOT/"project_management/grant_settings.py").read_text();ast.parse(s);assert "require_budget_line_for_transaction" in s
 assert "validate_controlled_budget_line" in (ROOT/"employee_mobility/travel.py").read_text()
 assert "validate_controlled_budget_line" in (ROOT/"doctype/service_allowance_accrual/service_allowance_accrual.py").read_text()
 assert (ROOT.parent/"SETTINGS_P1_DECISIONS.md").exists()
def test_p1_layouts():
 b=json.loads((ROOT/"doctype/budget_control_settings/budget_control_settings.json").read_text());assert "related_rules_tab" in b["field_order"]
 a=json.loads((ROOT/"doctype/accountability_settings/accountability_settings.json").read_text());assert all(x in a["field_order"] for x in ("roles_escalation_tab","privacy_attachments_tab")) and a["field_order"][-2:]==["diagnostics_tab","migration_section"]
 f=json.loads((ROOT/"doctype/fleet_settings/fleet_settings.json").read_text());assert all(x in f["field_order"] for x in ("allocation_tab","availability_tab","driver_tab","maintenance_tab","notifications_tab"))
 d=json.loads((ROOT/"doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text());assert "advanced_tokens_tab" in d["field_order"] and any(p.get("permlevel")==1 for p in d["permissions"])
