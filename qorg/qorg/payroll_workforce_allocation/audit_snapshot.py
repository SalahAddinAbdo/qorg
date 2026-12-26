import json
from .utils import stable_hash

RESULT_FIELDS = ("employee","salary_slip","salary_component","component_category","component_classification",
    "project","cost_center","funding_agreement","budget_line","funding_type","allocated_amount","currency",
    "company_currency_amount","exchange_rate","policy_reference","dimension_snapshot","target_account","source_account",
    "party_type","party","posting_role","included_in_gl","approval_reference_type","approval_reference")

def build_snapshot(run):
    data={"engine_version":"3.0.3","payroll_entry":run.payroll_entry,"company":run.company,
          "company_currency":run.company_currency,"start_date":run.start_date,"end_date":run.end_date,
          "posting_date":run.posting_date,"source_fingerprint":run.source_fingerprint,
          "results":[{f:r.get(f) for f in RESULT_FIELDS} for r in run.result_rows],
          "exceptions":[{"type":r.exception_type,"severity":r.severity,"resolved":r.resolved,"reference":r.approval_reference} for r in run.exceptions]}
    return json.dumps(data,sort_keys=True,default=str), stable_hash(data)
