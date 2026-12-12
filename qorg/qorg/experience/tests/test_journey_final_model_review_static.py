import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def load(slug): return json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text())
def fields(slug): return {x['fieldname']:x for x in load(slug)['fields']}
def test_main_form_uses_balanced_sections_and_system_links():
 d=load('document_journey'); f=fields('document_journey'); assert d['autoname']=='field:journey_key' and d['title_field']=='label'; assert f['reference_document_type']['options']=='DocType'; assert f['company']['options']=='Company' and f['provider']['options']=='Journey Provider'; assert f['transitions']['mandatory_depends_on']=='eval:!doc.auto_build_transitions'; assert all(f[k]['fieldtype']=='Column Break' for k in ('basic_column','advanced_column','technical_column'))
def test_child_grids_are_compact_and_sectioned():
 for slug in ('journey_stage','journey_transition','document_journey_evidence','journey_profile_row'):
  d=load(slug); fs=d['fields']; assert any(x['fieldtype']=='Section Break' for x in fs); assert any(x['fieldtype']=='Column Break' for x in fs); assert sum(int(x.get('columns') or 0) for x in fs if x.get('in_list_view')) <= 8
def test_transition_dependencies_are_complete():
 f=fields('journey_transition'); assert f['branch_key']['mandatory_depends_on']=='eval:doc.transition_type=="Branch"'; assert 'Parallel' in f['parallel_group']['mandatory_depends_on']; assert f['join_policy']['mandatory_depends_on']=='eval:doc.transition_type=="Join"'
def test_instance_and_evidence_links_are_correct():
 i=fields('document_journey_instance'); e=fields('document_journey_evidence'); assert i['root_document']['options']=='root_document_type'; assert i['evidence']['options']=='Document Journey Evidence'; assert e['document_name']['options']=='document_type'
def test_provider_and_profile_links_are_governed():
 assert load('journey_provider')['autoname']=='field:provider_key'; r=fields('journey_profile_row'); assert r['journey']['options']=='Document Journey'; service=(ROOT/'experience/profile_service.py').read_text(); generic=(ROOT/'experience/generic_journeys.py').read_text(); assert '"journey_profiles": journey_profiles' in service; assert 'apply_override' in generic and 'profile_override' in generic
def test_completion_policy_is_consumed():
 generic=(ROOT/'experience/generic_journeys.py').read_text(); evidence=(ROOT/'experience/journey_evidence.py').read_text(); assert 'summarize_evidence(stage_items, stage.get("completion_policy"))' in generic; assert 'def summarize_evidence(items, policy=None)' in evidence
