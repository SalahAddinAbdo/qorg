from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_executive_metrics_include_reproducible_filters_and_client_applies_them():
 py=(ROOT/'qorg/experience/executive_brief.py').read_text();js=(ROOT/'qorg/page/executive_brief/executive_brief.js').read_text()
 assert '"filters": filters' in py
 shared=(ROOT/'public/js/experience_page_components.js').read_text()
 assert 'frappe.route_options = {...destination.filters}' in shared and "frappe.set_route('List', destination.target)" in shared
def test_translation_audit_covers_primary_new_surfaces():
 s=(ROOT/'qorg/experience/translation_audit.py').read_text()
 for name in ('journey_experience.js','executive_brief.js','experience_preview.js'):
  assert name in s
 assert 'VISIBLE_CALL' in s and 'message_count' in s
