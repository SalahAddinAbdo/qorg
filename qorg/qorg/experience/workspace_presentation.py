import json, re, frappe
from decimal import Decimal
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
    """Validate simple card filters before passing them to permission-scoped queries.

    The same returned dictionary must be used when opening the filtered list.
    """
    doctype = row.get('doctype_name')
    if not doctype or not frappe.db.exists('DocType', doctype):
        raise ValueError('Unknown metric DocType')
    meta = frappe.get_meta(doctype)
    fields = {field.fieldname for field in meta.fields} | {'name', 'owner', 'creation', 'modified', 'docstatus'}
    out = {}
    for n in (1, 2):
        field = row.get(f'filter_{n}_field')
        if not field:
            continue
        operator = row.get(f'filter_{n}_operator') or 'Equals'
        if field not in fields or field in out or operator not in OP:
            raise ValueError('Invalid or duplicate metric filter')
        value = row.get(f'filter_{n}_value')
        if operator in ('Is Set', 'Is Not Set'):
            value = 'set' if operator == 'Is Set' else 'not set'
        elif value is None or value == '':
            raise ValueError('Metric filter value is required')
        elif operator in ('Contains', 'Not Contains'):
            value = f'%{value}%'
        out[field] = [OP[operator], value]
    return out


def _metric_value(row, filters, log_title):
    """Return a count and explicit availability, never silently broaden filters."""
    doctype = row.get('doctype_name')
    try:
        calculation = row.get('direct_aggregate') or 'Count'
        if row.get('parenttype') != 'Experience Settings':
            calculation = 'Count'
        if calculation == 'Sum':
            field = row.get('direct_value_field')
            meta = frappe.get_meta(doctype)
            df = meta.get_field(field) if field else None
            if not df or df.fieldtype not in ('Int', 'Float', 'Currency', 'Percent'):
                raise ValueError('Sum requires an existing numeric field')
            result = frappe.get_list(doctype, filters=filters,
                fields=[{'SUM': field, 'as': 'value'}], limit_page_length=1)
            value = Decimal(str((result[0].get('value') if result else 0) or 0))
            if not value.is_finite():
                raise ValueError('Non-finite metric sum')
            return float(value), False
        if calculation != 'Count':
            raise ValueError('Unsupported direct calculation')
        result = frappe.get_list(doctype, filters=filters,
                                 fields=[{'COUNT': 'name', 'as': 'value'}], limit_page_length=1)
        return int((result[0].get('value') if result else 0) or 0), False
    except Exception:
        frappe.log_error(title=f'{log_title}: {doctype}', message=frappe.get_traceback())
        return 0, True

def _action(row):
 item=row.as_dict(); item['reference']=row.document_type or row.report or row.page or row.workspace or row.route
 return item
def _allowed(item):
    action = item.action_type
    if action in ('New Document', 'Open List'):
        target = item.document_type
        return bool(target and frappe.has_permission(target, 'create' if action == 'New Document' else 'read'))
    if action == 'Open Report':
        target = item.report
        if not target or not frappe.db.exists('Report', target): return False
        report = frappe.get_doc('Report', target)
        return bool(report.ref_doctype and frappe.has_permission(report.ref_doctype, 'read')
                    and frappe.has_permission('Report', 'read', doc=report))
    if action in ('Open Page', 'Open Workspace'):
        kind, target = ('Page', item.page) if action == 'Open Page' else ('Workspace', item.workspace)
        return bool(target and frappe.db.exists(kind, target) and frappe.has_permission(kind, 'read', doc=target))
    # Arbitrary advanced routes cannot be checked against a reliable target.
    return False

def build_metric_rows(rows, settings=None, limit=4, log_title="Metric card failed"):
 settings=settings or frappe.get_cached_doc('Design System Settings')
 light=[settings.get(f'desk_light_number_widget_{i}_bg') for i in range(1,5)]
 dark=[settings.get(f'desk_dark_number_widget_{i}_bg') for i in range(1,5)]
 metrics=[]
 for i,row in enumerate(r for r in rows if r.get('enabled')):
  doctype=row.get('doctype_name')
  if not doctype or not frappe.db.exists('DocType',doctype) or not frappe.has_permission(doctype,'read'):continue
  try:
   filters=_filters(row)
   if row.get('only_my_records'):
    if 'owner' in filters and filters['owner'] != ['=', frappe.session.user]:
     raise ValueError('Owner filter conflicts with only-my-records scope')
    filters['owner']=['=', frappe.session.user]
   item=row.as_dict();item['filters']=filters
   item['value'],item['unavailable']=_metric_value(row,filters,log_title)
  except (ValueError, TypeError, KeyError):
   item=row.as_dict();item['filters']={};item['value']=0;item['unavailable']=True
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
 if not frappe.has_permission('Workspace','read',doc=workspace):return None
 name=frappe.db.get_value('Workspace Presentation',{'workspace':workspace,'enabled':1},'name')
 if not name:return None
 doc=frappe.get_doc('Workspace Presentation',name);settings=frappe.get_cached_doc('Design System Settings')
 actions=[_action(r) for r in doc.actions if r.enabled and _allowed(r)][:3]; light=[settings.get(f'desk_light_number_widget_{i}_bg') for i in range(1,5)];dark=[settings.get(f'desk_dark_number_widget_{i}_bg') for i in range(1,5)];metrics=[]
 for i,row in enumerate(r for r in doc.metrics if r.enabled):
  if not frappe.has_permission(row.doctype_name,'read'):continue
  try:
   filters=_filters(row)
   if row.get('only_my_records'):
    if 'owner' in filters and filters['owner'] != ['=', frappe.session.user]:
     raise ValueError('Owner filter conflicts with only-my-records scope')
    filters['owner']=['=', frappe.session.user]
   item=row.as_dict();item['filters']=filters
   item['value'],item['unavailable']=_metric_value(row,filters,'Workspace metric failed')
  except (ValueError, TypeError, KeyError):
   item=row.as_dict();item['filters']={};item['value']=0;item['unavailable']=True
  source=row.color_source or 'Theme Colors'
  item['click_reference']=row.report or row.workspace or row.doctype_name
  item['custom_colors']=source=='Custom'
  item['light_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else [None,None]
  item['dark_colors']=[row.primary_color,row.secondary_color] if source=='Custom' else [None,None]
  metrics.append(item)
 return {'workspace':workspace,'title':doc.title or workspace,'subtitle':doc.subtitle,'icon':doc.icon,'header_style':doc.header_style,'metric_columns':doc.metric_columns,'primary_color':settings.primary_color if doc.use_theme_colors else doc.primary_color,'secondary_color':settings.secondary_color if doc.use_theme_colors else doc.secondary_color,'button_radius':settings.desk_button_radius,'button_height':settings.desk_button_height,'card_radius':settings.workspace_widget_radius if settings.workspace_widget_radius not in (None, "") else 10,'hover_lift':settings.workspace_widget_hover_lift if settings.workspace_widget_hover_lift not in (None, "") else 2,'actions':actions,'metrics':metrics[:4]}
