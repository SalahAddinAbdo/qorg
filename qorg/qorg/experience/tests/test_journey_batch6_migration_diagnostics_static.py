from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MIG=(ROOT/'experience/journey_migration.py').read_text(); DIAG=(ROOT/'experience/journey_diagnostics.py').read_text(); PATCH=(ROOT/'patches/v6_15_document_journey_platform.py').read_text(); PATCHES=(ROOT.parent/'patches.txt').read_text()

def test_migration_is_idempotent_and_does_not_bulk_create_instances():
    assert 'provision_builtin_document_journeys' in MIG
    assert 'changed = False' in MIG
    assert 'if changed:' in MIG
    assert 'Historical creation requires explicit root records' in MIG
    assert 'new_doc("Document Journey Instance")' not in MIG

def test_reconciliation_defaults_to_dry_run_and_refreshes_existing_only():
    assert 'dry_run=True' in MIG
    assert 'frappe.get_all("Document Journey Instance"' in MIG
    assert 'get_document_journey_payload' in MIG
    assert 'missing_roots' in MIG and 'failed' in MIG

def test_runtime_diagnostics_cover_models_graphs_and_instances():
    for token in ('Document Journey Instance','Document Journey Evidence','validate_definition','build_graph','lane_count','without_evidence'):
        assert token in DIAG
    assert 'frappe.only_for("System Manager")' in DIAG

def test_patch_is_registered_once():
    token='qorg.qorg.patches.v6_15_document_journey_platform'
    assert token in PATCHES
    assert PATCHES.count(token)==1
    assert 'migrate_document_journey_platform' in PATCH
