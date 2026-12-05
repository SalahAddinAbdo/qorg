import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_mobility_resolver_separates_company_enablement_from_global_policy():
 s=(ROOT/"employee_mobility/settings.py").read_text();ast.parse(s)
 assert 'get_company_effective_setting("enable_travel_management"' in s
 assert 'get_company_effective_setting("enable_fleet_management"' in s
 assert '_single("Travel Settings")' in s and '_single("Fleet Settings")' in s
def test_travel_and_fleet_enforce_company_enablement():
 travel=(ROOT/"employee_mobility/travel.py").read_text(); assert "require_travel_enabled(self.company)" in travel
 hooks=(ROOT.parent/"hooks.py").read_text(); assert "validate_fleet_company" in hooks
def test_single_settings_are_domain_grouped_without_field_loss():
 travel=json.loads((ROOT/"doctype/travel_settings/travel_settings.json").read_text());fleet=json.loads((ROOT/"doctype/fleet_settings/fleet_settings.json").read_text())
 for n in ("general_tab","workflow_tab","security_tab"): assert n in travel["field_order"]
 for n in ("allocation_tab","driver_tab","maintenance_tab"): assert n in fleet["field_order"]
 assert len(travel["field_order"])==len(set(travel["field_order"])); assert len(fleet["field_order"])==len(set(fleet["field_order"]))
