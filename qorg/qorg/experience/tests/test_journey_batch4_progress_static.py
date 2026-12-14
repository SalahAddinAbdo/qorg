import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
GENERIC=(ROOT/'experience/generic_journeys.py').read_text()
JS=(ROOT.parent/'public/js/journey_experience.js').read_text()
CSS=(ROOT.parent/'public/css/qorg_native_workspace_experience.css').read_text()

def test_progress_contract_is_integrated():
    for token in ('evaluate_progress','progress_percent','current_position','progress_counts','current_stage_label'):
        assert token in GENERIC

def test_ui_explains_position_and_state_reason():
    for token in ('Journey progress','Current','state_reason','Partially Completed','Not Applicable'):
        assert token in JS
    assert '.experience-journey__progress-track' in CSS and '.experience-journey__progress-fill' in CSS
    assert '[data-state="ready"]' in CSS

def test_persisted_state_options_cover_progress_vocabulary():
    for slug,field in (("document_journey_instance","current_state"),("document_journey_evidence","state")):
        d=json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text()); f=next(x for x in d['fields'] if x['fieldname']==field)
        for state in ('planned','ready','active','partial','completed','returned','reopened','blocked','cancelled','skipped','not_applicable'):
            assert state in f['options'].splitlines()
