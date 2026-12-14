from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_scoped_visual_contract():
 s=(ROOT/'public/css/experience_page_components.css').read_text()
 assert 'min-block-size:max(44px,var(--experience-button-height,44px))' in s
 assert '[dir="rtl"]' in s and 'text-align:start' in s
 assert '[data-theme="dark"]' in s
 assert '@media(max-width:480px)' in s and 'overflow-wrap:anywhere' in s
 assert ':focus-visible' in s
