from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[3]
NEW_JS=['qorg_smart_desktop.js','qorg_surface_runtime.js','experience_component_runtime.js','document_experience.js','journey_experience.js','mobile_experience.js','web_surface_runtime.js']
NEW_CSS=['qorg_smart_desktop.css','qorg_design_system_v2.css','qorg_native_navigation.css','qorg_overview_v2.css','experience_components_v2.css','document_experience.css','journey_experience.css','mobile_experience.css','web_experience_v2.css']
def test_new_js_security_and_performance_contract():
 for name in NEW_JS:
  s=(ROOT/'public/js'/name).read_text()
  assert 'eval(' not in s and 'new Function' not in s and 'document.write' not in s
  assert 'localStorage.setItem' not in s and 'sessionStorage.setItem' not in s
  assert 'setInterval(' not in s
  assert 'innerHTML = response' not in s
 assert sum((ROOT/'public/js'/n).read_text().count('MutationObserver') for n in NEW_JS) <= 4
def test_new_css_accessibility_contract():
 texts={n:(ROOT/'public/css'/n).read_text() for n in NEW_CSS}
 adapter=texts.pop('experience_components_v2.css')
 assert all('!important' not in text for text in texts.values())
 marker='/* v4.0 consolidated native component adapter */'
 assert marker in adapter
 before, scoped_adapter=adapter.split(marker,1)
 assert '!important' not in before
 assert scoped_adapter.count('!important') == 24
 assert 'html[data-qorg-theme-runtime="1"]' in scoped_adapter
 text='\n'.join([*texts.values(),adapter])
 assert 'focus-visible' in text
 assert 'prefers-reduced-motion' in text
 assert 'safe-area-inset' in text
 assert '--qorg-v2-touch-target' in text
 assert 'padding-inline' in text or 'margin-inline' in text
def test_asset_registration_has_no_duplicates():
 h=(ROOT/'hooks.py').read_text()
 for name in NEW_JS+NEW_CSS: assert h.count(name)==1, name
def test_user_labels_never_prefix_application_name():
 sources=[ROOT/'qorg/page/qorg_home/qorg_home.js',ROOT/'public/js/qorg_smart_desktop.js',ROOT/'public/js/document_experience.js',ROOT/'public/js/journey_experience.js']
 pattern=re.compile(r'''__\(["'](?:QOrg|Q Org)[^"']*["']\)''')
 for p in sources: assert not pattern.search(p.read_text()),p
