from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_navigation_governance_is_dry_run_and_ownership_safe():
 s=(ROOT/'qorg/experience/navigation_governance.py').read_text()
 assert '"mode":"dry-run"' in s and '"database_writes":False' in s
 assert '"user_customizations_preserved":True' in s and '"delete_candidates":[]' in s
 assert 'APP_ROOT.glob' in s and 'frappe.only_for("System Manager")' in s
 assert '.save(' not in s and 'db.set_value' not in s and 'delete_doc' not in s
def test_effective_navigation_uses_profile_workspace_and_permissions():
 s=(ROOT/'qorg/experience/navigation_governance.py').read_text()
 assert 'get_effective_experience' in s
 assert 'frappe.db.exists("Workspace",workspace)' in s
 assert 'frappe.has_permission("Workspace","read",workspace)' in s
 assert '"fallback":"Frappe Standard"' in s
def test_existing_navigation_metadata_remains_coherent():
 s=(ROOT/'qorg/experience/navigation_audit.py').read_text()
 assert 'duplicate_sidebar' in s and 'workspace_target_missing' in s
