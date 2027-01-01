"""Optional permission-scoped catalog with narrowly targeted legacy repairs."""
from __future__ import annotations

# (key, title, DocType, kind, group, field, value source, value, audience)
CATALOG = (
 # Personal action queues; ordinary single-DocType cards remain in page settings.
 # Open ToDo is already covered by built-in my_work_assignments and registered todo provider.
 ('my_assigned_tasks','Tasks Assigned to Me','Task','List',None,'custom_user_id','Current User',None,'my-work-center'),
 ('my_owned_tasks','Tasks Created by Me','Task','List',None,'owner','Current User',None,'my-work-center'),
 ('my_overdue_assigned_tasks','My Overdue Assigned Tasks','Task','List',None,'custom_user_id','Current User',None,'my-work-center'),
 ('overdue_tasks','Overdue Tasks','Task','List',None,'status','Fixed Value','Overdue','executive-brief'),
 ('overdue_project_deliverables','Overdue Project Deliverables','Project Compliance Deliverable','List',None,'monitoring_status','Fixed Value','Overdue','executive-brief'),
 ('critical_project_deliverables','Critical Project Deliverables','Project Compliance Deliverable','List',None,'monitoring_status','Fixed Value','Critical','executive-brief'),
 # Domain-specific exceptions with actionable source records; no global counts
 # or guessed workflow state names.
 ('training_followups_overdue','Overdue Training Follow-ups','Training Follow-up','List',None,'status','Fixed Value','Overdue','executive-brief'),
 ('vehicle_request_conflicts','Vehicle Request Conflicts','Vehicle Request','List',None,'conflict_status','Fixed Value','Conflict','executive-brief'),
 ('travel_reports_pending_settlement','Travel Reports Pending Settlement','Travel Report','List',None,'settlement_status','Fixed Value','Pending','executive-brief'),
 ('travel_reports_recoverable','Travel Reports with Recoverable Balances','Travel Report','List',None,'settlement_status','Fixed Value','Recoverable','executive-brief'),
 ('asset_incidents_pending_decision','Asset Incidents Pending Decision','Asset Incident','List',None,'incident_status','Fixed Value','Decision Pending','executive-brief'),
 ('shared_cost_allocation_failures','Failed Shared Cost Allocations','Shared Cost Allocation Run','List',None,'run_status','Fixed Value','Failed','executive-brief'),
 ('physical_verifications_pending_approval','Physical Verifications Pending Approval','Physical Verification','List',None,'approval_status','Fixed Value','Pending Approval','executive-brief'),
 ('stock_handovers_discrepancy_review','Stock Handovers Requiring Review','Stock Handover','List',None,'handover_status','Fixed Value','Discrepancy Review','executive-brief'),
 ('my_draft_material_requests','My Draft Material Requests','Material Request','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_purchase_invoices','My Draft Purchase Invoices','Purchase Invoice','List',None,'owner','Current User',None,'my-work-center'),
 # Executive category distributions and actionable record feeds.
 ('tasks_by_status','Task Status Distribution','Task','Chart','status',None,None,None,'executive-brief'),
 ('tasks_status_table','Task Status Summary','Task','Table','status',None,None,None,'executive-brief'),
 ('purchase_orders_by_status','Purchase Order Status','Purchase Order','Chart','status',None,None,None,'executive-brief'),
 ('material_requests_by_status','Material Request Status','Material Request','Chart','status',None,None,None,'executive-brief'),
 ('sales_orders_by_status','Sales Order Status','Sales Order','Chart','status',None,None,None,'executive-brief'),
 ('sales_invoices_by_status','Sales Invoice Status','Sales Invoice','Chart','status',None,None,None,'executive-brief'),
 ('project_status_table','Project Status Summary','Project','Table','status',None,None,None,'executive-brief'),
 ('recent_purchase_orders','Recent Purchase Orders','Purchase Order','List',None,None,None,None,'executive-brief'),
 ('recent_sales_orders','Recent Sales Orders','Sales Order','List',None,None,None,None,'executive-brief'),

 # Finance, inventory, HR, service and risk: include only when actual metadata supports the grouping.
 ('purchase_invoices_by_status','Purchase Invoice Status','Purchase Invoice','Chart','status',None,None,None,'executive-brief'),
 ('payment_entries_by_type','Payment Entry Types','Payment Entry','Chart','payment_type',None,None,None,'executive-brief'),
 ('expense_claims_by_status','Expense Claim Status','Expense Claim','Chart','status',None,None,None,'executive-brief'),
 ('stock_entries_by_purpose','Stock Movement Purposes','Stock Entry','Chart','purpose',None,None,None,'executive-brief'),
 ('stock_reconciliations_by_status','Stock Reconciliation Status','Stock Reconciliation','Table','docstatus',None,None,None,'executive-brief'),
 ('assets_by_status','Asset Status Distribution','Asset','Chart','status',None,None,None,'executive-brief'),
 ('employees_by_status','Employee Status Distribution','Employee','Chart','status',None,None,None,'executive-brief'),
 ('leave_requests_by_status','Leave Application Status','Leave Application','Chart','status',None,None,None,'executive-brief'),
 ('job_applicants_by_status','Recruitment Pipeline Status','Job Applicant','Chart','status',None,None,None,'executive-brief'),
 ('issues_by_status','Service Issues Status','Issue','Chart','status',None,None,None,'executive-brief'),
 ('opportunities_by_status','Sales Opportunity Status','Opportunity','Chart','status',None,None,None,'executive-brief'),
 ('quality_inspections_by_status','Quality Inspection Status','Quality Inspection','Chart','status',None,None,None,'executive-brief'),
 ('recent_payment_entries','Recent Payment Entries','Payment Entry','List',None,None,None,None,'executive-brief'),
 ('recent_stock_entries','Recent Stock Movements','Stock Entry','List',None,None,None,None,'executive-brief'),
 ('draft_expense_claims','Draft Expense Claims','Expense Claim','List',None,None,None,None,'executive-brief'),
 ('recent_expense_claims','Recent Expense Claims','Expense Claim','List',None,None,None,None,'executive-brief'),
 ('recent_issues','Recent Service Issues','Issue','List',None,None,None,None,'executive-brief'),
 ('my_draft_journal_entries','My Draft Journal Entries','Journal Entry','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_payment_entries','My Draft Payment Entries','Payment Entry','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_expense_claims','My Draft Expense Claims','Expense Claim','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_sales_orders','My Draft Sales Orders','Sales Order','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_purchase_orders','My Draft Purchase Orders','Purchase Order','List',None,'owner','Current User',None,'my-work-center'),
 ('my_draft_leave_requests','My Draft Leave Requests','Leave Application','List',None,'owner','Current User',None,'my-work-center'),

)


