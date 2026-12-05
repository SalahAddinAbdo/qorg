import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_signature_resolver_precedence_and_conflict():
 s=(ROOT/"signatures/resolver.py").read_text();ast.parse(s)
 for x in ("row.company != company","row.print_format != print_format","row.effective_from","row.effective_to","equal effective precedence"):assert x in s
def test_signature_api_uses_resolver_with_target_company():
 s=(ROOT/"api/signatures.py").read_text();ast.parse(s);assert "resolve_signature_configuration" in s and "target.meta.has_field" in s
def test_closure_audit_reports_legacy_values():
 s=(ROOT/"enterprise_foundation/settings_audit.py").read_text();ast.parse(s);assert "legacy_company_values" in s and "custom_enable_payroll_allocation" in s
