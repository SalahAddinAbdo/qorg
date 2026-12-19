"""Controlled My Work card retirement: no implicit migration or visual rewrite."""
import json
import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_opt_in_is_disabled_by_default():
    data=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    fields={f['fieldname']:f for f in data['fields']}
    assert fields['my_work_page_cards_managed']['fieldtype']=='Check'
    assert str(fields['my_work_page_cards_managed']['default'])=='0'
    assert data['field_order'].index('my_work_page_cards_managed') < data['field_order'].index('my_work_page_metrics')
    assert set(data['field_order'])==set(fields)

def test_server_rejects_incomplete_coverage_on_save():
    source=(ROOT/'doctype/experience_settings/experience_settings.py').read_text()
    ast.parse(source)
    assert "if cint(self.get('my_work_page_cards_managed')):" in source
    assert "if not audit['ready_for_native_card_retirement']:" in source
    assert 'frappe.throw(' in source

def test_server_does_not_claim_management_without_audit():
    source=(ROOT/'experience/page_presentation.py').read_text()
    ast.parse(source)
    assert "my_work_cards_managed = False" in source
    assert "audit['ready_for_native_card_retirement'] and resolved" in source
    assert "row.name in rendered_ids" in source
    assert "'my_work_cards_managed': my_work_cards_managed" in source

def test_client_hides_only_native_counters_under_gate():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert "response.my_work_cards_managed === true" in js
    assert "root.find('.mw-summary,.mw-more').prop('hidden', managed)" in js
    assert "root.find('.mw-responsibilities,.mw-attention').prop('hidden', managed)" not in js

def test_original_my_work_page_and_css_unchanged():
    import zipfile
    archive=Path('/mnt/data/qorg-main124.txt')
    if not archive.exists():return
    with zipfile.ZipFile(archive) as z:
        for path in ('qorg/qorg/page/my_work_center/my_work_center.js','qorg/public/css/my_work_center.css'):
            assert z.read('qorg-main/'+path)==(ROOT.parent.parent/path).read_bytes()
