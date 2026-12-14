from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_section_groups_and_theme():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    css=(ROOT/'../public/css/experience_page_components.css').read_text()
    assert 'groups.get(key).nodes.push(node)' in js
    assert 'ordered.flatMap(group => group.nodes)' in js
    assert "a.key === 'Header'" in js
    assert 'node.hidden = Boolean' in js
    assert '[data-theme="dark"]' in css
    assert '[data-page-section][hidden]' in css

def test_all_pages_have_render_contract():
    for name in ('executive_brief','my_work_center','experience_preview'):
        js=(ROOT/f'page/{name}/{name}.js').read_text()
        assert 'data-page-section' in js
        assert 'experiencePageComponents?.mount' in js