# These keys are registered by attention_providers.py and are consumed by
# the configurable work-content table, not by generic DocType aggregation.
WORK_PROVIDER_CATALOG = (
    ('todo', 'Assigned Work', 'My Responsibilities'),
    ('shared_review', 'Shared With Me', 'More Work Categories'),
    ('mentioned_review', 'Mentions Awaiting My Response', 'More Work Categories'),
    ('workflow', 'Workflow Approvals', 'Needs Attention'),
    ('current_responsibility', 'Documents Under My Responsibility', 'My Responsibilities'),
    ('workflow_current_user', 'Workflow Documents Awaiting Me', 'My Responsibilities'),
    ('owned_workflow_drafts', 'My Draft Documents', 'My Responsibilities'),
    ('evaluation_assignments', 'Evaluation Assignments', 'My Responsibilities'),
    ('budget_alerts', 'Budget Alerts', 'Needs Attention'),
    ('project_activities', 'Project Activities', 'My Responsibilities'),
    ('project_deliverables', 'Project Deliverables', 'My Responsibilities'),
)


def work_provider_records():
    """Create editable references to existing registered providers only."""
    records=[]
    for key,label,section in WORK_PROVIDER_CATALOG:
        records.append({
            'doctype':'Widget Definition', 'widget_key':'work_'+key,
            'label':label, 'widget_type':'Attention' if section=='Needs Attention' else 'List',
            'data_source_type':'Registered Provider', 'work_provider_key':key,
            'provider_method':'qorg.qorg.experience.attention.collect_attention',
            'enabled':1, 'permission_mode':'Current User',
            'placement':'My Work Center', 'interaction':'Route',
            'refresh_policy':'Every 5 Minutes', 'stale_after_seconds':300,
            'item_limit':8, 'surfaces':'my-work-center',
            'device_classes':'Desktop,Tablet,Mobile',
            'definition':'Existing permission-aware provider '+key+'; suggested section: '+section,
        })
    return records



