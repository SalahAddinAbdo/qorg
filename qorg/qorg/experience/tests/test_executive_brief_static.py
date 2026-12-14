from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
def test_brief_contract_is_permission_filtered_and_explainable():
 s=(ROOT/'qorg/experience/executive_brief.py').read_text()
 assert 'frappe.get_list(' in s and 'frappe.get_all(' not in s
 assert 'frappe.has_permission(doctype, "read")' in s
 for key in ('definition','scope','as_of','comparison','trend','route'):
  assert f'"{key}"' in s
 assert 'fields=[{"COUNT": "name", "as": "value"}]' in s and 'limit_page_length=1' in s and 'limit_page_length=501' not in s
 assert '.save(' not in s and 'db.set_value' not in s
def test_page_is_native_neutral_and_mobile_accessible():
 page=json.loads((ROOT/'qorg/page/executive_brief/executive_brief.json').read_text())
 js=(ROOT/'qorg/page/executive_brief/executive_brief.js').read_text();css=(ROOT/'public/css/executive_brief.css').read_text();hooks=(ROOT/'hooks.py').read_text()
 assert page['title']=='Executive Brief' and page['module']=='QOrg'
 assert 'QOrg Executive' not in js and 'frappe.set_route(...item.route)' in js
 assert 'frappe.utils.escape_html' in js and 'Executive brief is unavailable' in js
 assert '/assets/qorg/css/executive_brief.css' in hooks
 assert 'min-block-size:var(--qorg-v2-touch-target,44px)' in css and '!important' not in css
def test_email_delivery_is_separated_from_on_demand_brief_and_scheduler_is_governed():
 s=(ROOT/'qorg/experience/executive_brief.py').read_text();h=(ROOT/'hooks.py').read_text();d=(ROOT/'qorg/experience/executive_brief_delivery.py').read_text()
 assert 'frappe.sendmail' not in s and 'enqueue' not in s
 assert 'executive_brief_delivery.run_due_schedules' in h
 assert 'user_context' in d and 'Executive Brief Delivery Log' in d
