"""Stage 10 regression tests. Fake Frappe does not prove database/UI behavior."""
from datetime import date
from unittest.mock import Mock
from pathlib import Path
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc
from qorg.tests.test_qorg143_remediation import load, Record, APP

HELPER="qorg.qorg.enterprise_foundation.report_security"


class ReportTests(Base):
    def setUp(self):
        super().setUp()
        self.f._dict=Record
        self.f.has_permission=Mock(return_value=True)
        self.f.get_list=Mock(side_effect=lambda dt,**kw:["C1"] if dt=="Company" else ["R1"])
        self.f.db.sql.return_value=[]
        self.scope=load(HELPER,"enterprise_foundation/report_security.py")

    def report(self,name):
        return load("qorg.qorg.report."+name+"."+name,f"report/{name}/{name}.py")

    def test_company_scope_rejects_foreign_company(self):
        with self.assertRaises(Denied):
            self.scope.company_parent_condition("Stock Entry","se",{},{"company":"C2"})

    def test_company_scope_preserves_record_selection(self):
        values={}
        sql=self.scope.company_parent_condition("Stock Entry","se",values,{"company":"C1"},{"warehouse":"W1"})
        self.assertIn("se.name in",sql)
        self.assertEqual(self.f.get_list.call_args.kwargs["filters"],{"company":["in",["C1"]],"warehouse":"W1"})

    def test_activity_material_scope_precedes_group(self):
        self.report("activity_material_usage").execute({"company":"C1"})
        sql,params=self.f.db.sql.call_args.args
        self.assertLess(sql.index("se.name in"),sql.lower().index("group by"))
        self.assertEqual(params["qorg_readable_se"],("R1",))

    def test_stock_register_denies_foreign_company(self):
        with self.assertRaises(Denied):
            self.report("stock_funding_status").execute({"company":"C2"})
        self.f.db.sql.assert_not_called()

    def test_movement_asset_scope_is_separate(self):
        self.f.has_permission.side_effect=lambda dt,*a,**kw:dt!="Asset Movement"
        self.report("movement_audit").execute({"company":"C1"})
        sql,params=self.f.db.sql.call_args.args
        self.assertIn("am.docstatus=1 and 1=0",sql)
        self.assertIn("se.name in",sql)

    def test_asset_repair_left_join_excludes_unreadable_repairs(self):
        self.f.has_permission.side_effect=lambda dt,*a,**kw:dt!="Asset Repair"
        self.report("asset_maintenance_status").execute({"company":"C1"})
        sql,params=self.f.db.sql.call_args.args
        self.assertIn("ar.docstatus<2 and 1=0 where",sql)

    def test_accrual_active_model_and_flat_distribution(self):
        self.report("service_and_allowance_accrual_register").execute({"company":"C1","project":"P1"})
        sql,params=self.f.db.sql.call_args.args
        self.assertIn("FROM",sql.upper())
        self.assertIn("tabService Allowance Accrual",sql)
        self.assertNotIn("tabService and Allowance Accrual",sql)
        self.assertIn("d.parent=a.name and d.source_row=l.name",sql)
        self.assertIn("l.parenttype='Service Allowance Accrual'",sql)

    def test_accrual_mixed_currency_has_no_combined_totals(self):
        self.f.db.sql.return_value=[Record(currency="USD",net_payable=10,operational_status="Posted"),Record(currency="YER",net_payable=20,operational_status="Posted")]
        result=self.report("site_rent_register").execute({"company":"C1"})
        self.assertIsNone(result[3])
        self.assertEqual(len(result[4]),1)

    def test_shared_register_nonempty_rows_support_summaries(self):
        self.f.get_list.side_effect=lambda dt,**kw:["C1"] if dt=="Company" else [Record(name="RUN",allocation_category="Direct",run_status="Posted",run_type="Actual",unallocated_amount=5)]
        self.f.get_all.return_value=[Record(project="P1",allocated_amount=10,eligibility_status="Eligible")]
        result=self.report("shared_cost_allocation_register").execute({"company":"C1"})
        self.assertEqual(result[1][0].run,"RUN")
        self.assertEqual(result[4][0]["value"],10)
        self.assertEqual(self.f.get_all.call_args.kwargs["filters"]["parenttype"],"Shared Cost Allocation Run")

    def test_direct_participation_report_uses_native_list(self):
        self.f.get_list.side_effect=None
        self.f.get_list.return_value=[]
        self.f.get_meta.return_value=Mock(has_field=lambda f:True)
        self.report("active_engagements").execute({"status":"Active"})
        self.f.get_all.assert_not_called()
        self.assertEqual(self.f.get_list.call_args.args[0],"Participation Engagement")
        self.assertEqual(self.f.get_list.call_args.kwargs["limit_page_length"],0)

    def test_contract_child_filter_cannot_override_parent(self):
        self.f.get_all.return_value=[]
        self.report("milestone_payments").execute({"parenttype":"Other","parentfield":"Other"})
        where=self.f.get_all.call_args.kwargs["filters"]
        self.assertEqual(where["parenttype"],"Contract")
        self.assertEqual(where["parentfield"],"qorg_milestones")
        self.assertEqual(where["parent"],["in",("R1",)])

    def test_grant_cash_forecast_dates_and_nonempty_summary(self):
        self.f.get_list.side_effect=None
        self.f.get_list.return_value=[Record(name="FA",project="P1",donor="D1",agreement_currency="USD")]
        self.f.get_all.return_value=[Record(due_date=date(2026,1,10),amount=100,received_amount=30)]
        result=self.report("grant_cash_forecast").execute({"to_date":"2026-01-31"})
        self.assertEqual(result[1][0].outstanding,70)
        self.assertEqual(result[4][-1]["value"],70)

    def test_grant_chart_does_not_add_unlike_currencies(self):
        m=self.report("grant_cash_forecast")
        self.assertIsNone(m._chart([Record(currency="USD",outstanding=1),Record(currency="YER",outstanding=1000)]))

    def test_base_currency_totals_separate(self):
        m=self.report("funding_agreement_overview")
        rows=[Record(agreement_currency="USD",agreement_amount=50,base_currency="USD",base_amount=50),Record(agreement_currency="USD",agreement_amount=100,base_currency="YER",base_amount=50000)]
        result=m._summaries(rows)
        self.assertEqual([x["value"] for x in result if x.get("currency")=="YER"],[50000])

    def test_payroll_aggregate_default_is_not_detail(self):
        m=self.report("payroll_workforce_distribution_analysis")
        m.assert_report_access=Mock(return_value={"aggregate_only":True})
        m.get_salary_slips=Mock(return_value=[])
        m.execute({"company":"C1","from_date":"2026-01-01","to_date":"2026-01-31"})
        self.assertEqual(m.get_salary_slips.call_args.args[0].view_mode,"Project Summary")

    def test_payroll_aggregate_rejects_employee_filter(self):
        m=self.report("payroll_workforce_distribution_analysis")
        m.assert_report_access=Mock(return_value={"aggregate_only":True})
        with self.assertRaises(Denied):m.execute({"company":"C1","from_date":"2026-01-01","to_date":"2026-01-31","employee":["E1"]})

    def test_payroll_invalid_view_rejected(self):
        m=self.report("payroll_workforce_distribution_analysis")
        with self.assertRaises(Denied):m.execute({"view_mode":"unknown"})

    def test_payroll_run_names_uses_role_and_company(self):
        m=load("qorg.qorg.payroll_workforce_allocation.reporting","payroll_workforce_allocation/reporting.py")
        m.assert_report_access=Mock(return_value={})
        self.assertEqual(m.run_names({"company":"C1"}),["R1"])
        m.assert_report_access.assert_called_once()
        self.assertEqual(self.f.get_list.call_args.kwargs["filters"]["company"],"C1")

    def test_clearance_report_does_not_expose_unselected_fields(self):
        self.u.date_diff=lambda *a:0
        self.f.get_meta.return_value=Mock(has_field=lambda f:True)
        self.f.get_list.side_effect=None
        self.f.get_list.return_value=[Record(name="SEP",employee="E1",employee_name="Test",custom_total_outstanding_amount=150,custom_user_id="other@example.test",custom_overall_clearance_status="Completed")]
        result=self.report("employee_clearance_status").execute({"view":"Executive"})
        self.assertNotIn("custom_total_outstanding_amount",result[1][0])
        self.assertNotIn("custom_user_id",result[1][0])
        self.assertEqual(result[1][0]["name"],"SEP")

    def test_training_department_filter_applied_after_lookup(self):
        self.f.get_list.side_effect=lambda dt,**kw: [Record(name="TE",event_name="Event",company="C1")] if dt=="Training Event" else []
        self.f.get_all.return_value=[Record(employee="E1",qorg_attendance_percentage=90)]
        self.f.db.get_value.return_value=Record(employee_name="Employee",department="D1")
        result=self.report("training_overview")._rows(Record(department="D1"),"Summary")
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["department"],"D1")

    def test_training_result_without_read_permission_not_returned(self):
        self.f.has_permission.side_effect=lambda dt,*a,**kw:dt!="Training Result"
        self.f.get_list.side_effect=lambda dt,**kw: [Record(name="TE")] if dt=="Training Event" else []
        self.f.get_all.return_value=[Record(employee="E1")]
        self.f.db.get_value.return_value=Record(employee_name="Employee",department="D1")
        result=self.report("training_overview")._rows(Record(),"Summary")
        self.assertEqual(result[0]["result"],"Not Available")
        self.assertFalse(any(call.args[0]=="Training Result" for call in self.f.get_list.call_args_list))

    def test_training_result_record_scope_blocks_child_scores(self):
        self.f.get_list.side_effect = lambda dt, **kw: [Record(name="TE")] if dt == "Training Event" else ["DENIED"] if dt == "Training Result" else []
        self.f.has_permission.side_effect = lambda dt, *a, **kw: kw.get("doc") != "DENIED"
        self.f.get_all.return_value = [Record(employee="E1")]
        self.f.db.get_value.return_value = Record(employee_name="Employee", department="D1")
        m = self.report("training_overview")
        rows = m._rows(Record(), "Summary")
        self.assertEqual(rows[0]["result"], "Not Available")
        self.assertFalse(any(call.args[0] == "Training Result Employee" for call in self.f.get_all.call_args_list))
        self.assertFalse(any(item["label"] == "Average Score" for item in m._summary(rows)))

    def test_training_average_uses_zero_not_missing_score(self):
        m = self.report("training_overview")
        rows = [dict(result="Pending", follow_up_status="", final_score=None), dict(result="Failed", follow_up_status="", final_score=0), dict(result="Passed", follow_up_status="", final_score=80)]
        self.assertEqual(next(x["value"] for x in m._summary(rows) if x["label"] == "Average Score"), 40)

    def test_grant_forecast_does_not_read_children_of_denied_parent(self):
        self.f.get_list.side_effect = None
        self.f.get_list.return_value = [Record(name="FA")]
        self.f.has_permission.side_effect = lambda *a, **kw: kw.get("doc") != "FA"
        self.assertEqual(self.report("grant_cash_forecast").execute({})[1], [])
        self.f.get_all.assert_not_called()

    def test_release_probe_not_whitelisted(self):
        import ast
        p=APP/"enterprise_foundation/release_acceptance.py"
        tree=ast.parse(p.read_text())
        self.assertTrue(all(not node.decorator_list for node in tree.body if isinstance(node,ast.FunctionDef)))


class MigrationTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.cost_distribution.service_allowance_migration","cost_distribution/service_allowance_migration.py")
        self.f.db.exists.return_value=False

    def test_new_documents_after_copy_do_not_break_parity(self):
        self.f.get_all.side_effect=lambda dt,**kw: {
            self.m.OLD_MAIN:[Record(name="A1",company="C1",creation="old")],
            self.m.NEW_MAIN:[Record(name="A1",company="C1",creation="old"),Record(name="A2",company="C1",creation="new")],
            self.m.OLD_LINE:[Record(name="L1",parent="A1",creation="old")],
            self.m.NEW_LINE:[Record(name="L1",parent="A1",creation="old"),Record(name="L2",parent="A2",creation="new")]
        }[dt]
        self.assertEqual(self.m._coverage_errors(),[])
        self.m._validate_parity()

    def test_same_count_wrong_record_is_not_parity(self):
        self.f.get_all.side_effect=lambda dt,**kw: {
            self.m.OLD_MAIN:[Record(name="A1",company="C1",creation="old")],
            self.m.NEW_MAIN:[Record(name="A2",company="C1",creation="old")],
            self.m.OLD_LINE:[],self.m.NEW_LINE:[]
        }[dt]
        with self.assertRaises(Denied):self.m._validate_parity()

    def test_nested_legacy_distribution_uses_active_parent(self):
        self.f.db.get_value.return_value=Record(parent="A1",idx=2)
        result=self.m._distribution_target(Record(name="D1",parent="L1",parenttype=self.m.OLD_LINE))
        self.assertEqual(result["parent"],"A1")
        self.assertEqual(result["source_row"],"L1")
        self.assertEqual(result["parentfield"],"cost_distributions")

    def test_distribution_with_wrong_parent_is_denied(self):
        self.f.db.get_value.return_value=Record(parent="A2",idx=2)
        with self.assertRaises(Denied):
            self.m._distribution_target(Record(name="D1",parent="A1",parenttype=self.m.OLD_MAIN,source_row="L1"))


