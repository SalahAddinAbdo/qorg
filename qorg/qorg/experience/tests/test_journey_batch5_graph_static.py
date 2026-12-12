from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
GENERIC=(ROOT/'experience/generic_journeys.py').read_text(); JS=(ROOT.parent/'public/js/journey_experience.js').read_text(); CSS=(ROOT.parent/'public/css/qorg_native_workspace_experience.css').read_text()

def test_graph_contract_is_in_payload():
    assert '"graph": progress["graph"]' in GENERIC
    assert 'evaluate_progress(stages, doctype, definition.get("transitions") or [])' in GENERIC

def test_ui_renders_lanes_and_corrective_paths():
    for token in ('graphMarkup','experience-journey__lane','Corrective paths','Journey branches and parallel routes'):
        assert token in JS
    for token in ('.experience-journey__graph','.experience-journey__lane-rail','html[dir="rtl"]','@media(max-width:767px)'):
        assert token in CSS

def test_graph_remains_advisory():
    source=(ROOT/'experience/journey_graph.py').read_text()
    assert '"guidance_only": True' in source
    assert '"blocking": False' in source
