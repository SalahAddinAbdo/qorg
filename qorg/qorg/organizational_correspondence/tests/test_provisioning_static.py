from pathlib import Path


def test_non_destructive_provisioning_contract():
    source=(Path(__file__).parents[1]/"provisioning.py").read_text(encoding="utf-8")
    assert 'config.set("signature_mappings", [])' not in source
    assert 'current_hash in managed_hashes' in source
    assert 'if row.get(fieldname) in (None, "")' in source
    assert 'Extra mappings and all nonblank administrator settings are deliberately retained' in source
    assert 'Do not delete duplicates or overwrite administrator choices' in source
    assert 'frappe.get_single("Print Settings")' in source
    assert 'frappe.get_meta("Print Settings").has_field("qorg_rules")' in source
    assert 'frappe.get_single("Q Org Design System Settings")' not in source
