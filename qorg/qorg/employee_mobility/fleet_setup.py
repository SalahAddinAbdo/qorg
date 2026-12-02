import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from qorg.qorg.employee_mobility.fleet_fields import FLEET_FIELDS

def provision():
 for doctype,fields in FLEET_FIELDS.items():
  for field in fields:
   name=f"{doctype}-{field['fieldname']}"
   if frappe.db.exists("Custom Field",name):
    row=frappe.db.get_value("Custom Field",name,["fieldtype","options","module","is_system_generated"],as_dict=True)
    if row.fieldtype!=field["fieldtype"] or (row.options or "")!=(field.get("options") or "") or row.module not in (None,"","QOrg") or not row.is_system_generated:
     frappe.throw(_("Conflicting fleet field {0}.").format(name))
 managed={dt:[dict(x,module="QOrg",is_system_generated=1) for x in fs] for dt,fs in FLEET_FIELDS.items()}
 create_custom_fields(managed,update=True);return {k:len(v) for k,v in managed.items()}
