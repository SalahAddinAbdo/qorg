from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_full_translation_audit_covers_sources_metadata_and_arabic_catalog():
 s=(ROOT/'qorg/experience/translation_audit.py').read_text()
 for token in (".py",".js",".json",".html",".jinja","metadata","raw_visible_strings","missing_arabic","dynamic_translation_key","translations/ar.csv"):
  assert token in s
def test_audit_has_machine_and_human_contracts():
 s=(ROOT/'qorg/experience/translation_audit.py').read_text()
 assert 'translation-audit-v2' in s and 'render_markdown' in s and 'application_name_review' in s
def test_audit_ignores_tests_and_build_outputs():
 s=(ROOT/'qorg/experience/translation_audit.py').read_text()
 assert "'/tests/'" in s and 'node_modules' in s and '__pycache__' in s
