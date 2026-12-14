from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/journey_experience.js').read_text()
CSS=(ROOT/'public/css/qorg_native_workspace_experience.css').read_text()
GEN=(ROOT/'qorg/experience/generic_journeys.py').read_text()
ROUTE=(ROOT/'qorg/experience/journey_route_resolver.py').read_text()

def test_compact_header_and_no_verbose_stage_reasons():
    assert 'experience-journey__compact-head' in JS
    assert 'journey.completed_stages' in JS and 'journey.total_stages' in JS and 'experience-journey__compact-title' in JS
    assert 'experience-journey__summary' not in JS
    assert 'Selected monitoring route' not in JS
    assert 'Guidance only' not in JS
    assert 'experience-journey__reason' not in JS

def test_options_follow_applicability_and_configured_names():
    assert 'choices.length > 1' in JS
    assert 'key == "asset_lifecycle"' in GEN
    assert 'if not _material_request_has_asset(doc)' in GEN
    assert 'result["route_label"] = resolution["route_label"]' in ROUTE

def test_compact_stage_responsive():
    assert 'experience-journey__stage' in CSS
    assert 'overflow-wrap:anywhere' in CSS
    assert '@media(max-width:767px)' in CSS
