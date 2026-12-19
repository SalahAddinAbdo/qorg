"""Phase 8: pure integration audit and guarded runtime entry point."""
import importlib.util
import sys
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'page_content_integrity.py'
spec=importlib.util.spec_from_file_location('page_content_integrity_phase8',PATH)
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)

def metric(**kw):
    d={'row_id':'r1','label':'Open Task','order':1,'content_type':'Metric',
       'card_design':'Standard Card','value':5,'click_action':'Open Filtered List',
       'doctype':'Task','filters':{'status':'Open'}}
    d.update(kw)
    return d

def test_direct_card_navigation_count_contract():
    assert module.audit_payload([metric()]) == []
    assert module.audit_payload([metric(card_design='Summary Card')]) == []

def test_missing_filters_and_destination_fail_audit():
    issues=module.audit_payload([metric(filters=None)])
    assert issues[0]['code']=='list_navigation_missing_effective_filters'
    issues=module.audit_payload([metric(click_action='Open Report',click_reference=None)])
    assert issues[0]['code']=='report_navigation_missing_reference'

def test_chart_and_table_allowed_in_same_ordered_page():
    items=[metric(), {'row_id':'r2','label':'Chart','order':2,'content_type':'Chart',
                       'card_design':None,'rows':[{'label':'Open','value':3}]}]
    assert module.audit_payload(items)==[]

def test_duplicate_identity_and_out_of_order_detected():
    issues=module.audit_payload([metric(order=2),metric(order=1)])
    codes={x['code'] for x in issues}
    assert 'duplicate_row_identity' in codes and 'out_of_order' in codes

def test_unresolved_multisource_action_requires_breakdown():
    issues=module.audit_payload([metric(click_action='Open Breakdown',doctype=None,filters=None)])
    assert issues[0]['code']=='unsupported_metric_action'

def test_runtime_entry_point_is_read_only_and_permission_gated():
    text=PATH.read_text()
    assert "'System Manager' not in frappe.get_roles" in text
    assert "fields=[{'COUNT': 'name', 'as': 'value'}]" in text
    assert 'frappe.db.set_value(' not in text
    assert 'frappe.db.sql(' not in text
