import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(slug):
    return json.loads((ROOT / "doctype" / slug / f"{slug}.json").read_text())


def fields(doc):
    return {row["fieldname"]: row for row in doc["fields"]}


def test_journey_form_is_guidance_first_and_simplified():
    doc = load("document_journey")
    f = fields(doc)
    assert f["reference_document_type"]["fieldtype"] == "Link"
    assert f["company"]["fieldtype"] == "Link"
    assert f["guidance_only"]["default"] == "1"
    assert f["guidance_only"]["read_only"] == 1
    assert f["technical_section"]["collapsible"] == 1
    assert f["journey_key"]["read_only"] == 1
    assert f["transitions"]["depends_on"] == "eval:!doc.auto_build_transitions"


def test_stage_inputs_are_meta_driven_and_small():
    doc = load("journey_stage")
    f = fields(doc)
    assert f["document_type"]["fieldtype"] == "Link"
    assert f["document_type"]["options"] == "DocType"
    assert f["completion_policy"]["fieldtype"] == "Select"
    assert f["stage_key"]["read_only"] == 1
    assert f["sequence"]["read_only"] == 1
    assert len([x for x in doc["fields"] if x.get("in_list_view")]) <= 8


def test_transition_stage_selection_is_not_free_text():
    doc = load("journey_transition")
    f = fields(doc)
    assert f["from_stage"]["fieldtype"] == "Autocomplete"
    assert f["to_stage"]["fieldtype"] == "Autocomplete"
    js = (ROOT / "doctype/document_journey/document_journey.js").read_text()
    assert 'set_data(row.get_field?.("from_stage"), options)' in js
    assert 'set_data(row.get_field?.("to_stage"), options)' in js


def test_builtins_are_provisioned_idempotently_and_are_non_blocking():
    source = (ROOT / "experience/journey_provisioning.py").read_text()
    controller = (ROOT / "doctype/document_journey/document_journey.py").read_text()
    assert 'cint(doc.version) >= target_version' in source
    assert 'doc.guidance_only = 1' in source
    assert 'guidance_only = 1' in controller
    assert 'do not restrict' in (ROOT / "doctype/document_journey/document_journey.js").read_text()


def test_field_order_and_child_python_contract():
    for slug in ("document_journey", "journey_stage", "journey_transition"):
        doc = load(slug)
        names = [row["fieldname"] for row in doc["fields"]]
        assert doc["field_order"] == names
        assert len(names) == len(set(names))
        assert (ROOT / f"doctype/{slug}/{slug}.py").exists()
