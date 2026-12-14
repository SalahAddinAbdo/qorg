from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]

def test_all_page_tables_full_width_and_valid_metadata():
    d=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    order=d['field_order']; fields={x['fieldname']:x for x in d['fields']}
    assert set(order)==set(fields) and len(order)==len(set(order))
    for prefix in ('executive','my_work','preview'):
        for kind in ('actions','metrics','sections'):
            name=f'{prefix}_page_{kind}'
            assert fields[order[order.index(name)-1]]['fieldtype'] in ('Section Break','Select')
            if fields[order[order.index(name)-1]]['fieldtype']=='Select':
                assert fields[order[order.index(name)-2]]['fieldtype']=='Section Break'
            assert fields[name]['fieldtype']=='Table'

def test_workflow_document_scoping_and_status():
    text=(ROOT/'experience/attention_providers.py').read_text()
    assert 'meta.is_submittable' in text
    assert 'filters["docstatus"] = 0' in text
    assert 'filters = {"owner": user} if owned else {user_field: user}' in text
    assert 'frappe.get_list(doctype, filters=filters' in text
    assert 'if not meta.has_field("company"):' in text
    assert '"custom_current_responsible_user"' in text

def test_widget_auto_fill_and_safe_advanced():
    script=(ROOT/'doctype/widget_definition/widget_definition.js').read_text()
    assert "!frm.doc.label" in script
    assert "frm.set_value('label', suggested)" in script
    assert 'configure_advanced_fields' in script
    assert 'load_metric_fields' in script
