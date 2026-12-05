from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import getdate, today

def resolve_signature_configuration(document_type, company=None, print_format=None, on_date=None):
    day=getdate(on_date or today())
    rows=frappe.get_all("Employee Signature Configuration",filters={"enabled":1,"document_type":document_type},fields=["name","company","print_format","priority","effective_from","effective_to"],limit_page_length=0)
    ranked=[]
    for row in rows:
        if row.company and row.company != company: continue
        if row.print_format and row.print_format != print_format: continue
        if row.effective_from and getdate(row.effective_from)>day: continue
        if row.effective_to and getdate(row.effective_to)<day: continue
        ranked.append(((1 if row.company else 0),(1 if row.print_format else 0),int(row.priority or 0),row.name))
    if not ranked:return None
    ranked.sort(reverse=True);best=ranked[0][:3];ties=sorted(x[3] for x in ranked if x[:3]==best)
    if len(ties)>1:frappe.throw(_("Conflicting signature configurations have equal effective precedence: {0}").format(", ".join(ties)))
    return frappe.get_doc("Employee Signature Configuration",ties[0])
