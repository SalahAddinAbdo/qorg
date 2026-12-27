import json, re, frappe
from frappe import _
from frappe.model.document import Document
COLOR=re.compile(r'^#[0-9A-Fa-f]{6}$')
OP={'Equals':'=','Not Equals':'!=','Greater Than':'>','Greater Than or Equal':'>=','Less Than':'<','Less Than or Equal':'<=','Contains':'like','Not Contains':'not like','Is Set':'is','Is Not Set':'is'}
class WorkspacePresentation(Document):
 def validate(self):
  self.metric_columns=max(1,min(int(self.metric_columns or 4),4))
  if len(self.actions or [])>3: frappe.throw(_("A workspace header can contain at most three actions."))
  if len(self.metrics or [])>4: frappe.throw(_("A workspace presentation can contain at most four metric cards."))
  for row in self.actions or []:
   if row.action_type in ('New Document','Open List') and not row.document_type: frappe.throw(_("Document Type is required in action row {0}.").format(row.idx))
   if row.action_type=='Advanced Route' and (not row.route or not row.route.startswith('/desk/')): frappe.throw(_("Advanced Route must start with /desk/ in action row {0}.").format(row.idx))
  for row in self.metrics or []:
   meta=frappe.get_meta(row.doctype_name); valid={f.fieldname for f in meta.fields}|{'name','owner','creation','modified','docstatus'}
   for n in (1,2):
    field=row.get(f'filter_{n}_field');value=row.get(f'filter_{n}_value');operator=row.get(f'filter_{n}_operator')
    if field and field not in valid: frappe.throw(_("Invalid filter field {0} in metric row {1}.").format(field,row.idx))
    if field and operator not in OP: frappe.throw(_("Invalid filter operator in metric row {0}.").format(row.idx))
    if field and operator not in ('Is Set','Is Not Set') and value in (None,''): frappe.throw(_("A filter value is required in metric row {0}.").format(row.idx))
   if row.color_source=='Custom' and (not COLOR.match(row.primary_color or '') or not COLOR.match(row.secondary_color or '')): frappe.throw(_("Two valid custom colors are required in metric row {0}.").format(row.idx))
