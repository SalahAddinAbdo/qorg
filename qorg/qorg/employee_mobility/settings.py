from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import cint
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting

def _single(doctype):
    return frappe.get_cached_doc(doctype)

def travel_settings(company):
    return {"enabled": bool(cint(get_company_effective_setting("enable_travel_management", company, default=0))), "global": _single("Travel Settings")}

def fleet_settings(company):
    return {"enabled": bool(cint(get_company_effective_setting("enable_fleet_management", company, default=0))), "global": _single("Fleet Settings")}

def require_travel_enabled(company):
    settings=travel_settings(company)
    if not settings["enabled"]: frappe.throw(_("Travel management is disabled for Company {0}.").format(company), frappe.PermissionError)
    return settings["global"]

def require_fleet_enabled(company):
    settings=fleet_settings(company)
    if not settings["enabled"]: frappe.throw(_("Fleet management is disabled for Company {0}.").format(company), frappe.PermissionError)
    return settings["global"]
