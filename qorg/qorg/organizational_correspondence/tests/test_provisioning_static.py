from pathlib import Path


def test_signed_format_reconciliation_contract():
    source = (Path(__file__).parents[1] / "provisioning.py").read_text(encoding="utf-8")
    assert 'frappe.form_dict.get("letterhead")' in source
    assert 'qorg-memo-letter-head as a marker' in source
    assert '"standard": "No"' in source
    assert 'doc.standard == "Yes"' in source
    assert 'config.set("signature_mappings", [])' not in source
    assert 'frappe.get_single("Print Settings")' in source
