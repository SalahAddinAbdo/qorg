from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / 'public/js/qorg_smart_desktop_v249.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public/css/qorg_smart_desktop_v249.css').read_text(encoding='utf-8')


def test_metric_markup_groups_value_and_label_beside_icon():
    for token in ('qorg-home-metric__icon', 'qorg-home-metric__content', 'qorg-home-metric__value', 'qorg-home-metric__label'):
        assert token in JS
    assert 'aria-hidden="true"' in JS


def test_metric_layout_is_direction_aware_and_has_visual_separator():
    assert 'display:flex!important' in CSS
    assert 'inset-inline-start:0' in CSS
    assert 'margin-inline-start:auto' in CSS
    assert '.qorg-home-metric__icon::after' in CSS


def test_all_click_modes_and_filters_are_honored():
    assert 'frappe.route_options=filters;frappe.set_route("List",doctype)' in JS
    assert 'frappe.route_options=filters;frappe.set_route("query-report",reference)' in JS
    assert 'frappe.set_route("Workspaces",reference)' in JS
    assert 'action==="No Action"' in JS
    assert 'b.dataset.unavailable==="1"' in JS


def test_metric_configuration_participates_in_render_signature():
    assert '(c.desktop_metrics||[]).map' in JS
    for token in ('x.click_action', 'x.click_reference', 'x.filters', 'x.value'):
        assert token in JS
