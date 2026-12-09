from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_assets_order_and_events():
 h=(ROOT/'hooks.py').read_text(); j=(ROOT/'public/js/mobile_experience.js').read_text(); c=(ROOT/'public/css/mobile_experience.css').read_text()
 assert '/assets/qorg/js/mobile_experience.js' in h and '/assets/qorg/css/mobile_experience.css' in h
 assert h.index('journey_experience.js') < h.index('mobile_experience.js')
 assert h.index('qorg_native_workspace_experience.css') < h.index('mobile_experience.css')
 assert 'visualViewport' in j and 'orientationchange' in j and 'matchMedia' in j
 assert 'requestAnimationFrame' in j and 'experience-mobile' in j
 assert 'setInterval' not in j and 'frappe.call' not in j
 assert 'safe-area-inset-bottom' in c and '100dvh' in c
 assert '--qorg-v2-touch-target' in c and 'overscroll-behavior-inline' in c
 assert '@media (max-width: 419px)' in c and 'orientation: landscape' in c
 assert 'qorg-action-rail' in c and '#qorg-smart-header-actions' in c
 assert '!important' not in c
