from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_final_print_reconciliation_is_last_install_and_migrate_hook():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    official = "qorg.qorg.organizational_correspondence.provisioning.provision_official_memorandum"
    final = "qorg.printing.provisioning.reconcile_printing_after_provisioning"
    assert hooks.find(official) < hooks.rfind(final)
    assert "for _qorg_print_hooks in (after_install, after_migrate):" in hooks
    assert "_qorg_print_hooks.append(_qorg_final_print_reconciliation)" in hooks


def test_reconciliation_is_idempotent_and_forced():
    source = (ROOT / "printing" / "provisioning.py").read_text(encoding="utf-8")
    assert "def reconcile_printing_after_provisioning():" in source
    assert "provision_universal_print_formats(force=True)" in source
    assert "provision_print_settings()" not in source
    assert 'frappe.clear_cache(doctype="Print Format")' in source


def test_builder_formats_are_runtime_managed_not_rewritten():
    provisioning = (ROOT / "printing" / "provisioning.py").read_text(encoding="utf-8")
    runtime = (ROOT / "public" / "js" / "browser_print_page_numbering_v3.js").read_text(encoding="utf-8")
    backend = (ROOT / "printing" / "browser_page_numbering.py").read_text(encoding="utf-8")
    assert 'filters={"doc_type": document_type, "disabled": 0, "custom_format": 1}' in provisioning
    assert "frappeParams.print_format" in runtime
    assert "settings.print_format" in runtime
    assert "exact or generic or [None]" in backend


def test_migrate_has_one_final_full_print_sync():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    recruitment = (ROOT / "qorg" / "recruitment_extensions" / "provisioning.py").read_text(encoding="utf-8")
    final = "qorg.printing.provisioning.reconcile_printing_after_provisioning"
    direct = "qorg.printing.provisioning.provision_universal_print_formats"
    assert hooks.count(final) == 1
    assert direct not in hooks
    assert "provision_universal_print_formats(force=True)" not in recruitment