def catalog_records():
    """Pure definitions; runtime metadata determines which are installable."""
    from qorg.qorg.experience.widget_source_contract import approved_provider
    records=[]
    for key,label,doctype,kind,group,field,source,value,audience in CATALOG:
        record={'doctype':'Widget Definition','widget_key':'catalog_'+key,'label':label,
                'widget_type':kind,'data_source_type':'DocType',
                'provider_method':approved_provider('DocType',kind),'metric_source_doctype':doctype,
                'data_aggregate':'Count','enabled':1,'permission_mode':'Current User',
                'placement':'My Work Center' if audience=='my-work-center' else 'Executive Brief',
                'interaction':'Route','refresh_policy':'On Load','stale_after_seconds':900,
                'item_limit':8,'definition':'Optional permission-filtered '+audience+' source; add to page settings when needed.',
                'surfaces':audience,'device_classes':'Desktop,Tablet,Mobile'}
        if group:record['data_group_field']=group
        if kind=='Chart':record.update(chart_type='Bar',chart_palette='Theme')
        filters=[]
        if field:filters.append({'fieldname':field,'operator':'=','value_source':source,'value':value or ''})
        if source=='Current User' and doctype=='ToDo':
            filters.append({'fieldname':'status','operator':'=','value_source':'Fixed Value','value':'Open'})
        if key == 'my_overdue_assigned_tasks':
            filters.append({'fieldname':'status','operator':'=','value_source':'Fixed Value','value':'Overdue'})
        if key in {'training_followups_overdue', 'vehicle_request_conflicts',
                   'travel_reports_pending_settlement', 'travel_reports_recoverable',
                   'asset_incidents_pending_decision', 'shared_cost_allocation_failures',
                   'physical_verifications_pending_approval', 'stock_handovers_discrepancy_review'}:
            filters.append({'fieldname':'docstatus','operator':'!=','value_source':'Fixed Value','value':'2'})
        if key.startswith('my_draft_') or key == 'draft_expense_claims':
            filters.append({'fieldname':'docstatus','operator':'=','value_source':'Fixed Value','value':'0'})
        if filters:record['source_filters']=filters
        records.append(record)
    return records


def _align_personal_draft_source(frappe, record, existing=None):
    """Only migrate the exact shipped catalog predicate; leave customer edits intact."""
    if not record["widget_key"].startswith("catalog_my_draft_"):
        return
    source = record["metric_source_doctype"]
    if not frappe.db.exists("DocType", source) or not frappe.get_meta(source).has_field("custom_current_responsible_user"):
        return
    old = record.get("source_filters") or []
    if existing:
        widget = frappe.get_doc("Widget Definition", existing)
        if (widget.get("label") != record["label"] or widget.get("definition") != record["definition"]
                or widget.get("metric_source_doctype") != source or widget.get("surfaces") != "my-work-center"):
            return
        rows = widget.get("source_filters") or []
        fields = ("fieldname", "operator", "value_source", "value")
        if [{key: row.get(key) or "" for key in fields} for row in rows] != old:
            return
        rows[0].fieldname = "custom_current_responsible_user"
        widget.save(ignore_permissions=True)
    else:
        old[0]["fieldname"] = "custom_current_responsible_user"


def _repair_executive_expense_selection(frappe):
    """Replace only the shipped, mismatched personal expense list on Executive Brief."""
    if not frappe.db.exists("DocType", "Experience Settings"):
        return
    personal = frappe.db.exists("Widget Definition", {"widget_key": "catalog_my_draft_expense_claims"})
    target = frappe.db.exists("Widget Definition", {"widget_key": "catalog_draft_expense_claims", "enabled": 1})
    if not personal or not target:
        return
    destination = frappe.get_doc("Widget Definition", target)
    if (destination.get("metric_source_doctype") != "Expense Claim"
            or destination.get("widget_type") != "List" or destination.get("surfaces") != "executive-brief"):
        return
    source = frappe.get_doc("Widget Definition", personal)
    # Never replace customized definitions or widen their specially configured access.
    if (source.get("label") != "My Draft Expense Claims" or source.get("surfaces") != "my-work-center"
            or source.get("metric_source_doctype") != "Expense Claim"
            or source.get("allowed_roles") or source.get("required_feature")):
        return
    filters = [{key: row.get(key) or "" for key in ("fieldname", "operator", "value_source", "value")}
               for row in source.get("source_filters") or []]
    if len(filters) != 2 or filters[0] not in [
        {"fieldname": field, "operator": "=", "value_source": "Current User", "value": ""}
        for field in ("owner", "custom_current_responsible_user")
    ] or filters[1] != {"fieldname": "docstatus", "operator": "=", "value_source": "Fixed Value", "value": "0"}:
        return
    settings = frappe.get_single("Experience Settings")
    changed = False
    for row in settings.get("executive_page_metrics") or []:
        if (row.get("enabled") and row.get("widget_definition") == personal
                and row.get("doctype_name") == "Expense Claim" and row.get("label") == "My Draft Expense Claims"
                and not row.get("only_my_records")):
            frappe.db.set_value(row.doctype, row.name,
                {"widget_definition": target, "label": "Draft Expense Claims"}, update_modified=False)
            changed = True
    if changed:
        frappe.clear_document_cache("Experience Settings", settings.name)


