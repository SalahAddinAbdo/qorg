from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HOOKS=(ROOT/'hooks.py').read_text()
DESKTOP=(ROOT/'public/js/qorg_smart_desktop_v223.js').read_text()
DESKTOP_CSS=(ROOT/'public/css/qorg_smart_desktop_v223.css').read_text()
JOURNEY=(ROOT/'public/js/journey_experience.js').read_text()
UX=(ROOT/'public/css/qorg_native_workspace_experience.css').read_text()

def test_desktop_home_replaces_old_hero_augmentation():
    assert 'qorg-native-home-v2' in DESKTOP
    assert 'qorg-home-shell' in DESKTOP
    assert 'Open management workspace' not in DESKTOP
    assert 'available areas' not in DESKTOP.lower()
    assert 'Search documents, reports, and actions' in DESKTOP

def test_redundant_document_context_frontend_is_retired():
    assert 'document_experience.js' not in HOOKS
    assert not (ROOT/'public/js/document_experience.js').exists()
    assert 'journey_experience.js' in HOOKS

def test_journey_mount_is_independent_from_document_context():
    assert '.experience-document-context' not in JOURNEY
    assert 'wrapper.querySelector(".form-layout")' in JOURNEY
    assert 'anchor && anchor.parentNode === point' in JOURNEY

def test_journey_current_stage_has_no_halo_and_selector_is_themed():
    assert '.experience-journey__rail [aria-current="step"] { box-shadow:none !important; }' in UX
    for token in ('appearance:none','background-image:linear-gradient','html[dir="rtl"] .experience-journey__select','.experience-journey__select:focus'):
        assert token in UX
