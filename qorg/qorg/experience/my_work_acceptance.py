"""Read-only staging acceptance for native vs configured My Work sources."""
from __future__ import annotations

from qorg.qorg.experience.page_content_reconciliation import WORK_INDICATORS, reconcile_my_work
from qorg.qorg.experience.widget_catalog import WORK_PROVIDER_CATALOG


def coverage(rows, switches=None):
    """Pure coverage check. Disabled rows are never auto-restored."""
    audit = reconcile_my_work(rows, switches or {})
    native = {label: key for label, key, _ in WORK_INDICATORS}
    work = {key: section for key, _, section in WORK_PROVIDER_CATALOG}
    return {'native_indicators': native, 'registered_work_providers': work,
            'reconciliation': audit, 'missing_provider_keys': sorted(set((
                'todo','workflow','current_responsibility','workflow_current_user',
                'owned_workflow_drafts','evaluation_assignments','budget_alerts',
                'project_activities','project_deliverables')) - set(work))}


def audit_staging(company=None):
    """Execute as the current System Manager user, without writes or impersonation."""
    import frappe
    from qorg.qorg.experience.page_access import validate_company
    from qorg.qorg.experience.my_work import build_my_work
    from qorg.qorg.experience.page_presentation import build_page_presentation
    if 'System Manager' not in frappe.get_roles(frappe.session.user):
        frappe.throw('System Manager role required', frappe.PermissionError)
    company = validate_company(company, frappe.session.user)
    settings = frappe.get_single('Experience Settings')
    rows = [r.as_dict() for r in settings.get('my_work_page_metrics') or []]
    result = coverage(rows, {key: settings.get(key) for key in (
        'my_work_show_workflow','my_work_show_tasks','my_work_show_overdue',
        'my_work_show_alerts','my_work_show_current_user_documents',
        'my_work_show_owned_drafts')})
    native = build_my_work(company=company, user=frappe.session.user)
    page = build_page_presentation('my-work-center', company=company)
    available = {w.widget_key for w in frappe.get_all('Widget Definition',
        filters={'enabled':1}, fields=['widget_key'])}
    result.update({
        'company':company, 'user':frappe.session.user,
        'work_provider_definitions_missing':sorted('work_'+k for k in result['registered_work_providers']
                                                   if 'work_'+k not in available),
        'native_total':native.get('total'),
        'native_counts':native.get('counts') or {},
        'native_provider_counts':native.get('provider_counts') or {},
        'native_diagnostics':native.get('diagnostics') or [],
        'configured_metric_values':[
            {'row_id':x.get('row_id'),'label':x.get('label'),'value':x.get('value'),
             'unavailable':x.get('unavailable',False)}
            for x in page.get('page_items') or [] if x.get('content_type')=='Metric'],
        # Runtime source totals and browser routes must be compared before
        # retirement; configuration coverage alone cannot prove equivalence.
        'native_cards_retirement_allowed':False,
        'managed_cards_currently_enabled':bool(page.get('my_work_cards_managed')),
        'parity_status':'pending_runtime_and_browser_acceptance',
        'writes_performed':False,
        'browser_parity_verified':False,
    })
    return result
