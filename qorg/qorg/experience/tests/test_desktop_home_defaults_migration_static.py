import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
META=json.loads((ROOT/'qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json').read_text())
MIGRATION=(ROOT/'qorg/experience/desktop_home_defaults.py').read_text()
HOOKS=(ROOT/'hooks.py').read_text()

def test_hidden_version_marker_is_in_schema_and_order():
    fields={f['fieldname']:f for f in META['fields']}
    marker=fields['desktop_home_defaults_version']
    assert marker['fieldtype']=='Int'
    assert marker['default']=='0'
    assert marker['hidden']==1
    assert 'desktop_home_defaults_version' in META['field_order']

def test_defaults_are_complete_and_versioned_once():
    expected=(
      'desktop_home_enabled','desktop_home_layout','desktop_home_backdrop','desktop_home_color_strength',
      'desktop_home_show_photo','desktop_home_show_company','desktop_home_show_search',
      'desktop_home_hide_navbar_search','desktop_home_show_attention','desktop_home_metric_limit',
      'desktop_home_show_quick_actions','desktop_home_quick_action_limit','desktop_home_app_columns',
      'desktop_home_tablet_columns','desktop_home_mobile_columns',
    )
    for name in expected: assert f'"{name}"' in MIGRATION
    assert 'current_version >= DEFAULTS_VERSION' in MIGRATION
    assert 'doc.set("desktop_home_defaults_version", DEFAULTS_VERSION)' in MIGRATION

def test_repository_lifecycle_runs_defaults_on_install_and_migrate():
    dotted='qorg.qorg.experience.desktop_home_defaults.provision_desktop_home_defaults'
    assert dotted in HOOKS
    assert 'for _qorg_lifecycle_hooks in (after_install, after_migrate)' in HOOKS

def test_actual_desktop_dom_and_diagnostics_are_supported():
    js=(ROOT/'public/js/qorg_smart_desktop_v220.js').read_text()
    assert '.desktop-container > .icons-container > .icons' in js
    assert 'document.documentElement.dataset.qorgSmartDesktop = "2.2.0"' in js
    assert 'disabled-in-settings' in js
    assert 'rendered' in js
