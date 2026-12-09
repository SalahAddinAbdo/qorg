import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HOOKS=(ROOT/'hooks.py').read_text()
CSS=(ROOT/'public/css/qorg_native_workspace_experience.css').read_text()
SMART=(ROOT/'public/js/qorg_smart_desktop.js').read_text()
SERVICE=(ROOT/'qorg/design_system/service.py').read_text()
SETTINGS=json.loads((ROOT/'qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json').read_text())

def test_consolidated_native_asset_contract():
 assert HOOKS.count('qorg_native_workspace_experience.css')==1
 for old in ('qorg_design_system_v2.css','experience_components_v2.css','document_experience.css','journey_experience.css','qorg_smart_home.css','qorg_overview_v2.css'):
  assert old not in HOOKS
 for selector in ('.apps-container','.workspace-container','.form-section','.form-grid','.list-row','.experience-document-context','.experience-journey__rail'):
  assert selector in CSS
 assert '!important' not in CSS and 'position: fixed' not in CSS

def test_native_settings_have_runtime_consumers():
 fields={f['fieldname']:f for f in SETTINGS['fields']}
 expected={'native_content_max_width':1440,'native_page_padding':24,'native_section_spacing':16,'native_surface_radius':12,'native_surface_shadow':6,'native_hover_lift':2}
 for name,default in expected.items():
  assert name in fields and int(fields[name]['default'])==default
  assert name in SERVICE
  assert '--qorg-'+name.replace('_','-') in CSS

def test_parallel_home_is_retired_without_breaking_profile_api():
 assert 'frappe.set_route("workspace", "management-overview")' in SMART
 assert 'frappe.set_route("qorg-home")' not in SMART
 assert (ROOT/'qorg/experience/home_service.py').exists()
 assert not (ROOT/'qorg/page/qorg_home/qorg_home.json').exists()

def test_cycle_and_accessibility_contract():
 for state in ('completed','active','partial','returned','blocked'):
  assert f'data-state="{state}"' in CSS
 for token in ('prefers-reduced-motion','max-width: 767px','inset-inline'):
  assert token in CSS

def test_all_non_layout_settings_have_explicit_defaults():
 layout={"Section Break","Column Break","Tab Break","HTML","Heading","Table"}
 missing=[f["fieldname"] for f in SETTINGS["fields"] if f.get("fieldtype") not in layout and "default" not in f]
 assert missing == []

def test_journey_settings_are_validated_delivered_and_consumed():
 expected={
  "journey_show_summary":"1", "journey_marker_size":"22", "journey_stage_min_width":"164",
  "journey_completed_color":"#2E7D32", "journey_partial_color":"#B45309",
  "journey_returned_color":"#7C3AED", "journey_blocked_color":"#B42318",
 }
 fields={f["fieldname"]:f for f in SETTINGS["fields"]}
 runtime=(ROOT/"public/js/qorg_theme_runtime.js").read_text()
 controller=(ROOT/"qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.py").read_text()
 for name,default in expected.items():
  assert fields[name]["default"] == default
  if fields[name]["fieldtype"] == "Color":
   assert '"journey_"' in SERVICE
  else:
   assert name in SERVICE or name in runtime
  assert "--qorg-"+name.replace("_","-") in CSS or name in runtime
 assert "journey_marker_size" in controller and "journey_stage_min_width" in controller

def test_selectively_restored_sidebar_and_widget_contracts():
 for token in (
  ".body-sidebar", ".standard-sidebar-item.active-sidebar", ".active-sidebar",
  "inset-inline-start", ".links-widget-box", ".dashboard-widget-box",
  ".number-card", ".dropdown-menu .dropdown-item", ".awesomplete > ul > li",
  ".experience-document-context__state", '.experience-document-attention [data-severity="danger"]',
 ):
  assert token in CSS
 assert "qorg-smart-home" not in CSS
 assert "qorg-home-module-card" not in CSS

def test_all_still_used_legacy_experience_classes_are_migrated():
 for token in (
  ".qorg-component-dialog", ".qorg-component-list-row", ".experience-form-surface",
  ".experience-dialog-surface", ".experience-grid-surface", ".experience-tabs-surface",
  ".experience-filter-surface", ".experience-list-surface", ".experience-report-surface",
  ".form-dashboard-section", ".experience-document-context__identity",
  ".experience-document-context__doctype", ".experience-document-context__facts",
  ".experience-document-context__empty", ".experience-document-related",
 ):
  assert token in CSS

def test_runtime_state_and_workspace_surface_classes_are_migrated():
 assert ".experience-component-state" in CSS
 assert ".qorg-surface-workspace" in CSS
