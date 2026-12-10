from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HOOKS=(ROOT/'hooks.py').read_text()
DESKTOP=(ROOT/'public/js/qorg_smart_desktop.js').read_text()
DESKTOP_CSS=(ROOT/'public/css/qorg_smart_desktop.css').read_text()
UX=(ROOT/'public/css/qorg_native_workspace_experience.css').read_text()
def test_desktop_landing_covers_apps_route_and_has_greeting_search():
 assert '["desktop", "apps"]' in DESKTOP
 assert '#page-apps' in DESKTOP and '.apps-page' in DESKTOP
 assert 'Good morning' in DESKTOP and 'qorg-smart-desktop-search' in DESKTOP
 assert 'Search applications, documents, and actions' in DESKTOP
 assert '.qorg-smart-desktop-hero' in DESKTOP_CSS and '.qorg-smart-desktop-search' in DESKTOP_CSS
def test_redundant_document_context_frontend_is_retired():
 assert 'document_experience.js' not in HOOKS
 assert not (ROOT/'public/js/document_experience.js').exists()
 assert 'journey_experience.js' in HOOKS
def test_journey_current_stage_has_no_halo_and_selector_is_themed():
 assert '.experience-journey__rail [aria-current="step"] { box-shadow:none !important; }' in UX
 for token in ('appearance:none','background-image:linear-gradient','html[dir="rtl"] .experience-journey__select','.experience-journey__select:focus'):
  assert token in UX
