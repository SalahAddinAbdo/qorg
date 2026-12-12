import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_governed_metadata_exists_and_is_neutral():
    for slug, name in (("document_journey", "Document Journey"), ("journey_stage", "Journey Stage"),
                       ("journey_transition", "Journey Transition"), ("journey_profile_row", "Journey Profile Row"),
                       ("journey_provider", "Journey Provider")):
        d = json.loads((ROOT / "doctype" / slug / f"{slug}.json").read_text())
        assert d["name"] == name and d["module"] == "QOrg"


def test_graph_validation_and_server_scoping_contract():
    s = (ROOT / "experience/journey_governance.py").read_text()
    for token in ("self_loop", "unreachable", "cycle", "Return", "Reopen", "invalid_override",
                  "load_managed_definition", "get_applicable_managed_definitions"):
        assert token in s
    assert "frappe.safe_eval" not in s and "ignore_permissions" not in s
    assert 'row.company == company' in s
    assert '"enabled": 1' in s


def test_generic_journeys_merge_builtin_and_managed_definitions():
    s = (ROOT / "experience/generic_journeys.py").read_text()
    assert 'CONTRACT_VERSION = "generic-journey-v2"' in s
    assert 'managed.pop(key, None) or builtin' in s
    assert 'candidates.extend(managed.items())' in s
    assert '"definition_source"' in s and '"transitions"' in s
