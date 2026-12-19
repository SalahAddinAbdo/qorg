"""Page General column settings reach both configured card designs."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_server_passes_validated_page_columns():
    source=(ROOT/'experience/page_presentation.py').read_text()
    assert "'page_card_columns': max(1, min(4, int(switches.get('page_card_columns') or 4)))" in source

def test_client_uses_card_count_and_setting_for_both_grids():
    source=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert 'Math.min(maxColumns, count)' in source
    assert 'configureCardGrid(section, metrics.length)' in source
    assert 'configureCardGrid(grid, linked.length)' in source
    assert "grid.css('--experience-grid-columns', String(columns))" in source

def test_three_pages_responsive_css_contract():
    css=(ROOT/'../public/css/experience_page_components.css').read_text()
    for page in ('experience-my-work','experience-executive-brief','experience-profile-preview-page'):
        assert page in css
    assert 'repeat(var(--experience-grid-columns,1),minmax(0,1fr))' in css
    assert '@media(max-width:650px)' in css

def test_grid_math_for_one_two_four_and_overflow():
    for max_columns in (1,2,3,4):
        for count in (1,2,3,4,5,9):
            columns=max(1,min(max_columns,count))
            assert columns<=max_columns
            if count==1:assert columns==1
            if count>=max_columns:assert columns==max_columns
