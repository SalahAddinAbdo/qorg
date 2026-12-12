from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESOLVER = (ROOT / "experience/journey_route_resolver.py").read_text()
GENERIC = (ROOT / "experience/generic_journeys.py").read_text()
JS = (ROOT.parent / "public/js/journey_experience.js").read_text()
CSS = (ROOT.parent / "public/css/qorg_native_workspace_experience.css").read_text()


def test_resolver_is_explainable_and_non_blocking():
    for token in ('"reason_code"', '"reason"', '"confidence"', '"guidance_only"', '"blocking"'):
        assert token in RESOLVER
    assert 'result["blocking"] = False' in RESOLVER


def test_material_request_routes_are_covered():
    for route in ("stock_fulfilment", "standard_purchase", "extended_procurement", "asset_purchase"):
        assert route in RESOLVER
    for field in ("material_request_type", "custom_procurement_method", "custom_procurement_next_action", "custom_procurement_type", "custom_estimated_procurement_value"):
        assert field in RESOLVER
    assert '"is_fixed_asset": 1' in RESOLVER


def test_route_projection_filters_and_reconnects_presentation_only():
    assert "apply_route_projection" in GENERIC
    assert '"route": route_resolution' in GENERIC
    assert '"guidance_only": True' in GENERIC
    assert '"blocking": False' in GENERIC
    assert 'CONTRACT_VERSION = "generic-journey-v2"' in GENERIC


def test_route_reason_is_visible_in_form_ui():
    assert "experience-journey__compact-title" in JS and "journey.label" in JS
    assert "Guidance only — navigation remains available" not in JS
    assert "experience-journey__compact-head" in JS
    assert ".experience-journey__route" in CSS
