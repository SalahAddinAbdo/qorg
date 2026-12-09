"""Read-only navigation curation and ownership-safe cleanup planning."""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path
import frappe
from qorg.qorg.experience.navigation_audit import APP_ROOT, audit_navigation_files
from qorg.qorg.experience.profile_service import get_effective_experience

def _files(kind): return sorted(APP_ROOT.glob(f"*/{kind}/*/*.json"))
def _load(path): return json.loads(path.read_text(encoding="utf-8"))
def source_inventory():
    links=[]; workspaces=[]
    for path in _files("workspace"):
        d=_load(path); workspaces.append({"name":d.get("name"),"module":d.get("module"),"app":d.get("app"),"path":str(path)})
    for path in _files("sidebar"):
        d=_load(path)
        for index,item in enumerate(d.get("items") or []):
            if item.get("type") == "Link": links.append({"sidebar":d.get("name"),"index":index,"label":item.get("label"),"link_type":item.get("link_type"),"link_to":item.get("link_to"),"path":str(path)})
    identities=Counter((x["sidebar"],x["link_type"],x["link_to"]) for x in links)
    duplicates=[x for x in links if identities[(x["sidebar"],x["link_type"],x["link_to"])]>1]
    return {"workspaces":workspaces,"links":links,"duplicates":duplicates}

def build_cleanup_plan():
    inventory=source_inventory(); actions=[]
    for item in inventory["duplicates"]:
        actions.append({"decision":"consolidate","reason":"Duplicate target inside the same application-owned Sidebar source.",**item})
    for item in inventory["links"]:
        if item not in inventory["duplicates"]: actions.append({"decision":"keep","reason":"Unique application-owned source link; permissions remain native.",**item})
    return {"mode":"dry-run","ownership":"Only standard JSON files shipped by app qorg are classified.","database_writes":False,"user_customizations_preserved":True,"actions":actions,"delete_candidates":[]}

def effective_navigation(company=None,user=None,language=None,device_class=None):
    experience=get_effective_experience(company=company,user=user or frappe.session.user,language=language,device_class=device_class)
    modules=[]
    for row in experience.get("modules") or []:
        workspace=row.get("workspace")
        if workspace and frappe.db.exists("Workspace",workspace) and frappe.has_permission("Workspace","read",workspace): modules.append(row)
    return {"contract_version":"managed-navigation-v1","profile":experience.get("profile"),"modules":modules,"fallback":"Frappe Standard","customizations_preserved":True}

@frappe.whitelist()
def run(company=None,device_class=None):
    frappe.only_for("System Manager")
    return {"source_audit":audit_navigation_files(),"inventory":source_inventory(),"cleanup_plan":build_cleanup_plan(),"effective":effective_navigation(company=company,device_class=device_class)}
