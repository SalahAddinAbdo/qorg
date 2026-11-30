import json,re
from pathlib import Path
ROOT=Path(__file__).parents[3]
APP=ROOT.parent

def schema(name):
 for p in (ROOT/'qorg/doctype').glob('*/*.json'):
  data=json.loads(p.read_text())
  if data.get('name')==name:
   return {f.get('fieldname') for f in data.get('fields',[])}|{'name','parent','parenttype','parentfield','docstatus','creation','modified'}
 raise AssertionError(name)

def test_provisioned_overview_is_not_deleted():
 text=(ROOT/'qorg/project_management/island_provisioning.py').read_text()
 created=set(re.findall(r'"fieldname":"([^"]+)"',text))
 temporary=set(re.findall(r'"(?:Project|Employee)-([^\"]+)"',text.split('TEMPORARY_FIELDS',1)[1].split(')',1)[0]))
 assert 'qorg_project_overview' in created
 assert not (created & temporary)
 assert '"fieldname":"qorg_project_overview"' in text and '"insert_after":"overview_dashboard"' in text

def test_complete_api_uses_real_qorg_fields():
 text=(ROOT/'qorg/project_management/complete_api.py').read_text()
 expected={
  'Budget Period Allocation':['budget_period','allocated_amount','currency','effective_from','effective_to'],
  'Funding Agreement':['agreement_title','donor','status','agreement_currency','agreement_amount','base_amount','start_date','end_date'],
  'Project Funding Source':['donor','funding_status','donor_currency','approved_amount_donor_currency','project_currency','approved_amount_project_currency','contribution_percentage','funding_agreement','funding_start_date','funding_end_date'],
  'Commitment Ledger':['budget_line','budget_period','procurement_process','material_request','currency','requested','reserved','ordered','contracted','accepted','invoiced','paid','open_commitment','available_balance','lifecycle_status','last_lifecycle_date','last_reference_doctype','last_reference_name'],
  'Monthly Effort Certification':['employee','status','start_date','end_date','total_compensated_hours'],
 }
 for dt,fields in expected.items():
  actual=schema(dt)
  assert not (set(fields)-actual), (dt,set(fields)-actual)
  for field in fields: assert f'"{field}"' in text
 assert '_authorized_child_rows' in text

def test_task_extension_wraps_render_tasks_during_setup_for_first_paint():
 text=(ROOT/'public/js/project_task_employee_extension.js').read_text()
 assert 'setup(frm)' in text and 'frm.events?.render_tasks' in text
 assert 'frm.events.render_tasks = enhancedRenderTasks' in text
 assert 'class QOrgProjectTaskList extends Base' in text
 assert 'options.columns.splice' in text and 'options.get_page = async' in text
 assert 'finally' in text and 'frappe.ui.EmbeddedList = Base' in text
 assert 'using the standard list' in text and 'extendExistingList' in text

def test_all_island_reads_are_get_requests():
 for p in (APP/'islands/src').glob('*/Root.vue'):
  text=p.read_text()
  assert text.count('/api/v2/method/')==text.count('method: "GET"')+text.count("method:'GET'")

def test_islands_follow_current_form_component_contract():
 for p in (APP/'islands/src').glob('*/Root.vue'):
  text=p.read_text()
  for prop in ('doctype:', 'name:', 'doc:', 'is_new:', 'read_only:'):
   assert prop in text, (p, prop)
  assert 'const __ = window.__;' in text, p
  assert 'window.frappe?.set_route' not in text, p

def test_navigating_islands_use_host_navigation():
 for name in ('project_finance','document_cycles','employee_workload'):
  text=(APP/'islands/src'/name/'Root.vue').read_text()
  assert 'useHost' in text and 'host.navigate' in text
