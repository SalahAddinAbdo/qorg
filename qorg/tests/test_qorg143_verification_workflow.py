"""Regression coverage for inventory workflow handoffs (mocked Frappe)."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied
from qorg.tests.test_qorg143_remediation import Record, load


class VerificationWorkflowTests(Base):
    def setUp(self):
        super().setUp()
        self.service = load("qorg.qorg.inventory_asset_custody.verification_service",
                            "inventory_asset_custody/verification_service.py")
        self.doc = Doc(docstatus=0, workflow_state="Draft", snapshot_locked=0,
                       snapshot_digest=None, items=[], company="C")
        self.doc.flags = Record()
        self.doc.get_doc_before_save = Mock(return_value=Record(workflow_state="Draft", snapshot_locked=0))

    def lock_snapshot(self, confirmed=0, resolution=None):
        self.doc.items = [Doc(record_type="Stock Item", item_code="ITEM", book_warehouse="WH",
                              book_qty=5, counted_qty=0, valuation_rate=2, idx=1,
                              count_confirmed=confirmed, resolution_status=resolution)]
        self.doc.snapshot_locked = 1
        self.doc.snapshot_digest = self.service.snapshot_hash(self.doc)
        self.doc.get_doc_before_save.return_value = Record(workflow_state="Counting",
            snapshot_locked=1, snapshot_digest=self.doc.snapshot_digest)

    def test_draft_without_snapshot_can_save(self):
        self.service.validate_verification(self.doc)
        self.assertEqual(self.doc.approval_status, "Draft")

    def test_start_counting_without_snapshot_rejected(self):
        self.doc.workflow_state = "Counting"
        with self.assertRaisesRegex(Denied, "Load and lock"):
            self.service.validate_verification(self.doc)

    def test_pending_approval_without_snapshot_rejected(self):
        self.doc.workflow_state = "Pending Approval"
        with self.assertRaisesRegex(Denied, "Load and lock"):
            self.service.validate_verification(self.doc)

    def test_counting_with_valid_unconfirmed_snapshot_allowed(self):
        self.lock_snapshot()
        self.doc.get_doc_before_save.return_value["workflow_state"] = "Draft"
        self.doc.workflow_state = "Counting"
        self.service.validate_verification(self.doc)
        self.assertEqual(self.doc.approval_status, "Counting")

    def test_unconfirmed_count_cannot_advance(self):
        self.lock_snapshot()
        self.doc.workflow_state = "Pending Approval"
        with self.assertRaisesRegex(Denied, "Confirm every"):
            self.service.validate_verification(self.doc)

    def test_required_recount_cannot_advance(self):
        self.lock_snapshot(1, "Recount Required")
        self.doc.workflow_state = "Pending Approval"
        with self.assertRaisesRegex(Denied, "Complete required recount"):
            self.service.validate_verification(self.doc)

    def test_confirmed_zero_can_advance(self):
        self.lock_snapshot(1)
        self.doc.workflow_state = "Pending Approval"
        self.service.validate_verification(self.doc)
        self.assertEqual(self.doc.approval_status, "Pending Approval")
        self.assertEqual(self.doc.variance_status, "Variance Found")
        self.service.require_complete_counts(self.doc)

    def test_final_guard_rejects_tampered_snapshot(self):
        self.lock_snapshot(1)
        self.doc["items"][0].book_qty = 7
        with self.assertRaisesRegex(Denied, "immutable"):
            self.service.require_complete_counts(self.doc)

    def test_legacy_pending_record_can_be_repaired_but_not_approved(self):
        self.doc.workflow_state = "Pending Approval"
        self.doc.get_doc_before_save.return_value["workflow_state"] = "Pending Approval"
        self.service.validate_verification(self.doc)
        with self.assertRaises(Denied):
            self.service.require_complete_counts(self.doc)
        self.doc.workflow_state = "Approved"
        with self.assertRaises(Denied):
            self.service.validate_verification(self.doc)


class VerificationProvisioningTests(Base):
    def test_only_original_conditions_changed_and_repair_is_idempotent(self):
        m = load("qorg.qorg.inventory_asset_custody.workflows", "inventory_asset_custody/workflows.py")
        original = Doc(state="Draft", action="Start Counting", next_state="Counting", condition="",
                       custom_responsibility_routing="Select Next User")
        custom = Doc(state="Counting", action="Submit for Approval", next_state="Pending Approval",
                     condition="doc.company == 'C'")
        approve = Doc(state="Pending Approval", action="Approve", next_state="Approved",
                      condition="doc.snapshot_locked == 1")
        workflow = Doc(document_type="Physical Verification", workflow_state_field="workflow_state",
                       transitions=[original, custom, approve])
        self.assertTrue(m.repair_verification_conditions(workflow))
        self.assertEqual(original.condition, "doc.snapshot_locked == 1")
        self.assertEqual(original.custom_responsibility_routing, "Select Next User")
        self.assertEqual(custom.condition, "doc.company == 'C'")
        self.assertEqual(approve.condition, m.COUNT_READY)
        self.assertFalse(m.repair_verification_conditions(workflow))


    def test_upgrade_updates_only_known_child_fields_without_parent_save(self):
        m = load("qorg.qorg.inventory_asset_custody.workflows", "inventory_asset_custody/workflows.py")
        row = Doc(name="ROW1", state="Draft", action="Start Counting", next_state="Counting",
                  condition="", custom_responsibility_routing="Select Next User")
        custom = Doc(name="ROW2", state="Counting", action="Submit for Approval", next_state="Pending Approval",
                     condition="doc.company == 'C'", custom_responsibility_routing="Select Next User")
        workflow = Doc(name="Verification Approval", document_type="Physical Verification",
                       workflow_state_field="workflow_state", transitions=[row, custom])
        workflow.save = Mock()
        self.f.get_meta.return_value.has_field.return_value = True
        self.f.clear_document_cache = Mock()
        self.f.clear_cache = Mock()
        self.assertTrue(m.persist_verification_repairs(workflow))
        self.f.db.set_value.assert_called_once_with("Workflow Transition", "ROW1", {
            "condition": "doc.snapshot_locked == 1", "custom_target_role": "Stock User",
            "custom_workflow_prompt": m.SELECT_NEXT_USER_PROMPT}, update_modified=False)
        workflow.save.assert_not_called()
        self.f.clear_document_cache.assert_called_once_with("Workflow", "Verification Approval")
