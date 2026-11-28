import ast,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]

def test_project_cycle_python_syntax():
 for folder in ('project_management','task_management'):
  for p in (ROOT/'qorg/qorg'/folder).rglob('*.py'):ast.parse(p.read_text())
 ast.parse((ROOT/'qorg/hooks.py').read_text())

def test_permission_scope_distinguishes_read_and_write():
 source=(ROOT/'qorg/qorg/project_management/permissions.py').read_text()
 for marker in ('READ_TYPES','WRITE_TYPES','_is_project_manager','can_implement_changes','can_manage_beneficiaries'):
  assert marker in source
 assert 'permission_type in {"submit","cancel","amend","delete","share"}' in source

def test_project_cycle_integrity_registered():
 hooks=(ROOT/'qorg/hooks.py').read_text();guard=(ROOT/'qorg/qorg/project_management/cycle_integrity.py').read_text()
 for doctype in ('Project Result','Project Indicator','Project Workplan Activity','Project Progress Update','Project Closure'):
  assert doctype in hooks
 assert 'validate_project_cycle_links' in hooks
 assert 'Invalid result hierarchy' in guard
 assert 'must belong to Project' in guard

def test_notification_due_logic_and_timeline_reference():
 source=(ROOT/'qorg/qorg/project_management/notification_engine.py').read_text()
 assert 'reference_doctype=doc.doctype' in source
 assert 'reference_name=doc.name' in source
 assert 'return due < today' in source
 assert 'add_days(today,-days)' not in source

def test_task_templates_have_valid_background_css():
 for relative in ('qorg/qorg/task_management/notifications.json','qorg/qorg/task_management/scheduler.py','qorg/qorg/task_management/task_summary_email_template.json'):
  source=(ROOT/relative).read_text()
  assert 'background:{;' not in source

def test_project_doctype_dependencies_resolve():
 for p in (ROOT/'qorg/qorg/doctype').glob('project_*/*.json'):
  d=json.loads(p.read_text());names={x.get('fieldname') for x in d.get('fields',[])}|{'docstatus','workflow_state'}
  for field in d.get('fields',[]):
   for prop in ('depends_on','mandatory_depends_on','read_only_depends_on'):
    for ref in re.findall(r'doc\.([A-Za-z0-9_]+)',str(field.get(prop) or '')):
     assert ref in names,(p,field.get('fieldname'),prop,ref)

def test_all_project_permission_handlers_are_registered():
 hooks=(ROOT/'qorg/hooks.py').read_text()
 doctypes=(
  'Project Result','Project Indicator','Indicator Target Plan','Project Workplan Activity',
  'Project Progress Update','Project Risk','Project Change Request',
  'Project Compliance Deliverable','Project Beneficiary Plan','Project Closure',
 )
 expected = {
  'Project Result': ('project_result_query', 'project_result_has'),
  'Project Indicator': ('project_indicator_query', 'project_indicator_has'),
  'Indicator Target Plan': ('indicator_target_plan_query', 'indicator_target_plan_has'),
  'Project Workplan Activity': ('project_workplan_activity_query', 'project_workplan_activity_has'),
  'Project Progress Update': ('project_progress_update_query', 'project_progress_update_has'),
  'Project Risk': ('project_risk_query', 'project_risk_has'),
  'Project Change Request': ('project_change_request_query', 'project_change_request_has'),
  'Project Compliance Deliverable': ('project_compliance_deliverable_query', 'project_compliance_deliverable_has'),
  'Project Beneficiary Plan': ('project_beneficiary_plan_query', 'project_beneficiary_plan_has'),
  'Project Closure': ('project_closure_query', 'project_closure_has'),
 }
 for doctype in doctypes:
  query_handler, permission_handler = expected[doctype]
  assert doctype in hooks
  assert f'project_management.permissions.{query_handler}' in hooks
  assert f'project_management.permissions.{permission_handler}' in hooks

def test_notification_deduplication_is_document_specific():
 source=(ROOT/'qorg/qorg/project_management/notification_engine.py').read_text()
 assert '"document_type": doc.doctype' in source
 assert '"document_name": doc.name' in source
 assert '_already_sent(user, subject, doc)' in source

def test_project_notification_rules_are_audited_after_provisioning():
 source=(ROOT/'qorg/qorg/project_management/notification_provisioning.py').read_text()
 assert 'def audit_project_notification_configuration' in source
 assert 'audit_project_notification_configuration()' in source
 assert 'notification_record' in source


def test_project_form_layout_is_balanced_and_idempotent():
 import json
 definitions=json.loads((ROOT/'qorg/qorg/project_management/project_issue_custom_fields.json').read_text())['Project']
 fields={row['fieldname']:row for row in definitions}
 assert fields['qorg_project_governance_section']['insert_after']=='company'
 assert fields['custom_project_stage']['insert_after']=='qorg_project_governance_section'
 assert fields['custom_implementation_status']['insert_after']=='custom_funding_status'
 assert fields['qorg_project_governance_column']['insert_after']=='custom_implementation_status'
 assert fields['custom_implementation_modality']['insert_after']=='qorg_project_governance_column'
 assert fields['custom_project_manager']['insert_after']=='qorg_project_owner_column'
 reconciliation=(ROOT/'qorg/qorg/layout_closure/runtime_reconciliation.py').read_text()
 for marker in ('qorg_project_governance_section','qorg_project_governance_column','qorg_project_owner_column'):
  assert marker in reconciliation


def test_all_project_standard_doctype_extensions_are_app_owned():
 import json
 rows=json.loads((ROOT/'qorg/qorg/project_management/project_issue_custom_fields.json').read_text())['Project']
 assert rows
 assert all(row.get('module')=='QOrg' for row in rows)
 assert all(row.get('is_system_generated')==1 for row in rows)
 wrapper=(ROOT/'qorg/qorg/enterprise_foundation/custom_fields.py').read_text()
 assert 'row["module"] = "QOrg"' in wrapper
 assert 'row["is_system_generated"] = 1' in wrapper


def test_finance_period_project_fields_are_explicitly_app_owned():
 source=(ROOT/'qorg/qorg/finance_period_control/setup.py').read_text()
 assert 'row["module"] = "QOrg"' in source
 assert 'row["is_system_generated"] = 1' in source
 for fieldname in ('budget_funding_tab','budget_control_section','qorg_budget_control_policy','qorg_default_budget_period'):
  assert fieldname in source
