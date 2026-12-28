"""Exercise transaction callbacks and the persisted snapshot worker without a bench."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import fake_frappe, load
from qorg.tests.test_qorg143_finance_remediation import Row, mod

P = "qorg.qorg.finance_period_control."


class BudgetRefreshTests(unittest.TestCase):
    def setUp(self):
        self.fr, self.utils = fake_frappe()
        self.fr.flags = Row(in_migrate=False,in_install=False,in_patch=False)
        self.fr.local = SimpleNamespace()
        self.fr.get_meta = Mock(return_value=Row(has_field=lambda f:True))
        self.fr.enqueue = Mock()
        self.fr.get_all = Mock(return_value=[])
        self.fr.get_doc = Mock()
        self.fr.get_cached_value = Mock(return_value="USD")
        self.fr.publish_realtime = Mock()
        self.fr.log_error = Mock()
        self.fr.logger = Mock()
        self.callbacks = {k:[] for k in ("before_commit","after_commit","after_rollback")}
        for key, funcs in self.callbacks.items():
            setattr(self.fr.db,key,SimpleNamespace(add=funcs.append))
        ctx=patch.dict(sys.modules, {"frappe":self.fr,"frappe.utils":self.utils})
        ctx.start();self.addCleanup(ctx.stop)
        self.m=load(P+"budget_refresh","finance_period_control/budget_refresh.py")
        self.fr.db.get_value.side_effect=lambda dt,name,fields,**kw: Row(name=name,is_group=name=="G")

    def test_transaction_batches_old_and_new_once_and_only_enqueues_after_commit(self):
        self.m.mark_lines({"B","A","G"})
        self.m.mark_lines({"A","C"})
        self.fr.db.set_value.assert_not_called()
        self.fr.enqueue.assert_not_called()
        self.assertEqual(len(self.callbacks["before_commit"]),1)
        self.callbacks["before_commit"][0]()
        self.assertEqual([x.args[1] for x in self.fr.db.set_value.call_args_list],["A","B","C"])
        self.fr.enqueue.assert_not_called()
        self.callbacks["after_commit"][0]()
        self.assertEqual([x.kwargs["budget_line"] for x in self.fr.enqueue.call_args_list],["A","B","C"])
        self.assertIsNone(getattr(self.fr.local,self.m._PENDING_KEY))
        self.assertEqual([x.args[2]["position_refresh_token"] for x in self.fr.db.set_value.call_args_list],
                         [x.kwargs["revision"] for x in self.fr.enqueue.call_args_list])

    def test_outdated_job_cannot_overwrite_a_newer_generation(self):
        self.fr.db.get_value.side_effect=None
        self.fr.db.get_value.return_value=Row(is_group=0,position_refresh_status="Pending",
                                             position_refresh_token="new")
        self.m.refresh_line("A",revision="old")
        self.fr.get_doc.assert_not_called()
        self.fr.db.set_value.assert_not_called()

    def test_rollback_neither_writes_nor_dispatches(self):
        self.m.mark_lines({"A"})
        self.callbacks["after_rollback"][0]()
        self.fr.db.set_value.assert_not_called()
        self.fr.enqueue.assert_not_called()
        self.assertIsNone(getattr(self.fr.local,self.m._PENDING_KEY))

    def test_invalidate_old_and_new_dimension_including_child_distribution(self):
        prior=Row(budget_line="OLD",get_all_children=lambda:[Row(budget_line="SPLIT-OLD")])
        doc=Row(doctype="Expense Claim",budget_line="NEW",get_all_children=lambda:[Row(budget_line="SPLIT-NEW")],
                get_doc_before_save=lambda:prior)
        self.m.mark_lines=Mock()
        self.m.refresh_from_source(doc,"on_update")
        self.m.mark_lines.assert_called_once_with({"OLD","NEW","SPLIT-OLD","SPLIT-NEW"})

    def test_native_bulk_cancel_uses_voucher_gl_including_cancelled(self):
        self.fr.get_all.return_value=["A"]
        self.m.mark_lines=Mock()
        doc=Row(doctype="Purchase Invoice",name="PI",meta=Row(is_submittable=1))
        self.m.refresh_from_voucher(doc,"on_cancel")
        filters=self.fr.get_all.call_args.kwargs["filters"]
        self.assertNotIn("is_cancelled",filters)
        self.assertEqual(filters["voucher_no"],"PI")
        self.m.mark_lines.assert_called_once_with(["A"])

    def test_worker_persists_snapshot_with_control_disabled_and_clears_old_period(self):
        self.fr.db.get_value.side_effect=lambda dt,name,fields,**kw: (
            Row(position_refresh_status="Pending",is_group=0) if dt=="Budget Line" else "C")
        self.fr.get_doc.return_value=Row(name="A",project="P")
        calculate=Mock(return_value={"posted_actual":30,"expected_additional":50,"calculated_on":"now"})
        projection=Mock()
        with patch.dict(sys.modules,{
            P+"budget_position":mod("position",calculate_leaf_position=calculate,
                    POSITION_FIELDS={"posted_actual":"position_posted_actual","expected_additional":"position_expected_additional"}),
            P+"projection":mod("projection",calculate_budget_line_projection=projection),
            P+"service":mod("service",get_control_policy=lambda *a:"Disabled"),
        }):
            self.m.refresh_line("A")
        snapshot=self.fr.db.set_value.call_args_list[0].args[2]
        self.assertEqual(snapshot["position_posted_actual"],30)
        self.assertEqual(snapshot["position_expected_additional"],50)
        self.assertEqual(snapshot["position_refresh_status"],"Current")
        self.assertEqual(self.fr.db.set_value.call_args_list[1].args[2]["projection_status"],"Not Calculated")
        cleared = self.fr.db.set_value.call_args_list[1].args[2]
        for field in ("projected_budget","projected_actual","projected_commitment","projected_available","projected_utilization"):
            self.assertEqual(cleared[field], 0)
        self.assertIsNone(cleared["projected_budget_period"])
        self.assertIsNone(cleared["projection_as_of"])
        projection.assert_not_called()
        self.fr.publish_realtime.assert_called_once()

    def test_worker_preserves_last_values_and_marks_error_if_calculation_fails(self):
        self.fr.db.get_value.side_effect=lambda dt,name,fields,**kw: (
            Row(position_refresh_status="Pending",is_group=0) if dt=="Budget Line" else "C")
        self.fr.get_doc.return_value=Row(name="A",project="P")
        with patch.dict(sys.modules,{
            P+"budget_position":mod("position",calculate_leaf_position=Mock(side_effect=ValueError("bad")),
                POSITION_FIELDS={}),
            P+"projection":mod("projection",calculate_budget_line_projection=Mock()),
            P+"service":mod("service",get_control_policy=Mock()),
        }):
            self.m.refresh_line("A")
        self.fr.db.rollback.assert_called_once_with(save_point="budget_position_refresh")
        self.assertEqual(self.fr.db.set_value.call_args.args[2]["position_refresh_status"],"Error")
        self.fr.log_error.assert_called_once()

    def test_project_summary_uses_stored_budget_position_not_raw_gl_totals(self):
        self.fr._ = lambda s:s
        self.fr.whitelist = lambda **kw: lambda fn:fn
        self.fr.validate_and_sanitize_search_inputs = lambda fn: fn
        self.fr.db.get_value.side_effect=None
        self.fr.db.get_value.return_value="C"
        self.fr.db.count.return_value=1
        self.fr.get_doc.return_value=Row(has_permission=lambda p:True)
        fields={"approved_budget":"position_approved_budget","posted_actual":"position_posted_actual",
                "open_commitment":"position_open_commitment","expected_additional":"position_expected_additional"}
        self.fr.get_list=Mock(return_value=[Row(name="A",position_refresh_status="Current",
            position_approved_budget=100,position_posted_actual=30,position_open_commitment=20,
            position_expected_additional=35)])
        raw=Mock(return_value=999)
        calc=Mock()
        with patch.dict(sys.modules,{
            "qorg.qorg.finance_budget_grants.actuals":mod("actual",get_posted_actual=raw),
            "qorg.qorg.finance_budget_grants.commitments":mod("ledger",commitment_snapshot=Mock(return_value={})),
            P+"budget_position":mod("position",POSITION_FIELDS=fields,calculate_leaf_position=calc),
        }):
            m=load("qorg.qorg.project_management.insights_api","project_management/insights_api.py")
            m._require_project_read=Mock()
            m._can_read=lambda dt:dt=="Budget Line"
            data=m.get_project_finance_summary("P")
        self.assertEqual(data["kpis"]["posted_actual"],30)
        self.assertEqual(data["kpis"]["available_balance"],35)
        self.assertEqual(data["currency"],"USD")
        self.assertFalse(data["position_partial"])
        calc.assert_not_called()
        raw.assert_not_called()
