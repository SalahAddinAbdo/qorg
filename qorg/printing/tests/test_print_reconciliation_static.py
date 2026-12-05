from pathlib import Path

ROOT = Path(__file__).parents[2]


def test_final_print_reconciliation_is_last_install_and_migrate_hook():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    official = "qorg.qorg.organizational_correspondence.provisioning.provision_official_memorandum"
    final = "qorg.printing.provisioning.reconcile_printing_after_provisioning"
    assert hooks.find(official) < hooks.rfind(final)
    assert "for _qorg_print_hooks in (after_install, after_migrate):" in hooks


def test_only_one_final_full_print_sync_in_migrate():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    recruitment = (ROOT / "qorg" / "recruitment_extensions" / "provisioning.py").read_text(encoding="utf-8")
    assert hooks.count("qorg.printing.provisioning.reconcile_printing_after_provisioning") == 1
    assert "qorg.printing.provisioning.provision_universal_print_formats" not in hooks
    assert "provision_universal_print_formats(force=True)" not in recruitment


def test_builder_formats_use_desk_runtime_without_rewriting_html():
    provisioning = (ROOT / "printing" / "provisioning.py").read_text(encoding="utf-8")
    runtime = (ROOT / "public" / "js" / "browser_print_page_numbering_v3.js").read_text(encoding="utf-8")
    assert '"custom_format": 1' in provisioning
    assert 'route[0] !== "print"' in runtime
    assert 'route[1] || ""' in runtime
    assert '[data-fieldname="print_format"]' in runtime
    assert 'frappe.router.on("change", startDeskPrintWhenReady)' in runtime
    assert '[0, 100, 300, 700]' in runtime
    assert 'const RUNTIME_VERSION = "2.3.0"' in runtime


def test_generic_rule_remains_backend_fallback():
    backend = (ROOT / "printing" / "browser_page_numbering.py").read_text(encoding="utf-8")
    assert "exact or generic or [None]" in backend


def test_frappe_printview_is_extended_without_core_override():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    extension = (ROOT / "printing" / "printview_context.py").read_text(encoding="utf-8")
    assert 'extend_website_page_controller_context = {' in hooks
    assert '"frappe.www.printview": "qorg.printing.printview_context"' in hooks
    assert "override_whitelisted_methods" not in extension
    assert "_with_browser_numbering(html, doctype, print_format)" in extension
    assert 'context.get("html")' in extension
    assert 'frappe.form_dict.get("format")' in extension
