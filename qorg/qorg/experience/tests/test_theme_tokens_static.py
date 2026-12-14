from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_theme_contract():
    backend=(ROOT/'experience/page_presentation.py').read_text()
    frontend=(Path(__file__).resolve().parents[3]/'public/js/experience_page_components.js').read_text()
    css=(Path(__file__).resolve().parents[3]/'public/css/experience_page_components.css').read_text()
    for field in ('primary_color','secondary_color','desk_button_radius','workspace_widget_radius'):
        assert field in backend
    for var in ('--experience-accent','--experience-secondary','--experience-action-radius','--experience-card-radius'):
        assert var in frontend
    assert '--experience-secondary' in css
    assert '--experience-card-radius' in css
