"""Regression checks for synchronous native accounting-dimension setup."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import load

NATIVE = "erpnext.accounts.doctype.accounting_dimension.accounting_dimension"
SETTER = "frappe.custom.doctype.property_setter.property_setter"


class DimensionReadinessTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.accounting_dimensions.provisioning", "accounting_dimensions/provisioning.py")
        self.dimension = Doc(name="Budget Line", fieldname="budget_line", disabled=0)
        self.f.db.get_value.return_value = self.dimension.name
        self.f.get_doc.return_value = self.dimension
        self.fields = {"GL Entry": {}, "Budget": {"budget_against": SimpleNamespace(options="\nCost Center\nProject")}}
        self.link = SimpleNamespace(fieldtype="Link", options="Budget Line", is_virtual=0)
        self.f.get_meta.side_effect = lambda dt, **kw: SimpleNamespace(
            get_field=self.fields[dt].get, issingle=0, is_virtual=0)
        self.f.db.has_column = Mock(return_value=True)
        self.f.db.updatedb = Mock()
        self.f.clear_cache = Mock()
        self.writer = Mock(side_effect=self.add_fields)
        self.setter = Mock()
        modules = patch.dict(sys.modules, {
            NATIVE: mod(NATIVE, get_doctypes_with_dimensions=lambda: ["GL Entry", "Budget"],
                        make_dimension_in_accounting_doctypes=self.writer),
            SETTER: mod(SETTER, make_property_setter=self.setter),
        })
        modules.start()
        self.addCleanup(modules.stop)

    def add_fields(self, doc, doclist):
        for dt in doclist:
            self.fields[dt]["budget_line"] = self.link
        if "Budget" in doclist:
            self.fields["Budget"]["budget_against"].options += "\nBudget Line"

    def test_reconciles_existing_dimension_without_waiting_for_worker(self):
        self.assertEqual(self.m.provision_budget_line_dimension(), "Budget Line")
        self.writer.assert_called_once_with(doc=self.dimension, doclist=["GL Entry", "Budget"])
        self.setter.assert_not_called()
        self.f.db.updatedb.assert_not_called()
        self.m.provision_budget_line_dimension()
        self.assertEqual(self.writer.call_count, 1)

    def test_initial_creation_and_native_schema_provisioning(self):
        self.f.db.get_value.return_value = None
        new = Mock()
        new.insert.return_value = self.dimension
        self.f.get_doc.return_value = new
        self.m.provision_budget_line_dimension()
        new.insert.assert_called_once_with(ignore_permissions=True)
        self.writer.assert_called_once_with(doc=self.dimension, doclist=["GL Entry", "Budget"])

    def test_existing_disabled_dimension_is_not_reenabled(self):
        self.dimension.disabled = 1
        self.m.provision_budget_line_dimension()
        self.writer.assert_not_called()
        self.f.db.set_value.assert_not_called()

    def test_conflicting_name_or_field_does_not_overwrite(self):
        self.dimension.fieldname = "another_dimension"
        with self.assertRaises(Denied):
            self.m.provision_budget_line_dimension()
        self.dimension.fieldname = "budget_line"
        self.fields["GL Entry"]["budget_line"] = SimpleNamespace(fieldtype="Link", options="Account")
        with self.assertRaises(Denied):
            self.m.provision_budget_line_dimension()
        self.writer.assert_not_called()

    def test_repairs_missing_physical_column_using_native_schema_updater(self):
        self.f.db.has_column.side_effect = [False, True, True]
        self.m.provision_budget_line_dimension()
        self.f.db.updatedb.assert_called_once_with("GL Entry")

    def test_repairs_missing_selector_without_overwriting_other_choices(self):
        self.fields["Budget"]["budget_line"] = self.link
        self.fields["Budget"]["budget_against"].options += "\nDepartment"
        self.m.provision_budget_line_dimension()
        self.setter.assert_called_once_with("Budget", "budget_against", "options",
                                            "\nCost Center\nProject\nDepartment\nBudget Line", "Text")
