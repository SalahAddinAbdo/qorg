import json,frappe
from frappe.utils import flt,now_datetime
from .posting import component_account
from .liabilities import reconcile_liability_payment,liability_policy
from .dimensions import active_dimensions
from .accounting_trace import row_dimensions

def _key(account,row):
    values=row_dimensions(row)
    dims={k:v for k,v in values.items() if v and k not in ("project","cost_center","funding_agreement","budget_line") and k in {d.fieldname for d in active_dimensions()}}
    company_currency=frappe.get_cached_value('Company', row.parent and frappe.db.get_value('Payroll Allocation Run', row.parent, 'company'), 'default_currency') if getattr(row, 'parent', None) else None
    return (account,values.get("project") or '',values.get("cost_center") or '',values.get("funding_agreement") or '',values.get("budget_line") or '',json.dumps(dims,sort_keys=True),company_currency or '')
def _gl_key(row):
    meta=frappe.get_meta("GL Entry");dims={}
    if frappe.db.exists("DocType","Accounting Dimension"):
        for dim in frappe.get_all("Accounting Dimension",filters={"disabled":0},fields=["fieldname"],limit_page_length=0):
            if dim.fieldname not in ("project","cost_center","funding_agreement","budget_line") and meta.has_field(dim.fieldname) and row.get(dim.fieldname):dims[dim.fieldname]=row.get(dim.fieldname)
    company_currency=frappe.get_cached_value('Company', row.get('company'), 'default_currency') if row.get('company') else None
    return (row.account,row.get("project") or '',row.get("cost_center") or '',row.get("funding_agreement") or '',row.get("budget_line") or '',json.dumps(dims,sort_keys=True),company_currency or '')
def reconcile_run(run):
    expected={};actual={}
    for row in run.result_rows:
        if not row.get("included_in_gl",1):continue
        account=row.target_account or component_account(row.salary_component,run.company);key=_key(account,row);expected[key]=expected.get(key,0)+flt(row.company_currency_amount)
    if run.journal_entry:
        fields=["account","debit","credit","project","cost_center","account_currency","company"]
        meta=frappe.get_meta("GL Entry")
        for f in ("funding_agreement","budget_line"):
            if meta.has_field(f):fields.append(f)
        if frappe.db.exists("DocType","Accounting Dimension"):
            fields.extend(x.fieldname for x in frappe.get_all("Accounting Dimension",filters={"disabled":0},fields=["fieldname"],limit_page_length=0) if x.fieldname not in fields and meta.has_field(x.fieldname))
        for row in frappe.get_all("GL Entry",filters={"voucher_type":"Journal Entry","voucher_no":run.journal_entry,"is_cancelled":0},fields=fields,limit_page_length=0):
            if flt(row.debit)<=0:continue
            key=_gl_key(row)
            if key in expected:actual[key]=actual.get(key,0)+flt(row.debit-row.credit)
    run.set("reconciliation_details",[])
    total_difference=0;all_matched=bool(expected and run.journal_entry and frappe.db.get_value("Journal Entry",run.journal_entry,"docstatus")==1)
    for key in sorted(set(expected)|set(actual)):
        exp,act=flt(expected.get(key)),flt(actual.get(key));diff=flt(exp-act);total_difference+=diff;all_matched=all_matched and abs(diff)<0.01;account,project,cost_center,agreement,line,dims,currency=key
        run.append("reconciliation_details",{"layer":"GL Entry","reference_type":"Journal Entry","reference_name":run.journal_entry,"account":account,"project":project,"cost_center":cost_center,"funding_agreement":agreement,"budget_line":line,"currency":currency,"expected_amount":exp,"actual_amount":act,"difference":diff,"status":"Matched" if abs(diff)<0.01 else "Difference","exception_code":"" if abs(diff)<0.01 else "GL_DIMENSION_DIFFERENCE","reconciled_on":now_datetime(),"reconciled_by":frappe.session.user,"dimension_key":dims})
    liability=reconcile_liability_payment(run);liability_status=liability["status"] if liability_policy(run.company)!="Do Not Split" else "Not Applicable"
    for item in liability.get("details",[]):
        references=item.get("payment_entries") or []
        run.append("reconciliation_details",{"layer":"Payment","reference_type":"Payment Entry" if references else "Journal Entry","reference_name":references[-1] if references else run.journal_entry,"salary_component":item.get("salary_component"),"party_type":item.get("party_type"),"party":item.get("party"),"posting_role":"Liability","account":item.get("account"),"expected_amount":item.get("expected_amount"),"actual_amount":item.get("paid_amount"),"paid_amount":item.get("paid_amount"),"outstanding_amount":item.get("outstanding_amount"),"difference":item.get("outstanding_amount"),"payment_date":item.get("payment_date"),"payment_status":item.get("payment_status"),"reversal_reference":item.get("reversal_reference"),"status":"Matched" if item.get("payment_status")=="Paid" else ("Partially Matched" if item.get("payment_status")=="Partly Paid" else "Pending"),"exception_code":"" if item.get("payment_status")=="Paid" else "PAYMENT_MISMATCH","reconciled_on":now_datetime(),"reconciled_by":frappe.session.user})
    status="Matched" if all_matched and liability_status in ("Paid","Not Applicable") else ("Partially Matched" if all_matched else "Difference")
    liability_status={"Paid":"Matched","Partly Paid":"Partially Matched","Overpaid":"Difference"}.get(liability_status,liability_status)
    return {"expected_total":sum(expected.values()),"actual_total":sum(actual.values()),"difference":flt(total_difference),"liability":liability,"liability_status":liability_status,"payment_status":liability_status,"status":status}
