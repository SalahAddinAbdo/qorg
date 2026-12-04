import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_numbering_is_in_main_provisioning_path():
 s=(ROOT/'printing/provisioning.py').read_text();ast.parse(s)
 assert 'html = _with_browser_numbering(html, rule.document_type, name)' in s
 assert 'if rule.get("target_print_format")' in s and '_integrate_target_print_format(rule)' in s
def test_universal_template_excludes_hidden_fields():
 s=(ROOT/'printing/templates/universal_dynamic_print_format.html').read_text()
 assert 'df.print_hide != 1 and df.hidden != 1' in s
 assert 'cdf.print_hide != 1 and cdf.hidden != 1' in s
def test_cost_distribution_internal_fields_are_not_printed():
 d=json.loads((ROOT/'qorg/doctype/cost_distribution_row/cost_distribution_row.json').read_text());f={x['fieldname']:x for x in d['fields']}
 for n in ('source_snapshot','source_key','source_row','page_break','validation_message'):assert f[n].get('print_hide')==1
 assert sum(int(x.get('columns') or 1) for x in d['fields'] if x.get('in_list_view'))<=8
def test_material_request_print_hygiene_is_provisioned():
 s=(ROOT/'qorg/procurement_contracting/provisioning.py').read_text();ast.parse(s)
 for n in ('projected_qty','picked_qty','reorder_level','reorder_qty'):assert n in s
 assert 'reconcile_material_request_item_print_properties()' in s


def test_universal_format_honours_standard_frappe_print_settings():
    template=(ROOT/'printing/templates/universal_dynamic_print_format.html').read_text()
    for token in (
        "print_settings.get('print_uom_after_quantity')",
        "print_settings.get('compact_item_print')",
        "print_settings.get('allow_page_break_inside_tables')",
        "print_settings.get('print_taxes_with_zero_amount')",
        "print_settings.get('add_draft_heading')",
        "cdf.fieldname in qorg_quantity_fields",
        'qorg_quantity_fields',
        'qorg_compact_item_fields',
        'qorg-draft-heading',
    ):
        assert token in template


def test_universal_format_has_no_undefined_child_macro():
    template=(ROOT/'printing/templates/universal_dynamic_print_format.html').read_text()
    assert 'child_printable_value(' not in template
    assert "frappe.format(child_value, cdf, row)" in template
    assert "cdf.fieldname in qorg_quantity_fields" in template
