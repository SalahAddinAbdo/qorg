import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import sys


class Row(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class WorkflowIntakeTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.exists.return_value = True
        self.doc = Mock(document_type="Funding Agreement", workflow_state_field="status")
        self.doc.states = [Row(state="Draft", doc_status=0, allow_edit="Projects Manager"),
                           Row(state="Under Review", doc_status=0, allow_edit="Projects Manager"),
                           Row(state="Active", doc_status=1, allow_edit="Accounts Manager")]
        self.doc.transitions = [
            Row(state="Draft", action="Submit for Review", next_state="Under Review",
                allowed="Projects Manager", allow_self_approval=0,
                custom_responsibility_routing="Keep Current Responsible"),
            Row(state="Under Review", action="Activate", next_state="Active",
                allowed="Accounts Manager", allow_self_approval=0),
        ]
        self.frappe = SimpleNamespace(db=self.db, get_doc=Mock(return_value=self.doc), clear_cache=Mock())
        path = Path(__file__).resolve().parents[1] / "qorg/workflow/intake_repair.py"
        spec = importlib.util.spec_from_file_location("test_intake_repair_module", path)
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"frappe": self.frappe}):
            spec.loader.exec_module(self.module)
        self.states = [("Draft", 0, "Projects Manager"), ("Under Review", 0, "Projects Manager"),
                       ("Active", 1, "Accounts Manager")]
        self.routes = [("Draft", "Submit for Review", "Under Review", "Projects Manager", ""),
                       ("Under Review", "Activate", "Active", "Accounts Manager", "")]
        self.intake = {("Draft", "Submit for Review", "Under Review")}

    def repair(self):
        return self.module.repair_template("Funding Agreement Approval", "Funding Agreement",
                                           "status", self.states, self.routes, self.intake)

    def test_only_intake_and_idempotency(self):
        self.assertTrue(self.repair())
        self.assertEqual(self.doc.transitions[0].allow_self_approval, 1)
        self.assertEqual(self.doc.transitions[1].allow_self_approval, 0)
        self.assertEqual(self.doc.transitions[0].custom_responsibility_routing, "Keep Current Responsible")
        self.doc.save.assert_called_once_with(ignore_permissions=True)
        self.frappe.clear_cache.assert_called_once_with(doctype="Funding Agreement")
        self.assertFalse(self.repair())
        self.assertEqual(self.doc.save.call_count, 1)

    def test_custom_condition_preserved(self):
        self.doc.transitions[0].condition = "doc.amount > 0"
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_custom_role_preserved(self):
        self.doc.transitions[1].allowed = "System Manager"
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_custom_signature_preserved(self):
        self.doc.transitions[0].custom_apply_employee_signature = 1
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_never_allow_submit_docstatus_as_intake(self):
        self.intake.add(("Under Review", "Activate", "Active"))
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_missing_template(self):
        self.db.exists.return_value = False
        self.assertFalse(self.repair())
        self.frappe.get_doc.assert_not_called()

    def test_custom_state_effect_preserved(self):
        self.doc.states[0].update_field = "another_field"
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_other_approval_policy_preserved(self):
        self.doc.transitions[1].allow_self_approval = 1
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_incomplete_historical_routing_preserved(self):
        self.doc.transitions[0].custom_responsibility_routing = "Select Next User"
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()
        self.assertEqual(self.doc.transitions[0].allow_self_approval, 0)

    def test_complete_routing_is_preserved_during_intake_repair(self):
        row = self.doc.transitions[0]
        row.custom_responsibility_routing = "Select Next User"
        row.custom_target_role = "Projects Manager"
        row.custom_workflow_prompt = "Select Next User"
        self.assertTrue(self.repair())
        self.assertEqual(row.custom_target_role, "Projects Manager")
        self.assertEqual(row.custom_workflow_prompt, "Select Next User")

    def test_missing_prompt_on_non_intake_transition_preserved(self):
        row = self.doc.transitions[1]
        row.custom_responsibility_routing = "Select Next User"
        row.custom_target_role = "Accounts Manager"
        self.assertFalse(self.repair())
        self.doc.save.assert_not_called()

    def test_patch_runs_after_fixtures_not_pre_sync(self):
        root = Path(__file__).resolve().parents[1]
        patch_name = "qorg.qorg.patches.v6_16.repair_workflow_intake_transitions"
        self.assertNotIn(patch_name, (root / "patches.txt").read_text())
        spec = importlib.util.spec_from_file_location("test_install_after_migrate", root / "qorg/install.py")
        module = importlib.util.module_from_spec(spec)
        run_single = Mock()
        with patch.dict(sys.modules, {"frappe": self.frappe,
                "frappe.modules.patch_handler": SimpleNamespace(run_single=run_single)}):
            spec.loader.exec_module(module)
            module.ensure_workflow_admin_role = Mock()
            module.provision_active_workflows = Mock()
            module.after_migrate()
        run_single.assert_called_once_with(patchmodule=patch_name)

    def test_missing_routing_masters_restored_only_for_exact_default(self):
        row = self.doc.transitions[0]
        row.custom_responsibility_routing = "Select Next User"
        self.frappe.get_meta = Mock()
        self.frappe.get_meta.return_value.has_field.return_value = True
        self.assertTrue(self.module.repair_template(
            "Funding Agreement Approval", "Funding Agreement", "status",
            self.states, self.routes, self.intake, default_prompt="Select Next User"))
        self.assertEqual(row.custom_target_role, "Projects Manager")
        self.assertEqual(row.custom_workflow_prompt, "Select Next User")
        self.assertEqual(self.doc.transitions[1].allow_self_approval, 0)

    def test_incomplete_custom_role_not_overwritten(self):
        row = self.doc.transitions[0]
        row.custom_responsibility_routing = "Select Next User"
        row.custom_target_role = "System Manager"
        self.assertFalse(self.module.repair_template(
            "Funding Agreement Approval", "Funding Agreement", "status",
            self.states, self.routes, self.intake, default_prompt="Select Next User"))
        self.doc.save.assert_not_called()
