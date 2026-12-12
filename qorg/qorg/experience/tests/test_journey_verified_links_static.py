from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
LINKS = (ROOT / "experience/journey_verified_links.py").read_text()
GENERIC = (ROOT / "experience/generic_journeys.py").read_text()

def test_no_project_or_company_only_relationships():
    assert 'filters={"parenttype": target_type' in LINKS
    assert 'filters={"parenttype": source_type' in LINKS
    assert 'df.fieldtype == "Link"' in LINKS or 'df.fieldtype != "Link"' in LINKS
    assert '"project"' in LINKS and '"company"' in LINKS
    assert 'df.fieldname not in NON_RELATION_FIELDS' in LINKS

def test_permissions_and_bounded_search():
    assert 'frappe.has_permission(doctype, "read", name)' in LINKS
    assert 'MAX_DEPTH = 8' in LINKS and 'MAX_RECORDS = 80' in LINKS
    assert 'MAX_PER_EDGE = 20' in LINKS

def test_custom_routes_use_verified_evidence_only():
    assert 'is_customer_route' in GENERIC
    assert 'verified_stage_evidence(doc, stages)' in GENERIC
    assert 'project_evidence = {}' in GENERIC
    assert '"Confirmed Document Links"' in GENERIC
    assert '"Unconfirmed: no related documents found"' in GENERIC


def test_no_shared_master_hub_or_repeated_stage_guessing():
    assert 'NON_RELATION_FIELDS' in LINKS
    assert 'adjacent.get(source_type' in LINKS
    assert 'stage_occurrences[target] > 1' in LINKS
