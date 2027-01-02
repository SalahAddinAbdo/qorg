import ast, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def test_rule_fields():
    d=json.loads((ROOT/'qorg/doctype/managed_print_format_rule/managed_print_format_rule.json').read_text()); f={x['fieldname']:x for x in d['fields']}
    for n in ('target_print_format','page_number_mode','page_number_position','page_number_anchor','horizontal_offset','vertical_offset','page_container_selector','pdf_renderer_policy'): assert n in f
def test_api_and_assets():
    api=(ROOT/'printing/browser_page_numbering.py').read_text(); ast.parse(api)
    js=(ROOT/'public/js/browser_print_page_numbering_v3.js').read_text(); hooks=(ROOT/'hooks.py').read_text()
    for token in ('SAFE_SELECTOR','(-20, 20)','(-30, 30)','footer_reserve_height','printable_page_height','_number_or_default','page_size','page_orientation','page_top_margin','page_bottom_margin'): assert token in api
    for token in ('.qorg-browser-print-page','.print-page','.page-break','beforeprint','afterprint','qorg-physical-print-page','qorg-fallback-print-root','--qorg-printable-page-height','--qorg-page-number-footer-gap','PAGE_SIZES_MM','readPageRuleSize','resolvePageGeometry','css-page-rule','page_top_margin','page_bottom_margin'): assert token in js
    assert 'target_print_format == print_format' in (ROOT/'printing/rule_selection.py').read_text()
    assert hooks.count('browser_print_page_numbering_v3.js')==2 and hooks.count('browser_print_page_numbering_v3.css')==2
def test_renderer_policy_safe():
    s=(ROOT/'printing/provisioning.py').read_text(); ast.parse(s)
    assert 'meta.has_field("pdf_generator")' in s and '("chrome", "Chromium", "Chrome")' in s


def test_standalone_printview_runtime_support():
    js=(ROOT/'public/js/browser_print_page_numbering_v3.js').read_text()
    for token in ('requestSettings','const endpoint = `/api/method/${API}','document.readyState === "loading"','#qorg-browser-print-context','parseSettings'):
        assert token in js

def test_bootstrap_and_grid_reconciliation_are_idempotent():
    provisioning=(ROOT/'printing/provisioning.py').read_text(); ast.parse(provisioning)
    integration=(ROOT/'qorg/project_management/print_settings_integration.py').read_text(); ast.parse(integration)
    for token in ('_with_browser_numbering','data-qorg-browser-print-numbering','_integrate_target_print_format'):
        assert token in provisioning
    for token in ('reconcile_managed_print_rule_grid','include_workflow_status','include_signatures'):
        assert token in integration


def test_page_floor_applies_to_frappe_screen_preview_and_print():
    css=(ROOT/'public/css/browser_print_page_numbering_v3.css').read_text()
    rule='.qorg-numbered-print-page.qorg-physical-print-page'
    assert rule in css
    assert 'min-height: var(--qorg-printable-page-height, 277mm) !important;' in css
    assert css.index(rule) < css.rindex('@media print')
    assert 'Frappe\'s print preview is rendered in screen media' in css


def test_saved_settings_are_applied_inline_with_priority():
    js=(ROOT/'public/js/browser_print_page_numbering_v3.js').read_text()
    for token in (
        'function setManagedVariable',
        'style.setProperty(name, value, "important")',
        'page.style.setProperty("min-height", printableHeight + "mm", "important")',
        'function applyEffectiveAnchor',
        'footerReserve + footerGap',
        'number.style.setProperty("bottom", bottom + "mm", "important")',
        'qorgEffectiveFooterReserve',
        'qorgEffectiveBottom',
    ):
        assert token in js
    assert 'setVariableUnlessDeclared' not in js


def test_versioned_assets_are_used_by_hooks_and_provisioning():
    hooks=(ROOT/'hooks.py').read_text()
    provisioning=(ROOT/'printing/provisioning.py').read_text()
    js=(ROOT/'public/js/browser_print_page_numbering_v3.js').read_text()
    css=(ROOT/'public/css/browser_print_page_numbering_v3.css').read_text()
    assert hooks.count('browser_print_page_numbering_v3.js') == 2
    assert hooks.count('browser_print_page_numbering_v3.css') == 2
    assert 'browser_print_page_numbering_v3.js' in provisioning
    assert 'browser_print_page_numbering_v3.css' in provisioning
    assert 'RUNTIME_VERSION = "2.7.0"' in js
    assert 'version: RUNTIME_VERSION' in js
    assert 'qorgEffectiveBottom' in js
    assert 'qorg-numbered-print-page' in css


def test_existing_print_format_bootstrap_is_upgraded():
    provisioning=(ROOT/'printing/provisioning.py').read_text()
    assert 'upgrade_numbering_asset_urls(html or "")' in provisioning
    assert 'value.replace(old, new)' in provisioning
    assert 'browser_print_page_numbering.js' in provisioning
    assert 'browser_print_page_numbering_v3.js' in provisioning
    assert 'browser_print_page_numbering.css' in provisioning
    assert 'browser_print_page_numbering_v3.css' in provisioning


def test_print_settings_numbering_layout_is_three_ordered_columns():
    integration=(ROOT/'qorg/project_management/print_settings_integration.py').read_text()
    ast.parse(integration)
    expected=(
        ('qorg_browser_numbering_section','qorg_print_font_en'),
        ('qorg_enable_browser_page_numbers','qorg_browser_numbering_section'),
        ('qorg_default_page_number_font_size','qorg_default_page_number_language'),
        ('qorg_browser_numbering_column','qorg_default_page_number_font_size'),
        ('qorg_default_page_number_first_page','qorg_browser_numbering_column'),
        ('qorg_default_page_number_footer_gap','qorg_default_footer_reserve_height'),
        ('qorg_browser_numbering_page_column','qorg_default_page_number_footer_gap'),
        ('qorg_default_page_size','qorg_browser_numbering_page_column'),
        ('qorg_default_printable_page_height','qorg_default_page_bottom_margin'),
        ('qorg_management_section','qorg_default_printable_page_height'),
    )
    for fieldname, insert_after in expected:
        assert f'("{fieldname}", "{insert_after}")' in integration
    assert integration.count('"fieldtype":"Column Break"') >= 2


def test_direct_frappe_print_waits_for_numbering():
    js=(ROOT/'public/js/browser_print_page_numbering_v3.js').read_text()
    for token in (
        'const nativePrint = window.print.bind(window)',
        'async function prepareAndPrint()',
        'await refresh()',
        'requestAnimationFrame(() => requestAnimationFrame(resolve))',
        'function installPrintGate()',
        'window.print = function qorgPreparedPrint()',
        'nativePrint()',
        'prepareAndPrint,',
    ):
        assert token in js
    assert 'beforeprint is synchronous' in js


def test_blank_target_integrates_all_custom_formats_for_doctype():
    source=(ROOT/"printing/provisioning.py").read_text()
    assert "def _integrate_document_print_formats(document_type):" in source
    assert 'filters={"doc_type": document_type, "disabled": 0, "custom_format": 1}' in source
    assert "integrated_count += _integrate_document_print_formats(rule.document_type)" in source
    assert "Blank target means" in source
    assert '"integrated": integrated_count' in source

def test_external_standard_formats_are_not_rewritten():
    source=(ROOT/"printing/provisioning.py").read_text()
    assert 'doc.standard == "Yes" and doc.module != "QOrg"' in source
