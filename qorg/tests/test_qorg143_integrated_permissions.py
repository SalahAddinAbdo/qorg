"""Regression coverage for allocation scopes and native navigation authorization."""
import sys
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod, install_native_scope_mock


class AllocationScopeTests(Base):
    def setUp(self):
        super().setUp()
        self.f.get_roles.return_value = ["Accounts User"]
        install_native_scope_mock(self, lambda: {"Company": [
            Record(doc="C1", applicable_for="Shared Cost Allocation Rule"),
            Record(doc="C1-Child", applicable_for="Shared Cost Allocation Rule"),
            Record(doc="C2", applicable_for="Purchase Invoice"),
        ]})
        self.f.db.escape.side_effect = lambda v: repr(v)
        self.p = load("qorg.qorg.shared_cost_allocation.permissions", "shared_cost_allocation/permissions.py")
        self.f.validate_and_sanitize_search_inputs = lambda fn: fn
        self.f.get_list = Mock()
        with patch.dict(sys.modules, {
            "qorg.qorg.enterprise_foundation.effective_settings": mod("effective_settings", get_company_effective_setting=Mock())
        }):
            self.api = load("qorg.qorg.shared_cost_allocation.api", "shared_cost_allocation/api.py")

    def test_list_and_direct_company_scope_match_applicable_doctype(self):
        self.assertIn("'C1'", self.p.rule_query())
        self.assertNotIn("'C2'", self.p.rule_query())
        self.assertIn("'C1-Child'", self.p.rule_query())
        self.assertEqual(self.p.allocation_query(), "1=0")
        rule = Doc(doctype="Shared Cost Allocation Rule", company="C1")
        self.assertTrue(self.p.allocation_permission(rule, ptype="read"))
        rule.company = "C2"
        self.assertFalse(self.p.allocation_permission(rule, ptype="read"))
        self.assertFalse(self.p.allocation_permission(Doc(doctype="Shared Cost Allocation Run", company="C1"), ptype="read"))

    def test_cannot_move_a_hidden_rule_to_permitted_company(self):
        rule = Doc(doctype="Shared Cost Allocation Rule", name="R1", company="C1")
        self.f.db.get_value.return_value = "C2"
        self.assertFalse(self.p.allocation_permission(rule, ptype="write"))
        self.f.db.get_value.return_value = "C1"
        self.assertTrue(self.p.allocation_permission(rule, ptype="write"))

    def test_company_defaults_denied_before_fetching_data(self):
        with self.assertRaises(Denied):
            self.api.get_company_defaults("C2")
        self.f.db.get_value.assert_not_called()

    def test_target_record_permission_checked_before_defaults(self):
        project = Doc(company="C1")
        project.check_permission.side_effect = Denied("hidden")
        self.f.get_doc.return_value = project
        with self.assertRaises(Denied):
            self.api.get_target_defaults(project="P1", company="C1")
        project.check_permission.assert_called_once_with("read")

    def test_target_company_cannot_be_omitted_to_bypass_rule_scope(self):
        self.f.get_doc.return_value = Doc(company="C2")
        with self.assertRaises(Denied):
            self.api.get_target_defaults(project="P2")

    def test_voucher_sql_is_scoped_before_pagination(self):
        self.f.get_meta.return_value = Record(istable=0, issingle=0, has_field=lambda f: f == "company")
        filters = dict(company="C1", source_cost_center="CC1", voucher_type="Purchase Invoice")
        self.f.get_list.return_value = ["PI-1"]
        self.f.db.sql.return_value = [("PI-1",)]
        self.assertEqual(self.api.search_eligible_source_vouchers("Purchase Invoice", "", "name", 20, 10, filters), [("PI-1",)])
        self.assertEqual(self.f.get_list.call_args.kwargs["filters"]["docstatus"], 1)
        query, values = self.f.db.sql.call_args.args
        self.assertIn("gle.voucher_no in %(readable_vouchers)s", query)
        self.assertEqual(values["readable_vouchers"], ("PI-1",))
        self.assertEqual(values["start"], 20)
        self.f.db.sql.reset_mock()
        self.f.get_list.return_value = []
        self.assertEqual(self.api.search_eligible_source_vouchers("Purchase Invoice", "", "name", 0, 10, filters), [])
        self.f.db.sql.assert_not_called()


class NativeNavigationTests(Base):
    def setUp(self):
        super().setUp()
        self.report = Mock(return_value=None)
        self.page = Mock(return_value=False)
        self.patch = patch.dict(sys.modules, {
            "qorg.qorg.design_system.api": mod("design_api", _get_permitted_report=self.report, _is_page_permitted=self.page)
        })
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.m = load("qorg.qorg.experience.workspace_presentation", "experience/workspace_presentation.py")

    def test_page_and_report_actions_use_native_check(self):
        self.assertFalse(self.m._allowed(Record(action_type="Open Report", report="Restricted Report")))
        self.assertFalse(self.m._allowed(Record(action_type="Open Page", page="restricted-page")))
        self.report.return_value = Record(name="Allowed Report")
        self.page.return_value = True
        self.assertTrue(self.m._allowed(Record(action_type="Open Report", report="Allowed Report")))
        self.assertTrue(self.m._allowed(Record(action_type="Open Page", page="allowed-page")))

    def test_invalid_destination_does_not_remove_metric_or_select_stale_reference(self):
        metric = Record(value=9, click_action="Open Report", report="Restricted", doctype_name="Task")
        self.m._metric_destination(metric)
        self.assertEqual((metric.value, metric.click_action, metric.click_reference), (9, "No Action", None))
        metric["click_action"] = "Open Filtered List"
        self.m._metric_destination(metric)
        self.assertEqual((metric.value, metric.click_reference), (9, "Task"))
        metric["unavailable"] = True
        self.m._metric_destination(metric)
        self.assertEqual(metric.click_action, "No Action")

    def test_workspace_exact_name_precedes_slug_and_ambiguous_slug_fails(self):
        self.f.get_all.return_value = [
            Record(name="A B", label="First"), Record(name="A-B", label="Second"),
            Record(name="Unique Name", label="Other"),
        ]
        self.assertEqual(self.m._resolve_workspace("A-B"), "A-B")
        self.assertEqual(self.m._resolve_workspace("Second"), "A-B")
        self.assertEqual(self.m._resolve_workspace("unique-name"), "Unique Name")
        self.assertIsNone(self.m._resolve_workspace("a_b"))

    def test_action_reference_follows_selected_action_type(self):
        class Row(Record):
            def as_dict(self):
                return Record(self)
        row = Row(action_type="Open Page", document_type="Task", report="Old Report",
                  page="allowed-page", workspace="Old Workspace")
        self.page.return_value = True
        self.assertTrue(self.m._allowed(row))
        self.assertEqual(self.m._action(row).reference, "allowed-page")

    def test_missing_doctype_is_ignored_before_permission_lookup(self):
        self.f.db.exists.return_value = False
        self.assertFalse(self.m._allowed(Record(action_type="Open List", document_type="Missing")))
        self.f.has_permission.assert_not_called()
