import json, re, frappe
OP={'Equals':'=','Not Equals':'!=','Greater Than':'>','Greater Than or Equal':'>=','Less Than':'<','Less Than or Equal':'<=','Contains':'like','Not Contains':'not like','Is Set':'is','Is Not Set':'is'}
def _slug(value): return re.sub(r'[^a-z0-9]+','_',str(value or '').lower()).strip('_')
def _resolve_workspace(route_key):
 route_key=str(route_key or '').strip().strip('/')
 if not route_key:return None
 route_key=route_key.split('/')[-1]
 rows=frappe.get_all('Workspace',fields=['name','label'],limit_page_length=0)
 normalized=_slug(route_key)
 for row in rows:
  if route_key in (row.name,row.label) or normalized in (_slug(row.name),_slug(row.label)):
   return row.name
 return None
def _filters(row):
 out={}
 for n in (1,2):
  field=row.get(f'filter_{n}_field');op=row.get(f'filter_{n}_operator') or 'Equals';value=row.get(f'filter_{n}_value')
  if not field: continue
  if op=='Contains': value=f'%{value}%'
  elif op=='Not Contains': value=f'%{value}%'
  elif op=='Is Set': value='set'
  elif op=='Is Not Set': value='not set'
  out[field]=[OP[op],value]
 return out
def _action(row):
 item=row.as_dict(); item['reference']=row.document_type or row.report or row.page or row.workspace or row.route
 return item
def _allowed(item):
 if item.action_type=='Advanced Route': return True
 if item.action_type in ('New Document','Open List'): return frappe.has_permission(item.document_type,'create' if item.action_type=='New Document' else 'read')
 return True

def build_metric_rows(rows, settings=None, limit=4, log_title="Metric card failed"):
 settings=settings or frappe.get_cached_doc('Q Org Design System Settings')
 light=[settings.get(f'desk_light_number_widget_{i}_bg') for i in range(1,5)]
 dark=[settings.get(f'desk_dark_number_widget_{i}_bg') for i in range(1,5)]
 metrics=[]
 for i,row in enumerate(r for r in rows if r.get('enabled')):
  doctype=row.get('doctype_name')
  if not doctype or not frappe.db.exists('DocType',doctype) or not frappe.has_permission(doctype,'read'):continue
  filters=_filters(row)
  if row.get('only_my_records'): filters['owner']=frappe.session.user
  item=row.as_dict();item['filters']=filters
  try:
   result=frappe.get_list(doctype,filters=filters,fields=[{'COUNT':'name','as':'value'}],limit_page_length=1)
   item['value']=int((result[0].get('value') if result else 0) or 0)
  except Exception:
   frappe.log_error(title=f'{log_title}: {doctype}',message=frappe.get_traceback())
   item['value']=0;item['unavailable']=1
  source=row.get('color_source') or 'Theme Colors'
  item['click_reference']=row.get('report') or row.get('workspace') or doctype
  item['custom_colors']=source=='Custom'
  item['light_colors']=[row.get('primary_color'),row.get('secondary_color')] if source=='Custom' else [light[i%4],light[(i+1)%4]]
  item['dark_colors']=[row.get('primary_color'),row.get('secondary_color')] if source=='Custom' else [dark[i%4],dark[(i+1)%4]]
  metrics.append(item)
 return metrics[:max(1,min(int(limit or 4),12))]

@frappe.whitelist()
def get_workspace_presentation(route_key=None,workspace=None):
 workspace=workspace or _resolve_workspace(route_key)
 if not workspace:return None
 name=frappe.db.get_value('Workspace Presentation',{'workspace':workspace,'enabled':1},'name')
 if not name:return None
 doc=frappe.get_doc('Workspace Presentation',name);settings=frappe.get_cached_doc('Q Org Design System Settings')
 actions=[_action(r) for r in doc.actions if r.enabled and _allowed(r)][:3]; light=[settings.get(f'desk_light_number_widget_{i}_bg') for i in range(1,5)];dark=[settings.get(f'desk_dark_number_widget_{i}_bg') for i in range(1,5)];metrics=[]
 for i,row in enumerate(r for r in doc.metrics if r.enabled):
  if not frappe.has_permission(row.doctype_name,'read'):continue
  filters=_filters(row)
  if row.get('only_my_records'): filters['owner']=frappe.session.user
  item=row.as_dict();item['filters']=filters
  try:
   result=frappe.get_list(row.doctype_name,filters=filters,fields=[{'COUNT':'name','as':'value'}],limit_page_length=1)
   item['value']=int((result[0].get('value') if result else 0) or 0)
  except Exception:
   frappe.log_error(title=f'Workspace metric failed: {row.doctype_name}',message=frappe.get_traceback())
   item['value']=0
   item['unavailable']=1
  source=row.color_source or 'Theme Colors'
  item['click_reference']=row.report or row.workspace or row.doctype_name
  item['custom_colors']=source=='Custom'
  item['light_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else [None,None]
  item['dark_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else [None,None]
  metrics.append(item)
 return {'workspace':workspace,'title':doc.title or workspace,'subtitle':doc.subtitle,'icon':doc.icon,'header_style':doc.header_style,'metric_columns':doc.metric_columns,'primary_color':settings.primary_color if doc.use_theme_colors else doc.primary_color,'secondary_color':settings.secondary_color if doc.use_theme_colors else doc.secondary_color,'button_radius':settings.desk_button_radius,'button_height':settings.desk_button_height,'card_radius':settings.workspace_widget_radius or 10,'hover_lift':settings.workspace_widget_hover_lift or 2,'actions':actions,'metrics':metrics[:4]}
