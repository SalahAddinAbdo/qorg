import json, frappe

def _count(doctype, filters):
 rows=frappe.get_list(doctype,filters=filters,fields=['count(name) as value'],limit_page_length=1)
 return int((rows[0].get('value') if rows else 0) or 0)

def _allowed_action(row):
 perm='create' if row.action_type=='New Document' else 'read'
 return True if row.action_type=='Route' else frappe.has_permission(row.reference,perm)

@frappe.whitelist()
def get_workspace_presentation(workspace):
 if not frappe.db.exists('Workspace',workspace): return None
 name=frappe.db.get_value('Workspace Presentation',{'workspace':workspace,'enabled':1},'name')
 if not name:return None
 doc=frappe.get_doc('Workspace Presentation',name);settings=frappe.get_cached_doc('Q Org Design System Settings')
 actions=[r.as_dict() for r in doc.actions if r.enabled and _allowed_action(r)][:3]
 light=[settings.get(f'desk_light_number_widget_{i}_bg') for i in range(1,5)]
 dark=[settings.get(f'desk_dark_number_widget_{i}_bg') for i in range(1,5)]
 metrics=[]
 for i,row in enumerate(r for r in doc.metrics if r.enabled):
  if not frappe.has_permission(row.doctype_name,'read'):continue
  filters=json.loads(row.filters_json or '{}');item=row.as_dict();item['value']=_count(row.doctype_name,filters)
  source=row.color_source or 'Auto by Position';pair=0 if source=='Palette 1-2' or (source=='Auto by Position' and i%2==0) else 2
  item['light_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else light[pair:pair+2]
  item['dark_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else dark[pair:pair+2]
  metrics.append(item)
 return {'workspace':workspace,'title':doc.title or workspace,'subtitle':doc.subtitle,'icon':doc.icon,'header_style':doc.header_style,'metric_columns':doc.metric_columns,'primary_color':settings.primary_color if doc.use_theme_colors else doc.primary_color,'secondary_color':settings.secondary_color if doc.use_theme_colors else doc.secondary_color,'button_radius':settings.desk_button_radius,'button_height':settings.desk_button_height,'card_radius':settings.workspace_widget_radius or 10,'hover_lift':settings.workspace_widget_hover_lift or 2,'actions':actions,'metrics':metrics[:4]}