class AttendanceTests(Base):
    def setUp(self):
        super().setUp()
        from qorg.tests.test_qorg143_security_remediation import mod
        import sys
        from unittest.mock import patch
        self.u.time_diff_in_seconds=lambda *a:0
        self.p2=patch.dict(sys.modules,{
          "qorg.qorg.attendance.settings":mod("qorg.qorg.attendance.settings",attendance_settings=Mock()),
          "qorg.qorg.attendance.services":mod("qorg.qorg.attendance.services",AttendancePolicyError=Exception,active_shift_readiness=Mock(),cooldown_seconds=Mock(),employee_for_user=Mock(),latest_logs=Mock(),recent_attendance_logs=Mock(),next_log_type=Mock())
        })
        self.p2.start();self.addCleanup(self.p2.stop)
        self.m=load("qorg.qorg.attendance.api","attendance/api.py")

    def test_foreign_request_id_never_returns_checkin(self):
        self.f.db.get_value.return_value=Record(name="CK1",employee="E2")
        with self.assertRaises(Denied):self.m._existing_checkin("E1","request")
        self.f.get_doc.assert_not_called()

    def test_own_retry_returns_original_checkin(self):
        self.f.db.get_value.return_value=Record(name="CK1",employee="E1")
        self.f.get_doc.return_value.as_dict.return_value={"name":"CK1"}
        self.assertEqual(self.m._existing_checkin("E1","request")["checkin"]["name"],"CK1")

    def test_missing_id_not_duplicate(self):
        self.f.db.get_value.return_value=None
        self.assertIsNone(self.m._existing_checkin("E1","request"))
