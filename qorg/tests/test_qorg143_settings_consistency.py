"""Shared settings and print rule regressions; no site changes."""
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Denied, mod
from qorg.printing.rule_selection import select_print_rule
import sys


class SettingsConsistencyTests(Base):
    def test_feature_validation_rejects_invalid_ranges_and_json(self):
        m = load("qorg.qorg.enterprise_foundation.features", "enterprise_foundation/features.py")
        for row in (
            Record(feature_key="design_system", effective_from="2026-12-31", effective_to="2026-12-30"),
            Record(feature_key="design_system", configuration="[1]"),
            Record(feature_key="design_system", configuration="{broken"),
        ):
            with self.assertRaises(Denied):
                m.validate_feature_rows([row])
        row = Record(feature_key="design_system", configuration='{"x":1}')
        m.validate_feature_rows([row])
        with self.assertRaises(Denied):
            m.validate_feature_rows([row,row])
        self.f.flags.in_migrate = True
        m.validate_feature_rows([row,row])

    def test_settings_reconciliation_missing_doctype_not_success(self):
        name = "qorg.qorg.enterprise_foundation.settings_audit"
        with patch.dict(sys.modules, {name:mod(name,audit_settings_consolidation=lambda:{"missing_doctype":True})}):
            m=load("qorg.qorg.enterprise_foundation.settings_reconciliation","enterprise_foundation/settings_reconciliation.py")
            result=m.build_settings_reconciliation_report()
        self.assertFalse(result["ok"])
        self.assertEqual(result["items"][0]["severity"],"Error")

    def test_rule_selection_exact_generic_disabled_and_blank_equivalence(self):
        generic = Record(enabled=1, document_type="Task", target_print_format="", idx=1)
        generic_later = Record(enabled=1, document_type="Task", target_print_format=None, idx=2)
        exact = Record(enabled=1, document_type="Task", target_print_format="Specific", idx=3)
        disabled = Record(enabled=0, document_type="Task", target_print_format="Other", idx=0)
        settings = Record(qorg_rules=[generic_later, exact, disabled, generic])
        self.assertIs(select_print_rule(settings,"Task","Specific"),exact)
        for fmt in ("Other","",None):
            self.assertIs(select_print_rule(settings,"Task",fmt),generic)
        self.assertIsNone(select_print_rule(settings,"Project","Specific"))
        self.assertIsNone(select_print_rule(settings))

    def test_numbering_and_typography_use_same_rule(self):
        # The legacy generic rules deliberately mix NULL and empty format names.
        from qorg.printing import rule_selection
        import importlib
        for name in ("qorg.printing.browser_page_numbering","qorg.printing.typography"):
            sys.modules.pop(name,None)
        numbering=importlib.import_module("qorg.printing.browser_page_numbering")
        typography=importlib.import_module("qorg.printing.typography")
        self.f.get_single=Mock(return_value=Record(qorg_rules=[
            Record(enabled=1,document_type="Task",target_print_format=None,idx=2,page_number_mode="Hide",qorg_print_font_ar="Arial"),
            Record(enabled=1,document_type="Task",target_print_format="",idx=1,page_number_mode="Show",qorg_print_font_ar="Cairo"),
        ]))
        self.assertTrue(numbering.get_effective_settings("Task",None)["enabled"])
        self.assertEqual(typography.resolve_fonts("Task",None)["ar"],"Cairo")
