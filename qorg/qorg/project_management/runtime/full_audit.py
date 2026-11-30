"""Unified runtime audit for the Project integration candidate."""
from __future__ import annotations
import importlib
import time
import frappe
from frappe.utils import cint, flt
from .readiness_check import run as readiness_run

METHODS=(
 "qorg.qorg.project_management.insights_api.get_project_task_rows",
 "qorg.qorg.project_management.insights_api.get_project_finance_summary",
 "qorg.qorg.project_management.overview_api.get_project_operational_summary",
 "qorg.qorg.document_cycles.api.get_available_project_cycles",
 "qorg.qorg.document_cycles.api.get_project_document_cycles",
 "qorg.qorg.project_management.employee_insights.get_employee_project_insights",
)

def _finding(severity,code,message,**context): return {"severity":severity,"code":code,"message":message,**context}
def _resolve(path):
 module,name=path.rsplit('.',1); return getattr(importlib.import_module(module),name)

def _sample_project(project=None):
 if project: return project
 rows=frappe.get_list("Project",fields=["name"],order_by="modified desc",limit_page_length=1)
 return rows[0].name if rows else None

def _sample_employee(employee=None):
 if employee: return employee
 rows=frappe.get_list("Employee",filters={"status":"Active"},fields=["name"],order_by="modified desc",limit_page_length=1)
 return rows[0].name if rows else None

def run(project=None,employee=None,performance_warning_seconds=2.0):
 report={"ok":True,"readiness":readiness_run(),"imports":[],"smoke":[],"performance":[],"findings":[]}
 report["findings"].extend(report["readiness"].get("findings",[]))
 for method in METHODS:
  try:_resolve(method);report["imports"].append({"method":method,"ok":True})
  except Exception as exc:
   report["imports"].append({"method":method,"ok":False,"error":str(exc)});report["findings"].append(_finding("Critical","IMPORT_FAILED",str(exc),method=method))
 project=_sample_project(project);employee=_sample_employee(employee)
 checks=[]
 if project:
  checks.extend([
   ("tasks",_resolve(METHODS[0]),{"project":project,"page_length":10}),
   ("finance",_resolve(METHODS[1]),{"project":project}),
   ("overview",_resolve(METHODS[2]),{"project":project}),
   ("cycle_names",_resolve(METHODS[3]),{"project":project}),
  ])
 else: report["findings"].append(_finding("Warning","NO_SAMPLE_PROJECT","No readable Project was available for smoke tests."))
 if employee: checks.append(("employee",_resolve(METHODS[5]),{"employee":employee}))
 else: report["findings"].append(_finding("Warning","NO_SAMPLE_EMPLOYEE","No readable active Employee was available for smoke tests."))
 cycles=[]
 for label,method,kwargs in checks:
  started=time.perf_counter()
  try:
   value=method(**kwargs);elapsed=time.perf_counter()-started
   report["smoke"].append({"check":label,"ok":True,"seconds":round(elapsed,4)})
   report["performance"].append({"check":label,"seconds":round(elapsed,4),"warning":elapsed>flt(performance_warning_seconds)})
   if label=="cycle_names": cycles=value or []
  except Exception as exc:
   report["smoke"].append({"check":label,"ok":False,"error":str(exc)});report["findings"].append(_finding("Critical","SMOKE_FAILED",str(exc),check=label))
 if project:
  for cycle in cycles:
   started=time.perf_counter()
   try:
    graph=_resolve(METHODS[4])(project=project,cycle=cycle);elapsed=time.perf_counter()-started
    ids={node.get("id") for node in graph.get("nodes",[])}
    broken=[edge for edge in graph.get("edges",[]) if edge.get("source") not in ids or edge.get("target") not in ids]
    if broken: report["findings"].append(_finding("Critical","BROKEN_GRAPH_EDGES","Cycle has edges without visible nodes.",cycle=cycle,count=len(broken)))
    report["smoke"].append({"check":f"cycle:{cycle}","ok":not broken,"nodes":len(ids),"edges":len(graph.get("edges",[])),"seconds":round(elapsed,4)})
   except Exception as exc:
    report["smoke"].append({"check":f"cycle:{cycle}","ok":False,"error":str(exc)});report["findings"].append(_finding("Critical","CYCLE_FAILED",str(exc),cycle=cycle))
 report["ok"]=report["readiness"].get("ok",False) and not any(x.get("severity")=="Critical" for x in report["findings"])
 report["summary"]={"critical":sum(1 for x in report["findings"] if x.get("severity")=="Critical"),"warnings":sum(1 for x in report["findings"] if x.get("severity")=="Warning")}
 return report
