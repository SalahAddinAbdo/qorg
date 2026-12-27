from __future__ import annotations
import json
import frappe
from frappe import _
from frappe.utils import now_datetime
OLD_MAIN="Service and Allowance Accrual";NEW_MAIN="Service Allowance Accrual";OLD_LINE="Service and Allowance Accrual Line";NEW_LINE="Service Allowance Line";REPORT="qorg-service-allowance-name-migration.json"
def inspect_legacy_schema():
    """Read only; distinguish fresh installs from orphaned legacy data."""
    issues = []
    for dt in (OLD_MAIN, OLD_LINE):
        if not frappe.db.exists("DocType", dt) and frappe.db.table_exists(dt):
            count = frappe.db.sql(f"select count(*) from `tab{dt}`")[0][0]
            if count:
                issues.append(f"{dt}: {count} legacy rows exist without DocType metadata; restore schema in a test copy before migration.")
    old_meta = [bool(frappe.db.exists("DocType", dt)) for dt in (OLD_MAIN, OLD_LINE)]
    if any(old_meta) and not all(old_meta):
        issues.append("Only one legacy Service Allowance DocType is present; verify historical data before cleanup.")
    if not all(frappe.db.exists("DocType", dt) for dt in (NEW_MAIN, NEW_LINE)):
        issues.append("Active Service Allowance schema is incomplete.")
    return issues

def migrate_service_allowance_names():
 report={"started_on":str(now_datetime()),"old_main":0,"new_main_before":0,"old_lines":0,"new_lines_before":0,"copied_main":0,"copied_lines":0,"copied_distributions":0,"updated_references":{},"errors":[]}
 if not all(frappe.db.exists("DocType",x) for x in (OLD_MAIN,NEW_MAIN,OLD_LINE,NEW_LINE)):
  report["errors"] = inspect_legacy_schema();report["skipped"]="Legacy or current schema not fully present; no automatic copy performed.";_write(report);return report
 report["old_main"]=frappe.db.count(OLD_MAIN);report["new_main_before"]=frappe.db.count(NEW_MAIN);report["old_lines"]=frappe.db.count(OLD_LINE);report["new_lines_before"]=frappe.db.count(NEW_LINE)
 try:
  report["copied_main"]=_copy_table(OLD_MAIN,NEW_MAIN);report["copied_lines"]=_copy_table(OLD_LINE,NEW_LINE,parenttype=NEW_MAIN);report["copied_distributions"]=_copy_distribution_rows();_validate_parity();report["updated_references"]=_update_known_references()
 except Exception as exc:report["errors"].append(repr(exc));_write(report);raise
 report.update({"finished_on":str(now_datetime()),"new_main_after":frappe.db.count(NEW_MAIN),"new_lines_after":frappe.db.count(NEW_LINE),"ready_for_acceptance":True});_write(report);return report
def audit_legacy_cleanup_readiness():
 result={"old_main":frappe.db.count(OLD_MAIN) if frappe.db.exists("DocType",OLD_MAIN) else 0,"new_main":frappe.db.count(NEW_MAIN) if frappe.db.exists("DocType",NEW_MAIN) else 0,"old_lines":frappe.db.count(OLD_LINE) if frappe.db.exists("DocType",OLD_LINE) else 0,"new_lines":frappe.db.count(NEW_LINE) if frappe.db.exists("DocType",NEW_LINE) else 0,"blocking_references":_blocking_references(),"checked_on":str(now_datetime())}
 result["coverage_errors"]=_coverage_errors() if all(frappe.db.exists("DocType",dt) for dt in (OLD_MAIN,NEW_MAIN,OLD_LINE,NEW_LINE)) else inspect_legacy_schema()
 result["ready"]=not result["coverage_errors"] and not result["blocking_references"]
 _write_named("qorg-service-allowance-cleanup-readiness.json",result);return result
def _copy_table(old_dt,new_dt,parenttype=None):
 old_cols=set(frappe.db.get_table_columns(old_dt));new_cols=set(frappe.db.get_table_columns(new_dt));cols=sorted(old_cols & new_cols)
 if not cols:return 0
 before=set(frappe.get_all(new_dt,pluck="name",limit_page_length=0));select=[]
 for col in cols:
  if col=="parenttype" and parenttype:select.append(f"{frappe.db.escape(parenttype)} as `parenttype`")
  else:select.append(f"`{col}`")
 frappe.db.sql(f"INSERT INTO `tab{new_dt}` ({','.join('`'+x+'`' for x in cols)}) SELECT {','.join(select)} FROM `tab{old_dt}` WHERE `name` NOT IN (SELECT `name` FROM `tab{new_dt}`)")
 return len(set(frappe.get_all(new_dt,pluck="name",limit_page_length=0))-before)
