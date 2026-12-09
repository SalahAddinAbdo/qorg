from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_summary_definitions_cover_core_and_extended_documents():
 s=(ROOT/'qorg/experience/document_experience.py').read_text()
 for doctype in ('Project','Purchase Order','Sales Invoice','Asset Custody','Vehicle Trip','Travel Report','Training Follow-up','Service and Allowance Accrual'):
  assert f'"{doctype}"' in s
 assert 'get_document_journey_payload' in s and 'get_document_metrics' in s
 assert 'frappe.has_permission(doctype, "read", name)' in s
 assert '.save(' not in s and 'db.set_value' not in s
def test_client_renders_summary_attention_and_related_docs_safely():
 s=(ROOT/'public/js/document_experience.js').read_text()
 assert 'document_experience.get_document_experience' in s
 assert 'Related documents' in s and 'Needs attention' in s
 assert 'frappe.utils.escape_html' in s and 'frappe.set_route("Form"' in s
 assert 'set_value' not in s and 'add_custom_button' not in s
def test_document_css_has_mobile_related_actions():
 s=(ROOT/'public/css/document_experience.css').read_text()
 assert 'experience-document-attention' in s and 'experience-document-related' in s
 assert 'min-block-size:var(--qorg-v2-touch-target)' in s
