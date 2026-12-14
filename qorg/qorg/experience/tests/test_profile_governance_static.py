from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
def test_presets_are_domain_aligned_and_do_not_change_permissions():
 s=(ROOT/'qorg/experience/presets.py').read_text()
 for name in ('Standard Organization','Projects and Grants','Operations and Assets','People and Workforce','Governance and Assurance','Commercial and Supply'):
  assert f'"{name}"' in s
 assert 'frappe.has_permission' not in s and 'frappe.get_roles' not in s and 'Role Permission' not in s
def test_preview_is_read_only_health_checked_and_safe_fallback():
 s=(ROOT/'qorg/experience/profile_governance.py').read_text()
 assert 'get_effective_experience' in s and 'build_profile_diagnostics' in s
 assert 'workspace_health' in s and 'provider_health' in s
 assert '"mode": "Frappe Standard"' in s
 assert 'use_cache=False' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s
def test_preview_page_is_native_neutral_and_non_mutating():
 page=json.loads((ROOT/'qorg/page/experience_preview/experience_preview.json').read_text())
 js=(ROOT/'qorg/page/experience_preview/experience_preview.js').read_text();css=(ROOT/'public/css/experience_preview.css').read_text();hooks=(ROOT/'hooks.py').read_text()
 assert page['title']=='Experience Preview' and page['module']=='QOrg'
 assert 'profile_governance.preview_effective_experience' in js
 assert all(token not in js for token in ('frm.set_value(', 'frappe.db.set_value(', 'frappe.client.save', 'frappe.client.insert'))
 assert 'frappe.utils.escape_html' in js
 assert '/assets/qorg/css/experience_preview.css' in hooks
 assert '@media(max-width:767px)' in css and '!important' not in css