def _distribution_target(row):
 # Older releases nested distributions under the line. The current
 # schema owns the table on the accrual, linked by source_row.
 source_row=row.get("parent") if row.get("parenttype")==OLD_LINE else row.get("source_row")
 line=frappe.db.get_value(NEW_LINE,source_row,["parent","idx","service_item","expense_account","gross_amount","net_payable"],as_dict=True) if source_row else None
 if not line or not line.get("parent"):
  frappe.throw(_("Missing source line for legacy accrual distribution {0}.").format(row.get("name")))
 if row.get("parenttype")==OLD_MAIN and row.get("parent")!=line["parent"]:
  frappe.throw(_("Legacy distribution parent mismatch: {0}.").format(row.get("name")))
 return {"parent":line["parent"],"parenttype":NEW_MAIN,"parentfield":"cost_distributions","source_doctype":NEW_MAIN,"source_child_doctype":NEW_LINE,"source_row":source_row,"source_row_idx":line.get("idx")}

def _copy_distribution_rows():
 if not frappe.db.exists("DocType","Cost Distribution Row"):return 0
 count=0
 for row in frappe.get_all("Cost Distribution Row",filters={"parenttype":["in",[OLD_MAIN,OLD_LINE]]},fields=["*"],limit_page_length=0):
  new_name=f"{row.name}-N"
  target=_distribution_target(row)
  existing=frappe.db.get_value("Cost Distribution Row",new_name,["parent","parenttype","source_row"],as_dict=True)
  if existing:
   if existing.parent!=target["parent"] or existing.parenttype!=NEW_MAIN or existing.source_row not in (None,"",target["source_row"]):
    frappe.throw(_("Legacy distribution copy name conflicts: {0}.").format(new_name))
   # Fix only structural references, never overwrite the migrated amounts.
   frappe.db.set_value("Cost Distribution Row",new_name,target,update_modified=False)
   continue
  values=dict(row);values.update(target);values.update({"name":new_name,"doctype":"Cost Distribution Row"})
  # Controlled schema migration: preserve the complete historical child
  # row and avoid invoking standalone child-table document workflows.
  frappe.get_doc(values).db_insert();count+=1
 return count
def _update_known_references():
 counts={}
 for dt,field in (("Journal Entry","custom_qorg_source_doctype"),("Cost Distribution Ledger","source_doctype"),("Cost Distribution Ledger","distribution_document_type"),("Workflow","document_type"),("Report","ref_doctype"),("Print Format","doc_type"),("Notification","document_type")):
  if not frappe.db.exists("DocType",dt) or not frappe.get_meta(dt).has_field(field):continue
  names=frappe.get_all(dt,filters={field:OLD_MAIN},pluck="name",limit_page_length=0)
  for name in names:frappe.db.set_value(dt,name,field,NEW_MAIN,update_modified=False)
  counts[f"{dt}.{field}"]=len(names)
 return counts
def _blocking_references():
 refs=[]
 for dt,field in (("Journal Entry","custom_qorg_source_doctype"),("Cost Distribution Ledger","source_doctype"),("Cost Distribution Ledger","distribution_document_type"),("Workflow","document_type"),("Report","ref_doctype"),("Print Format","doc_type"),("Notification","document_type")):
  if frappe.db.exists("DocType",dt) and frappe.get_meta(dt).has_field(field):
   count=frappe.db.count(dt,{field:OLD_MAIN})
   if count:refs.append({"doctype":dt,"field":field,"count":count})
 return refs
def _coverage_errors():
 # The active model may have new records created after the copy. Verify
 # old-to-new identity coverage, never equality of global record counts.
 checks=((OLD_MAIN,NEW_MAIN,("company","creation")),(OLD_LINE,NEW_LINE,("parent","creation")))
 errors=[]
 for old_dt,new_dt,keys in checks:
  fields=["name",*keys]
  old=frappe.get_all(old_dt,fields=fields,limit_page_length=0)
  if not old:continue
  new={row["name"]:row for row in frappe.get_all(new_dt,fields=fields,filters={"name":["in",[row["name"] for row in old]]},limit_page_length=0)}
  for row in old:
   target=new.get(row["name"])
   if target is None or any(row.get(k)!=target.get(k) for k in keys):
    errors.append(f"{old_dt}: {row['name']}")
 if frappe.db.exists("DocType","Cost Distribution Row"):
  for row in frappe.get_all("Cost Distribution Row",filters={"parenttype":["in",[OLD_MAIN,OLD_LINE]]},fields=["name","parent","parenttype","source_row"],limit_page_length=0):
   target=frappe.db.get_value("Cost Distribution Row",row["name"]+"-N",["parenttype","parentfield","source_row"],as_dict=True)
   if not target or target.get("parenttype")!=NEW_MAIN or target.get("parentfield")!="cost_distributions" or target.get("source_row")!=(row["parent"] if row["parenttype"]==OLD_LINE else row.get("source_row")):
    errors.append("Cost Distribution Row: "+row["name"])
 return errors
def _validate_parity():
 errors=_coverage_errors()
 if errors:frappe.throw(_("Service Allowance migration coverage failed: {0}. Review migration report.").format(", ".join(errors[:20])))
def _write(report):_write_named(REPORT,report)
def _write_named(name,report):
 with open(frappe.get_site_path("private","files",name),"w",encoding="utf-8") as handle:json.dump(report,handle,ensure_ascii=False,indent=2,default=str)
