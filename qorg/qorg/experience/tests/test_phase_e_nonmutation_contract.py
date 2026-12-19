"""Source-level safeguards for the Experience migration acceptance gate."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_reconciliation_is_pure_and_reports_no_writes():
    path = ROOT / 'page_content_reconciliation.py'
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'reconcile_my_work')
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
    banned = {'insert','save','delete','set_value','db_set','commit','new_doc'}
    assert not any(isinstance(c.func, ast.Attribute) and c.func.attr in banned for c in calls)
    assert "'write_performed': False" in path.read_text()

def test_my_work_migration_is_explicit_and_off_by_default():
    import json
    p = ROOT.parent / 'doctype/experience_settings/experience_settings.json'
    fields = {f['fieldname']:f for f in json.loads(p.read_text())['fields']}
    assert str(fields['my_work_page_cards_managed']['default']) == '0'
    source = (ROOT.parent / 'doctype/experience_settings/experience_settings.py').read_text()
    assert "if cint(self.get('my_work_page_cards_managed')):" in source
    assert "ready_for_native_card_retirement" in source

def test_page_content_read_path_does_not_write_configuration():
    source = (ROOT / 'page_presentation.py').read_text()
    tree = ast.parse(source)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'build_page_presentation')
    banned = {'insert','save','delete','set_value','db_set','commit','new_doc'}
    assert not any(isinstance(c.func, ast.Attribute) and c.func.attr in banned for c in ast.walk(fn) if isinstance(c, ast.Call))
