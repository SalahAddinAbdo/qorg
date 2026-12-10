import json, frappe
OP_REV={'=':'Equals','!=':'Not Equals','>':'Greater Than','>=':'Greater Than or Equal','<':'Less Than','<=':'Less Than or Equal','like':'Contains','not like':'Not Contains','is':'Is Set'}
def migrate_workspace_presentations_v235():
 if not frappe.db.exists('DocType','Workspace Presentation'): return
 for name in frappe.get_all('Workspace Presentation',pluck='name'):
  doc=frappe.get_doc('Workspace Presentation',name);changed=False
  for row in doc.actions:
   old=row.get('reference')
   if row.action_type=='Route': row.action_type='Advanced Route'; changed=True
   if old and not (row.document_type or row.report or row.page or row.workspace or row.route):
    if row.action_type in ('New Document','Open List'): row.document_type=old
    elif row.action_type=='Open Report': row.report=old
    elif row.action_type=='Open Page': row.page=old
    elif row.action_type=='Open Workspace': row.workspace=old
    else: row.route=old
    changed=True
  for row in doc.metrics:
   if row.color_source in ('Auto by Position','Palette 1-2','Palette 3-4'):
    row.color_source='Theme Colors';changed=True
   if row.filters_json and row.filters_json!='{}' and not row.filter_1_field:
    try: filters=json.loads(row.filters_json)
    except Exception: filters={}
    for idx,(field,spec) in enumerate(list(filters.items())[:2],1):
     op,value=('=',spec)
     if isinstance(spec,list) and len(spec)>=2: op,value=spec[0],spec[1]
     row.set(f'filter_{idx}_field',field);row.set(f'filter_{idx}_operator',OP_REV.get(op,'Equals'));row.set(f'filter_{idx}_value',value);changed=True
  if changed: doc.save(ignore_permissions=True)
