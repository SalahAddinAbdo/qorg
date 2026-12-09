from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_obsolete_assets_are_unhooked_and_canonical_sources_contain_their_responsibilities():
 h=(ROOT/'hooks.py').read_text();login=(ROOT/'public/js/qorg_login_experience.bundle.js').read_text();scss=(ROOT/'public/scss/qorg_login_experience.bundle.scss').read_text();components=(ROOT/'public/css/experience_components_v2.css').read_text()
 for name in ('qorg_login_experience_hotfix.css','qorg_login_experience_hotfix.js','qorg_component_theme_adapter.css'):
  assert name not in h
 assert 'consolidated authentication compatibility runtime' in login
 assert 'consolidated compatibility rules' in scss
 assert 'consolidated native component adapter' in components
def test_select_patch_is_merged_and_cleanup_is_exact():
 theme=(ROOT/'public/css/qorg_theme_runtime.css').read_text();cleanup=(ROOT/'source_cleanup_v40.sh').read_text()
 assert 'MERGED SOURCE: qorg_native_select_v134.css' in theme
 for name in ('qorg_login_experience_hotfix.css','qorg_login_experience_hotfix.js','qorg_native_select_v134.css','qorg_component_theme_adapter.css'):
  assert name in cleanup
 assert 'frappe' not in cleanup and 'erpnext' not in cleanup and 'hrms' not in cleanup
def test_theme_runtime_has_no_interval_polling():
 s=(ROOT/'public/js/qorg_theme_runtime.js').read_text()
 assert 'setInterval(' not in s and 'requestAnimationFrame(install)' in s
def test_selector_ownership_is_documented():
 s=(ROOT/'SELECTOR_OWNERSHIP_V40.md').read_text()
 for name in ('qorg_design_system_v2.css','experience_components_v2.css','qorg_theme_runtime.css/js','qorg_login_experience.bundle.scss/js'):
  assert name in s
