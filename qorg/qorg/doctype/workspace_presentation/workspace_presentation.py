import json, re, frappe
from frappe import _
from frappe.model.document import Document
COLOR=re.compile(r'^#[0-9A-Fa-f]{6}$')
TYPE_MAP={'New Document':'DocType','Open List':'DocType','Open Report':'Report','Open Page':'Page','Open Workspace':'Workspace','Route':None}
class WorkspacePresentation(Document):
 def validate(self):
  self.metric_columns=max(1,min(int(self.metric_columns or 4),4))
  if len(self.actions or [])>3: frappe.throw(_("A workspace header can contain at most three actions."))
  if len(self.metrics or [])>4: frappe.throw(_("A workspace presentation can contain at most four metric cards."))
  for row in self.actions or []:
   expected=TYPE_MAP.get(row.action_type)
   row.reference_doctype=expected
   if row.action_type=='Route':
    if not row.route or not str(row.route).startswith('/'): frappe.throw(_("Route must start with / in action row {0}.").format(row.idx))
   elif not row.reference or not frappe.db.exists(expected,row.reference): frappe.throw(_("Invalid reference in action row {0}.").format(row.idx))
  for row in self.metrics or []:
   try: filters=json.loads(row.filters_json or '{}')
   except Exception: frappe.throw(_("Filters JSON must be valid JSON in metric row {0}.").format(row.idx))
   if not isinstance(filters,dict): frappe.throw(_("Filters JSON must be an object in metric row {0}.").format(row.idx))
   if row.color_source=='Custom':
    if not COLOR.match(row.primary_color or '') or not COLOR.match(row.secondary_color or ''): frappe.throw(_("Two valid custom colors are required in metric row {0}.").format(row.idx))
