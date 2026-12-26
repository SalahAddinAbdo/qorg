import json
import runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
GENERIC=(ROOT/'experience/generic_journeys.py').read_text(); EVENTS=(ROOT/'experience/journey_events.py').read_text(); SERVICE=(ROOT/'experience/journey_instance_service.py').read_text(); HOOKS=(ROOT.parent/'hooks.py').read_text()

def test_read_api_has_no_persistence_side_effect_by_default():
    assert 'def get_document_journey_payload(doctype, name, persist=False)' in GENERIC
    assert 'if persist:' in GENERIC

def test_persistence_runs_after_supported_document_update():
    assert 'enqueue_after_commit=True' in EVENTS
    assert 'deduplicate=True' in EVENTS
    assert 'get_document_journey_payload(doctype, name, persist=False)' in EVENTS
    assert 'root-doctypes' in EVENTS
    assert 'definition.get("stages", ())[0]' in EVENTS
    # Evaluate the final mapping, not the presence of a possibly overwritten literal.
    events = runpy.run_path(str(ROOT.parent / "hooks.py"))["doc_events"]["*"]
    assert events["on_update"] == "qorg.qorg.experience.journey_events.enqueue_refresh"
    assert events["before_insert"] == "qorg.qorg.enterprise_foundation.policy_enforcement.enforce_model_policy"
    assert events["validate"] == "qorg.qorg.workflow.permissions.validate_responsible_user"

def test_instance_identity_is_deterministic_and_unique():
    d=json.loads((ROOT/'doctype/document_journey_instance/document_journey_instance.json').read_text())
    fields={x['fieldname']:x for x in d['fields']}
    assert d['autoname']=='field:instance_key'
    assert fields['instance_key']['unique']==1 and fields['instance_key']['hidden']==1
    assert 'sha256' in SERVICE and 'DJI-' in SERVICE

