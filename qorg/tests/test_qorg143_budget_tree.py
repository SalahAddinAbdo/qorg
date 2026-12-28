"""Source-only checks for the native Budget Line nested-set repair."""
from unittest.mock import Mock, patch
import sys

from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Denied, mod


class BudgetTreeTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.patches.v6_16.repair_budget_line_nested_set",
                      "patches/v6_16/repair_budget_line_nested_set.py")
        self.root = Record(name="P", project="P", is_group=1, parent_budget_line=None,
                           old_parent=None, lft=1, rgt=4)
        self.leaf = Record(name="P-A", project="P", is_group=0, parent_budget_line="P",
                           old_parent="P", lft=2, rgt=3)

    def test_valid_tree_does_not_write(self):
        self.f.get_all.return_value = [self.root, self.leaf]
        self.m.execute()
        self.f.db.set_value.assert_not_called()

    def test_invalid_indexes_rebuild_using_frappe(self):
        broken = [Record(self.root, lft=0, rgt=0), Record(self.leaf, lft=0, rgt=0)]
        self.f.get_all.side_effect = [broken, [self.root, self.leaf]]
        rebuild = Mock()
        with patch.dict(sys.modules, {"frappe.utils.nestedset": mod("nestedset", rebuild_tree=rebuild)}):
            self.m.execute()
        rebuild.assert_called_once_with("Budget Line")
        self.f.db.set_value.assert_not_called()

    def test_old_parent_repaired_without_financial_write(self):
        self.leaf["old_parent"] = "OTHER"
        self.f.get_all.return_value = [self.root, self.leaf]
        self.m.execute()
        self.f.db.set_value.assert_called_once_with("Budget Line", "P-A", "old_parent",
                                                     "P", update_modified=False)

    def test_bad_parent_and_cycle_refused_before_write(self):
        self.leaf["project"] = "OTHER"
        with self.assertRaises(Denied):
            self.m.validate_hierarchy([self.root, self.leaf])
        self.leaf.update(project="P", is_group=1, parent_budget_line="P")
        self.root["parent_budget_line"] = "P-A"
        with self.assertRaisesRegex(Denied, "cycle"):
            self.m.validate_hierarchy([self.root, self.leaf])
        self.f.db.set_value.assert_not_called()

    def test_overlapping_siblings_not_valid_nested_set(self):
        self.root["rgt"] = 8
        self.leaf["rgt"] = 6
        other = Record(self.leaf, name="P-B", lft=3, rgt=5)
        self.assertFalse(self.m.indexes_valid([self.root, self.leaf, other]))
