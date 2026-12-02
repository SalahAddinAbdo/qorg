from pathlib import Path
import json
ROOT=Path(__file__).parents[3]
def test_existing_patches_preserved_and_mobility_once():
 text=(ROOT.parent/"patches.txt").read_text();assert "remove_procurement_contract_doctype" in text and "complete_payroll_workforce_allocation" in text
 assert text.count("qorg.qorg.patches.v2_0.employee_mobility")==1
def test_notification_audit_supports_date_fields():
 text=(ROOT/"qorg/employee_mobility/import_audit.py").read_text();assert '"date_changed"' in text and "row.date_changed" in text
def test_asset_maintenance_team_is_required():
 data=json.loads((ROOT/"qorg/doctype/fleet_settings/fleet_settings.json").read_text());assert any(x["fieldname"]=="maintenance_team" for x in data["fields"])
 api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text();assert "Configure Asset Maintenance Team" in api and '"maintenance_team":team' in api
def test_acceptance_always_disables_tests():
 text=(ROOT.parent/"SERVER_ACCEPTANCE.sh").read_text();assert "trap cleanup EXIT INT TERM" in text and "set-config allow_tests false || true" in text