def provision_catalog():
    import frappe
    if not frappe.db.exists('DocType','Widget Definition'):return {'created':0,'skipped':0}
    created=skipped=0
    from qorg.qorg.experience import attention_providers  # registers existing sources
    from qorg.qorg.experience.attention import get_provider_registry
    available = get_provider_registry()
    for record in catalog_records() + [row for row in work_provider_records()
                                       if row['work_provider_key'] in available]:
        key=record['widget_key']
        existing = frappe.db.exists('Widget Definition',key) or frappe.db.exists('Widget Definition',{'widget_key':key})
        if existing:
            try:
                _align_personal_draft_source(frappe, record, existing)
            except (frappe.ValidationError, frappe.LinkValidationError, frappe.MandatoryError) as exc:
                frappe.log_error(title='Optional personal draft widget reconciliation skipped', message=f'{key}: {exc}')
            skipped+=1;continue
        _align_personal_draft_source(frappe, record)
        if record.get('work_provider_key'):
            try:
                widget = frappe.get_doc(record).insert(ignore_permissions=True)
                created+=1
                if record['work_provider_key'] in ('shared_review', 'mentioned_review') and frappe.db.exists('DocType', 'Work Content'):
                    settings = frappe.get_single('Experience Settings')
                    rows = settings.get('my_work_content') or []
                    changed = False
                    if rows and not any(row.get('widget_definition') == widget.name for row in rows):
                        settings.append('my_work_content', {'widget_definition': widget.name, 'section': 'More Work Categories', 'enabled': 1})
                        changed = True
                    metrics = settings.get('my_work_page_metrics') or []
                    if metrics and not any(row.get('registered_indicator') == record['label'] for row in metrics):
                        settings.append('my_work_page_metrics', {'label': record['label'], 'registered_indicator': record['label'],
                            'enabled': 1, 'click_action': 'Open Filtered List', 'color_source': 'Theme Colors'})
                        changed = True
                    if changed:
                        settings.save(ignore_permissions=True)
            except (frappe.ValidationError, frappe.LinkValidationError, frappe.MandatoryError) as exc:
                frappe.log_error(title='Optional work provider widget skipped', message=f'{key}: {exc}')
                skipped+=1
            continue
        source=record['metric_source_doctype']
        if not frappe.db.exists('DocType',source):skipped+=1;continue
        meta=frappe.get_meta(source)
        if meta.istable or meta.issingle:skipped+=1;continue
        group=record.get('data_group_field')
        if group and group != 'docstatus' and (not meta.get_field(group) or meta.get_field(group).fieldtype not in ('Select','Link','Data','Check')):
            skipped+=1;continue
        if any(not meta.get_field(f['fieldname']) and f['fieldname'] not in ('owner','name','docstatus') for f in record.get('source_filters',[])):
            skipped+=1;continue
        if any((df := meta.get_field(f['fieldname'])) and df.fieldtype == 'Select'
               and f.get('value_source') == 'Fixed Value' and f.get('operator') in ('=', '!=')
               and str(f.get('value') or '') not in (df.options or '').splitlines()
               for f in record.get('source_filters', [])):
            skipped+=1;continue
        # Do not replace manually created or disabled widgets. All inserts pass
        # the existing Widget Definition server controller validation.
        try:
            frappe.get_doc(record).insert(ignore_permissions=True)
            created+=1
        except (frappe.ValidationError, frappe.LinkValidationError, frappe.MandatoryError) as exc:
            # Optional catalog entries must never block migrate on an app/site
            # with different installed modules or incompatible custom metadata.
            frappe.log_error(title='Optional widget catalog entry skipped',
                             message=f'{key}: {exc}')
            skipped+=1
    _repair_executive_expense_selection(frappe)
    return {'created':created,'skipped':skipped}
