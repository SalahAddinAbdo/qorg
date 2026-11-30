from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_complete_scope_is_present():
 api=(Path(__file__).parents[1]/'complete_api.py').read_text()
 for token in ('Budget Period Allocation','Funding Agreement','Project Funding Source','Commitment Ledger','GL Entry','Workforce Funding Destination','Timesheet','Effort Certification'):
  assert token in api
 finance=(ROOT.parent/'islands/src/project_finance/Root.vue').read_text()
 for token in ('Budget vs Commitment vs Actual','Funding Agreements and Donors','commitments','actuals'):
  assert token in finance
 cycles=(ROOT.parent/'islands/src/document_cycles/Root.vue').read_text()
 assert 'timeline' in cycles and 'flow' in cycles and 'findings' in cycles
 task=(ROOT/'public/js/project_task_employee_extension.js').read_text()
 assert 'fieldtype: "Link"' in task and 'search_project_assignees' in task
