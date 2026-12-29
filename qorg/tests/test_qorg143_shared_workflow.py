"""Regression checks for optional allocation approvals and native recruitment links."""
import sys
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod


class AllocationWorkflowTests(Base):
    name = "Shared Cost Run Approval"
    doctype = "Shared Cost Allocation Run"
    states = [("Draft", "Warning", 0, "User"), ("Approved", "Success", 1, "Manager")]
    transitions = [("Submit", "Draft", "Approved", "Manager")]

    def setUp(self):
        super().setUp()
        with patch.dict(sys.modules, {"qorg.qorg.enterprise_foundation.custom_fields":
                                      mod("fields", create_custom_fields=Mock())}):
            self.m = load("qorg.qorg.shared_cost_allocation.provisioning", "shared_cost_allocation/provisioning.py")
        self.f.clear_cache = Mock()
        self.f.new_doc = Mock()

    def install(self):
        self.m._workflow(self.name, self.doctype, self.states, self.transitions)

    def test_fresh_template_is_optional(self):
        self.f.db.exists.return_value = False
        doc = self.f.new_doc.return_value
        self.install()
        self.assertEqual(doc.is_active, 0)
        self.assertEqual(doc.workflow_state_field, "workflow_state")
        doc.insert.assert_called_once_with(ignore_permissions=True)

    def test_custom_active_workflow_is_preserved(self):
        self.f.db.exists.return_value = True
        self.install()
        self.f.get_doc.assert_not_called()
        self.f.new_doc.assert_not_called()
        self.f.db.set_value.assert_not_called()

    def test_migrate_legacy_without_overwriting_operational_state(self):
        rows = [Doc(state=s, doc_status=d, allow_edit="Existing Role") for s,d in
                [("Draft",0), ("Previewed",0), ("Posted",1), ("Reversed",2)]]
        transitions = [Doc(action=a, state=s, next_state=n) for a,s,n in
                       [("Preview","Draft","Previewed"), ("Submit","Previewed","Posted"),
                        ("Cancel","Posted","Reversed")]]
        workflow = Doc(document_type=self.doctype, workflow_state_field="run_status",
                       states=rows, transitions=transitions, is_active=1, save=Mock())
        self.f.get_doc.return_value = workflow
        self.f.db.exists.side_effect = lambda dt,*args: not isinstance(args[0],dict)
        self.f.get_all.return_value = [
            Doc(name="D",docstatus=0,run_status="Previewed"),
            Doc(name="S",docstatus=1,run_status="Journal Draft Created"),
            Doc(name="C",docstatus=2,run_status="Reversed"),
        ]
        self.install()
        self.assertEqual(workflow.workflow_state_field, "workflow_state")
        self.assertEqual(workflow.is_active, 1)
        self.assertEqual([r.state for r in rows], ["Draft","Previewed","Approved","Cancelled"])
        self.assertEqual([r.allow_edit for r in rows], ["Existing Role"]*4)
        self.assertEqual([c.args[1:] for c in self.f.db.set_value.call_args_list],
                         [("D","workflow_state","Previewed"),("S","workflow_state","Approved"),
                          ("C","workflow_state","Cancelled")])
        self.assertEqual(transitions[1].next_state, "Approved")


class CommencementNativeLinksTests(Base):
    def setUp(self):
        super().setUp()
        self.u.getdate = lambda value: value
        self.u.now_datetime = lambda: "2026-12-29"
        with patch.dict(sys.modules, {
            "frappe.model.document": mod("document", Document=Doc),
            "qorg.qorg.workflow.provisioning": mod("workflow", has_active_workflow=lambda dt:False),
        }):
            self.m = load("qorg.qorg.doctype.work_commencement_notice.work_commencement_notice",
                          "doctype/work_commencement_notice/work_commencement_notice.py")
        self.appt = Doc(job_offer="O",company="C",appointment_date="2026-01-01")
        self.offer = Doc(job_applicant="A",designation="Officer")
        self.f.get_doc.side_effect = lambda dt,*a,**k: self.appt if dt=="Appointment Letter" else self.offer

    def test_native_appointment_populates_commencement(self):
        doc = self.m.WorkCommencementNotice(appointment_letter="L")
        doc._load_source_context()
        self.assertEqual((doc.job_offer,doc.job_applicant,doc.company,doc.designation,
                          doc.expected_joining_date),("O","A","C","Officer","2026-01-01"))

    def test_conflicting_offer_link_is_rejected(self):
        doc = self.m.WorkCommencementNotice(appointment_letter="L",job_offer="Wrong")
        with self.assertRaises(Denied):
            doc._load_source_context()
