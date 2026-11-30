"""Unified runtime audit for QOrg project/employee islands and document cycles."""
from __future__ import annotations
import importlib,time,frappe
from frappe.utils import flt
from .readiness_check import run as readiness_run
METHODS={
 "tasks":"qorg.qorg.project_management.insights_api.get_project_task_rows",
 "finance":"qorg.qorg.project_management.insights_api.get_project_finance_summary",
 "overview":"qorg.qorg.project_management.overview_api.get_project_operational_summary",
 "complete_overview":"qorg.qorg.project_management.complete_api.get_project_complete_overview",
 "finance_workspace":"qorg.qorg.project_management.complete_api.get_project_finance_workspace",
 "cycle_names":"qorg.qorg.document_cycles.api.get_available_project_cycles",
 "cycle":"qorg.qorg.document_cycles.api.get_project_document_cycles",
 "employee":"qorg.qorg.project_management.employee_insights.get_employee_project_insights",
 "employee_workspace":"qorg.qorg.project_management.complete_api.get_employee_complete_workspace",
}
def _resolve(path):
 m,n=path.rsplit('.',1); return getattr(importlib.import_module(m),n)
def _finding(severity,code,message,**context): return {"severity":severity,"code":code,"message":message,**context}
def _sample(dt,filters=None):
 rows=frappe.get_list(dt,filters=filters or {},pluck="name",order_by="modified desc",limit_page_length=1); return rows[0] if rows else None
def run(project=None,employee=None,performance_warning_seconds=2.0):
 report={"ok":True,"readiness":readiness_run(),"imports":[],"smoke":[],"performance":[],"findings":[]}; report["findings"].extend(report["readiness"].get("findings",[]))
 resolved={}
 for key,path in METHODS.items():
  try: resolved[key]=_resolve(path); report["imports"].append({"method":path,"ok":True})
  except Exception as exc: report["imports"].append({"method":path,"ok":False,"error":str(exc)}); report["findings"].append(_finding("Critical","IMPORT_FAILED",str(exc),method=path))
 project=project or _sample("Project"); employee=employee or _sample("Employee",{"status":"Active"})
 checks=[]
 if project:
  checks += [("tasks",{"project":project,"page_length":10}),("finance",{"project":project}),("overview",{"project":project}),("complete_overview",{"project":project}),("finance_workspace",{"project":project}),("cycle_names",{"project":project})]
 else: report["findings"].append(_finding("Warning","NO_SAMPLE_PROJECT","No readable Project was available."))
 if employee: checks += [("employee",{"employee":employee}),("employee_workspace",{"employee":employee})]
 else: report["findings"].append(_finding("Warning","NO_SAMPLE_EMPLOYEE","No readable active Employee was available."))
 cycles=[]
 for label,kwargs in checks:
  method=resolved.get(label)
  if not method: continue
  started=time.perf_counter()
  try:
   value=method(**kwargs); elapsed=time.perf_counter()-started
   report["smoke"].append({"check":label,"ok":True,"seconds":round(elapsed,4)}); report["performance"].append({"check":label,"seconds":round(elapsed,4),"warning":elapsed>flt(performance_warning_seconds)})
   if label=="cycle_names": cycles=value or []
  except Exception as exc: report["smoke"].append({"check":label,"ok":False,"error":str(exc)}); report["findings"].append(_finding("Critical","SMOKE_FAILED",str(exc),check=label))
 if project and resolved.get("cycle"):
  for cycle in cycles:
   started=time.perf_counter()
   try:
    graph=resolved["cycle"](project=project,cycle=cycle); elapsed=time.perf_counter()-started; ids={x.get("id") for x in graph.get("nodes",[])}; broken=[x for x in graph.get("edges",[]) if x.get("source") not in ids or x.get("target") not in ids]
    if broken: report["findings"].append(_finding("Critical","BROKEN_GRAPH_EDGES","Cycle has edges without visible nodes.",cycle=cycle,count=len(broken)))
    report["smoke"].append({"check":f"cycle:{cycle}","ok":not broken,"nodes":len(ids),"edges":len(graph.get("edges",[])),"seconds":round(elapsed,4)})
   except Exception as exc: report["smoke"].append({"check":f"cycle:{cycle}","ok":False,"error":str(exc)}); report["findings"].append(_finding("Critical","CYCLE_FAILED",str(exc),cycle=cycle))
 report["ok"]=report["readiness"].get("ok",False) and not any(x.get("severity")=="Critical" for x in report["findings"]); report["summary"]={"critical":sum(x.get("severity")=="Critical" for x in report["findings"]),"warnings":sum(x.get("severity")=="Warning" for x in report["findings"])}
 return report
