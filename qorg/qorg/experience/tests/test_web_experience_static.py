from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_web_assets_and_scopes():
 h=(ROOT/'hooks.py').read_text();j=(ROOT/'public/js/web_surface_runtime.js').read_text();c=(ROOT/'public/css/web_experience_v2.css').read_text()
 assert '/assets/qorg/js/web_surface_runtime.js' in h and '/assets/qorg/css/web_experience_v2.css' in h
 for value in ('authentication','portal','web-form','print','website'): assert f'"{value}"' in j
 assert 'requestAnimationFrame' in j and 'MutationObserver' in j and 'setInterval' not in j
 assert 'frappe.call' not in j and 'document.body.innerHTML' not in j
 assert 'data-experience-web-surface' in c and 'experience-portal' in c and 'experience-print' in c
 assert 'web_experience_v2.css' not in h.split('web_include_css',1)[0]
 assert 'safe-area-inset' in c and '@media print' in c and 'prefers-reduced-motion' in c
 assert 'overscroll-behavior-inline' in c and '!important' not in c

def test_print_runtime_is_single_current_generation():
 h=(ROOT/'hooks.py').read_text();p=(ROOT/'printing/provisioning.py').read_text()
 assert h.count('browser_print_page_numbering_v3.js') == 2
 assert h.count('browser_print_page_numbering_v3.css') == 2
 assert 'browser_print_page_numbering_v3.js' in p and 'browser_print_page_numbering_v3.css' in p
 assert 'QOrgPrintViewPage' in h
