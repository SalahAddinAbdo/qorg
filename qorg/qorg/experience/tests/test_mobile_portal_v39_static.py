from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_mobile_actions_reuse_native_buttons_without_duplicate_permission_logic():
 s=(ROOT/'public/js/mobile_primary_action.js').read_text();h=(ROOT/'hooks.py').read_text()
 assert 'original.click()' in s and '.page-actions .btn-primary' in s
 assert 'frappe.ui.Dialog' in s and 'More actions' in s
 assert 'frappe.call' not in s and 'set_value' not in s and 'add_custom_button' not in s
 assert '/assets/qorg/js/mobile_primary_action.js' in h
def test_portal_steps_only_activate_for_long_forms_and_use_native_submit():
 s=(ROOT/'public/js/portal_step_experience.js').read_text();h=(ROOT/'hooks.py').read_text()
 assert 'steps.length < 3' in s and 'validateSection' in s
 assert 'nativeSubmit?.click()' in s and 'reportValidity' in s
 assert 'portal_step_experience.js' in h
 assert 'fetch(' not in s and 'frappe.call' not in s
def test_mobile_and_portal_css_are_touch_safe():
 m=(ROOT/'public/css/mobile_experience.css').read_text();w=(ROOT/'public/css/web_experience_v2.css').read_text()
 assert 'experience-mobile-actions' in m and 'var(--experience-safe-bottom)' in m
 assert 'experience-webform-steps' in w and 'var(--qorg-v2-touch-target)' in w
