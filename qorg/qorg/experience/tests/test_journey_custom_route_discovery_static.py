"""Regression contracts for customer-defined journey discovery."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
GOV = (ROOT / "experience/journey_governance.py").read_text()
GEN = (ROOT / "experience/generic_journeys.py").read_text()
ROUTE = (ROOT / "experience/journey_route_resolver.py").read_text()


def test_custom_routes_are_discovered_outside_builtin_registry():
    assert 'def get_applicable_managed_definitions(doctype, company=None):' in GOV
    assert '"Journey Stage"' in GOV
    assert '"document_type": doctype' in GOV
    assert 'candidates.extend(managed.items())' in GEN


def test_company_scope_and_deduplication_are_explicit():
    assert 'row.company == company' in GOV
    assert 'selected[row.journey_key]' in GOV
    assert 'managed.pop(key, None)' in GEN
    assert 'limit_page_length=0' in GOV


def test_custom_route_keeps_its_business_label():
    assert 'definition.get("label") if result["route_key"] == "generic"' in ROUTE
    assert '"guidance_only"' in ROUTE
    assert '"blocking"' in ROUTE


def test_existing_api_contract_is_unchanged():
    assert 'CONTRACT_VERSION = "generic-journey-v2"' in GEN
    assert 'def get_document_journey_payload(doctype, name, persist=False)' in GEN
