import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICE = (ROOT / "experience/journey_instance_service.py").read_text()
GENERIC = (ROOT / "experience/generic_journeys.py").read_text()
JS = (ROOT.parent / "public/js/journey_experience.js").read_text()


def load(slug):
    return json.loads((ROOT / "doctype" / slug / f"{slug}.json").read_text())


def test_instance_and_evidence_are_standard_qorg_doctypes():
    instance = load("document_journey_instance")
    evidence = load("document_journey_evidence")
    assert instance["module"] == evidence["module"] == "QOrg"
    assert evidence["istable"] == 1
    assert (ROOT / "doctype/document_journey_instance/document_journey_instance.py").exists()
    assert (ROOT / "doctype/document_journey_evidence/document_journey_evidence.py").exists()


def test_instance_is_system_maintained_and_not_publicly_exposed():
    instance = load("document_journey_instance")
    assert [row["role"] for row in instance["permissions"]] == ["System Manager"]
    fields = {row["fieldname"]: row for row in instance["fields"]}
    assert fields["guidance_only"]["default"] == "1"
    assert fields["root_document"]["fieldtype"] == "Dynamic Link"
    assert fields["evidence"]["options"] == "Document Journey Evidence"


def test_saved_evidence_is_permission_checked_and_merged():
    assert 'frappe.has_permission(doctype, "read", name)' in SERVICE
    assert 'merged = {' in SERVICE
    assert 'instance.set("evidence", list(merged.values()))' in SERVICE
    assert 'frappe.log_error' in SERVICE
    assert 'return None' in SERVICE


def test_generic_payload_upserts_instance_but_remains_non_blocking():
    assert "persist_journey_instance" in GENERIC
    assert "enrich_with_saved_instance" in GENERIC
    assert '"blocking": False' in GENERIC
    assert "experience-journey__evidence" in JS
    assert "get_form_link" in JS


def test_grid_has_no_more_than_eight_compact_columns():
    evidence = load("document_journey_evidence")
    assert len([row for row in evidence["fields"] if row.get("in_list_view")]) <= 8
    assert evidence["field_order"] == [row["fieldname"] for row in evidence["fields"]]
