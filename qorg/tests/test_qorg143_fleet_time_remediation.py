"""Batch 8 branch tests with explicit mocked Frappe APIs; not live ERPNext tests."""
import json
from datetime import datetime,date,timedelta
from unittest.mock import Mock,patch
from qorg.tests.test_qorg143_security_remediation import Base,Doc,Denied,mod
from qorg.tests.test_qorg143_remediation import Record,load
import sys

M="qorg.qorg.employee_mobility"


class MobilityBase(Base):
    def setUp(self):
        super().setUp()
        self.f._dict=lambda *a,**k:Record(*a,**k)
        self.u.flt=lambda value, precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        self.u.get_datetime=lambda x:x if isinstance(x,datetime) else datetime.fromisoformat(x)
        self.u.getdate=lambda x:x.date() if isinstance(x,datetime) else x if isinstance(x,date) else datetime.fromisoformat(x).date()
        self.u.add_to_date=lambda dt,minutes=0,**kw:self.u.get_datetime(dt)+timedelta(minutes=minutes)
        self.u.add_days=lambda dt,days:self.u.getdate(dt)+timedelta(days=days)
        self.f.get_single=Mock(return_value=Record(inspection_required=1,allocation_buffer=30,require_valid_training=1,require_valid_fitness=1,default_fuel_uom="Litre"))
        self.f.get_cached_value=Mock(return_value="USD")


class InitialMobilityRoutingTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.routing = load(M + ".routing", "employee_mobility/routing.py")
        self.f.db.get_value.return_value = None
        from types import SimpleNamespace
        self.namespace = SimpleNamespace

    def strict_doc(self, doctype, **fields):
        # Unlike the previous Record mock, absent Frappe attributes raise.
        doc = self.namespace(doctype=doctype, **fields)
        doc.get = lambda field: getattr(doc, field, None)
        doc.is_new = Mock(return_value=True)
        doc.flags = self.namespace()
        doc.meta = self.namespace(has_field=lambda field: field == "custom_previous_responsible_user")
        return doc

    def test_vehicle_request_initial_assignment_with_no_employee_field(self):
        doc = self.strict_doc("Vehicle Request", requester="EMP-UAT")
        self.assertFalse(hasattr(doc, "employee"))
        self.f.db.get_value.side_effect = [None, "SUP", "supervisor@example.test", 1]
        self.routing.set_initial_responsibility(doc)
        self.assertEqual(doc.custom_current_responsible_user, "supervisor@example.test")
        self.assertIsNone(doc.custom_previous_responsible_user)
        self.assertTrue(doc.flags.qorg_allow_initial_responsible_user)
        self.f.db.get_value.assert_any_call("Employee", "EMP-UAT", "reports_to")

    def test_vehicle_request_uses_declared_requester_even_with_custom_employee_field(self):
        doc = self.strict_doc("Vehicle Request", requester="REQUESTER", employee="UNRELATED")
        with patch.object(self.routing, "resolve_supervisor", return_value="manager") as resolve:
            self.routing.set_initial_responsibility(doc)
            resolve.assert_called_once_with("REQUESTER")

    def test_employee_based_requests_do_not_require_requester_field(self):
        for doctype in ("Travel Request", "Employee Time Permission"):
            with self.subTest(doctype=doctype):
                doc = self.strict_doc(doctype, employee="EMP-1")
                with patch.object(self.routing, "resolve_supervisor", return_value="manager") as resolve:
                    self.routing.set_initial_responsibility(doc)
                    resolve.assert_called_once_with("EMP-1")
                    self.assertEqual(doc.custom_current_responsible_user, "manager")

    def test_select_next_user_draft_stays_with_authenticated_creator(self):
        for doctype, employee_field in (("Vehicle Request", "requester"), ("Travel Request", "employee")):
            with self.subTest(doctype=doctype):
                doc = self.strict_doc(doctype, **{employee_field: "EMP-1"},
                                      workflow_state="Draft", owner="spoofed")
                self.f.db.get_value.return_value = "Active Flow"
                self.f.get_doc.return_value = Record(workflow_state_field="workflow_state",
                    states=[Record(state="Draft", doc_status="0")],
                    transitions=[Record(state="Draft", custom_responsibility_routing="Select Next User")])
                with patch.object(self.routing, "resolve_supervisor") as resolve:
                    self.routing.set_initial_responsibility(doc)
                    resolve.assert_not_called()
                self.assertEqual(doc.custom_current_responsible_user, "alice")

    def test_mixed_initial_routes_preserve_supervisor_resolution(self):
        doc = self.strict_doc("Travel Request", employee="EMP-1", workflow_state="Draft")
        self.f.db.get_value.return_value = "Active Flow"
        self.f.get_doc.return_value = Record(workflow_state_field="workflow_state",
            states=[Record(state="Draft", doc_status="0")],
            transitions=[Record(state="Draft", custom_responsibility_routing="Select Next User"),
                         Record(state="Draft", custom_responsibility_routing="Keep Current")])
        with patch.object(self.routing, "resolve_supervisor", return_value="manager") as resolve:
            self.routing.set_initial_responsibility(doc)
            resolve.assert_called_once_with("EMP-1")
        self.assertEqual(doc.custom_current_responsible_user, "manager")

    def test_missing_requester_fails_with_validation_not_attribute_error(self):
        doc = self.strict_doc("Vehicle Request")
        with self.assertRaisesRegex(Denied, "Select the requesting employee"):
            self.routing.set_initial_responsibility(doc)
        self.f.db.get_value.assert_not_called()

    def test_existing_responsibility_is_not_reassigned_on_edit(self):
        doc = self.strict_doc("Vehicle Request", requester="EMP-UAT", custom_current_responsible_user="existing")
        doc.is_new.return_value = False
        self.routing.set_initial_responsibility(doc)
        self.assertEqual(doc.custom_current_responsible_user, "existing")
        self.f.db.get_value.assert_not_called()


class FleetTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.finance=load(M+".fleet_finance","employee_mobility/fleet_finance.py")
        self.finance.currency_precision=Mock(return_value=2)
        self.f.new_doc=Mock(return_value=Record(precision=lambda field: 3 if field=="fuel_qty" else 2))
        self.engine=load(M+".fleet_engine","employee_mobility/fleet_engine.py")
        self.life=load(M+".fleet_lifecycle","employee_mobility/fleet_lifecycle.py")
        self.trip=Doc(name="TR1",vehicle="V1",driver="E1",company="C1",docstatus=1,trip_status="Returned",
            actual_departure="2026-01-01 08:00",actual_return="2026-01-01 12:00",pretrip_inspection="PRE",posttrip_inspection="POST",vehicle_log="LOG",fuel_entries=[],incidents=[],opening_odometer=80,closing_odometer=100)
    def test_historical_unsafe_not_permanent_block(self):
        self.f.get_all.return_value=[Record(result="Ready")]
        self.assertFalse(self.engine._unsafe_vehicle("V1"))
        self.assertEqual(self.f.get_all.call_args.kwargs["limit_page_length"],1)
    def test_latest_conditional_not_ready(self):
        self.f.get_all.return_value=[Record(result="Conditional")]
        self.assertTrue(self.engine._unsafe_vehicle("V1"))
    def test_null_asset_does_not_query_repairs(self):
        self.assertFalse(self.engine.has_open_maintenance(None))
        self.f.db.exists.assert_not_called()
    def test_inspection_must_match_trip_vehicle_and_kind(self):
        self.f.db.get_value.return_value=Record(docstatus=1,result="Ready",vehicle="V2",vehicle_trip="TR1",inspection_type="Pre-trip")
        with self.assertRaises(Denied):self.life.linked_inspection(self.trip,"Pre-trip")
    def test_unsafe_pretrip_rejected(self):
        self.f.db.get_value.return_value=Record(docstatus=1,result="Unsafe",vehicle="V1",vehicle_trip="TR1",inspection_type="Pre-trip")
        with self.assertRaises(Denied):self.life.linked_inspection(self.trip,"Pre-trip")
    def test_draft_log_does_not_close_trip(self):
        self.f.db.get_value.return_value=Record(docstatus=0,qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100)
        with patch.object(self.life,"linked_inspection"):
            with self.assertRaises(Denied):self.life.check_closed(self.trip)
    def test_submitted_log_and_evidence_allow_closure(self):
        self.f.db.get_value.return_value=Record(docstatus=1,qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100)
        with patch.object(self.life,"linked_inspection"):self.life.check_closed(self.trip)
    def test_incident_action_required_blocks_closure(self):
        self.trip.incidents=[Record(action_required=1,task=None)]
        self.f.db.get_value.return_value=Record(docstatus=1,qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100)
        with patch.object(self.life,"linked_inspection"):
            with self.assertRaises(Denied):self.life.check_closed(self.trip)
    def test_company_paid_fuel_not_reimbursed_again(self):
        self.trip.fuel_entries=[Record(payment_method="Purchase Invoice",quantity=10,unit_price=2,currency="USD")]
        self.f.get_doc.return_value=self.trip;self.f.db.exists.return_value=False
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100,fuel_qty=10,price=2)
        with self.assertRaises(Denied):self.life.guard_log(log)
    def test_employee_paid_fuel_exact_match(self):
        self.trip.fuel_entries=[Record(payment_method="Employee Paid",quantity=10,unit_price=2,currency="USD",exchange_rate=1)]
        self.f.get_doc.return_value=self.trip;self.f.db.exists.return_value=False
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100,fuel_qty=10,price=2)
        self.life.guard_log(log)
    def test_manual_log_opening_must_match(self):
        self.f.get_doc.return_value=self.trip;self.f.db.exists.return_value=False
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=99,odometer=100)
        with self.assertRaises(Denied):self.life.guard_log(log)
    def test_manual_log_date_must_match(self):
        self.f.get_doc.return_value=self.trip;self.f.db.exists.return_value=False
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-02",last_odometer=80,odometer=100)
        with self.assertRaises(Denied):self.life.guard_log(log)
    def test_unlinked_log_submission_blocked_during_trip(self):
        self.f.db.exists.return_value=True
        log=Doc(name="LOG",license_plate="V1")
        with self.assertRaises(Denied):self.life.guard_log(log,"before_submit")
    def test_unlinked_native_log_preserved_without_active_trip(self):
        self.f.db.exists.return_value=False
        self.life.guard_log(Doc(name="LOG",license_plate="V1"),"before_submit")
    def test_linked_log_rejected_after_reading_changes(self):
        self.f.get_doc.return_value=self.trip;self.f.db.exists.return_value=False
        self.f.db.get_value.return_value=90
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",employee="E1",date="2026-01-01",last_odometer=80,odometer=100)
        with self.assertRaises(Denied):self.life.guard_log(log,"before_submit")
    def test_linked_log_submission_registers_reference(self):
        self.life.register_log(Doc(name="LOG",qorg_vehicle_trip="TR1"))
        self.f.db.set_value.assert_called_once_with("Vehicle Trip","TR1","vehicle_log","LOG")
    def test_log_cancel_blocks_later_reading(self):
        self.f.get_doc.return_value=self.trip;self.f.db.get_value.return_value=120
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",odometer=100,date="2026-01-01")
        with self.assertRaises(Denied):self.life.guard_log_cancel(log,"before_cancel")
        self.f.db.set_value.assert_not_called()
    def test_log_cancel_blocks_later_same_day(self):
        self.f.get_doc.return_value=self.trip;self.f.db.get_value.return_value=100
        self.f.db.exists.side_effect=[False,True]
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",odometer=100,date="2026-01-01",creation="2026-01-01 12:01")
        with self.assertRaises(Denied):self.life.guard_log_cancel(log,"before_cancel")
    def test_cancel_latest_log_clears_reference(self):
        self.f.get_doc.return_value=self.trip;self.f.db.get_value.return_value=100;self.f.db.exists.return_value=False
        log=Doc(name="LOG",qorg_vehicle_trip="TR1",license_plate="V1",odometer=100,date="2026-01-01",creation="2026-01-01 12:01")
        self.life.guard_log_cancel(log,"before_cancel")
        self.f.db.set_value.assert_called_once_with("Vehicle Trip","TR1","vehicle_log",None)
    def test_departure_approved_window(self):
        trip=Record(planned_departure="2026-01-01 08:00",planned_return="2026-01-01 12:00")
        req=Record(allocation_buffer=15)
        self.life.validate_departure_window(trip,req,"2026-01-01 07:45")
        for value in ("2026-01-01 07:44","2026-01-01 12:00"):
            with self.assertRaises(Denied): self.life.validate_departure_window(trip,req,value)
    def test_duplicate_employee_passengers_denied(self):
        row=Record(passenger_type="Employee",employee="E2",idx=1)
        self.f.db.exists.return_value=True
        with self.assertRaises(Denied):self.life.validate_passengers(Record(passengers=[row,row]),2)
    def test_external_passenger_cannot_impersonate_employee(self):
        row=Record(passenger_type="External Person",employee="E2",idx=1)
        with self.assertRaises(Denied):self.life.validate_passengers(Record(passengers=[row]),2)
    def test_named_external_passenger_still_allowed(self):
        self.life.validate_passengers(Record(passengers=[Record(passenger_type="External Person",full_name="Guest",idx=1)]),1)
    def test_trip_capacity_enforced(self):
        with self.assertRaises(Denied):self.life.validate_passengers(Record(passengers=[Record(),Record()]),1)
    def test_conflict_query_excludes_own_request_and_completed(self):
        self.f.db.sql.return_value=[]
        self.assertFalse(self.engine._vehicle_conflict("V1","S","E","R1"))
        query,params=self.f.db.sql.call_args.args
        self.assertIn("coalesce(vehicle_request,'')!=%s",query);self.assertIn("t.trip_status='Closed'",query);self.assertEqual(params[5],"R1")
    def test_missing_required_training_excludes_driver(self):
        self.f.get_all.return_value=[Record(name="P1",employee="E1",branch=None,license_expiry="2027-01-01",training_expiry=None,fitness_expiry="2027-01-01")]
        req=Record(company="C1",required_from="2026-12-01 08:00",required_until="2026-12-01 12:00",name="R1")
        self.assertEqual(self.engine.driver_candidates(req),[])


class ReconcileTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.r=load(M+".reconcile","employee_mobility/reconcile.py")
        self.doc=Record(timing="Late Arrival",shift_start=datetime(2026,1,1,8),shift_end=datetime(2026,1,1,16),
            permitted_from=datetime(2026,1,1,8),permitted_to=datetime(2026,1,1,9),approved_minutes=60,requested_minutes=60,policy_snapshot=json.dumps({"grace_minutes":0,"rounding_minutes":15}))
    def logs(self,points,method="Strictly based on Log Type in Employee Checkin"):
        logs=[Record(name=str(i),time=datetime(2026,1,1,h,m),log_type=t,shift="S1",attendance=None) for i,(h,m,t) in enumerate(points)]
        with patch.object(self.r,"_logs",return_value=logs),patch.object(self.r,"_shift_settings",return_value=Record(determine_check_in_and_check_out=method)):
            return self.r.compute(self.doc)
    def test_early_arrival_is_zero_not_ambiguous(self):
        v=self.logs([(7,55,"IN"),(16,0,"OUT")]);self.assertEqual(v["reconciliation_status"],"Matched");self.assertEqual(v["chargeable_minutes"],0)
    def test_late_departure_is_zero(self):
        self.doc["timing"]="Early Departure"
        v=self.logs([(8,0,"IN"),(16,5,"OUT")]);self.assertEqual(v["actual_minutes"],0)
    def test_alternating_ignores_conflicting_log_type(self):
        logs=[Record(name="1",time=datetime(2026,1,1,8),log_type="OUT"),Record(name="2",time=datetime(2026,1,1,16),log_type="IN")]
        result,_=self.r._normalize(logs,"Alternating entries as IN and OUT during the same shift")
        self.assertEqual([row.log_type for row in result],["IN","OUT"])
    def test_rounding_does_not_double_charge_excess(self):
        self.doc["approved_minutes"]=50
        v=self.logs([(8,51,"IN"),(16,0,"OUT")]);self.assertEqual(v["chargeable_minutes"],60);self.assertEqual(v["excess_minutes"],10)
    def test_temporary_exit_matching_approved_gap(self):
        self.doc.update(timing="Temporary Exit",permitted_from=datetime(2026,1,1,10),permitted_to=datetime(2026,1,1,11))
        v=self.logs([(8,0,"IN"),(9,55,"OUT"),(11,5,"IN"),(16,0,"OUT")]);self.assertEqual(v["actual_minutes"],70)
    def test_temporary_exit_no_gap_zero_usage(self):
        self.doc.update(timing="Temporary Exit",permitted_from=datetime(2026,1,1,10),permitted_to=datetime(2026,1,1,11))
        v=self.logs([(8,0,"IN"),(16,0,"OUT")]);self.assertEqual(v["chargeable_minutes"],0)
    def test_incomplete_logs_never_deduct_automatically(self):
        v=self.logs([(8,0,"IN")]);self.assertEqual(v["reconciliation_status"],"Ambiguous");self.assertEqual(v["chargeable_minutes"],0)
    def test_other_timing_requires_manual_review(self):
        self.doc["timing"]="Other"
        self.assertEqual(self.logs([(8,0,"IN"),(16,0,"OUT")])["reconciliation_status"],"Ambiguous")


class TimeBalanceTests(MobilityBase):
    def setUp(self):
        super().setUp()
        with patch.dict(sys.modules,{M+".policy":mod(M+".policy",resolve_policy=Mock()),M+".services":mod(M+".services",reserved_minutes=Mock())}):
            self.s=load(M+".schedule","employee_mobility/schedule.py")
        self.policy=Record(name="P1",expiry_treatment="Carry Forward",allow_carry_forward=1,carry_forward_minutes=20)
        self.cutoff=date(2026,1,31)
    def rows(self,*values):return [Record(posting_date="2026-01-01",minutes=v,policy="P1") for v in values]
    def test_usage_consumes_old_lots_before_expiry(self):
        self.assertEqual(self.s._expiry_amount(self.rows(100,-60),self.policy,self.cutoff,0),20)
    def test_prior_expiry_not_repeated(self):
        self.assertEqual(self.s._expiry_amount(self.rows(100,-60,-20),self.policy,self.cutoff,0),0)
    def test_reservations_protected(self):
        self.assertEqual(self.s._expiry_amount(self.rows(100),self.policy,self.cutoff,90),10)


class TimeActionTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.m=load(M+".actions","employee_mobility/actions.py")
        self.doc=Doc(name="T1",doctype="Employee Time Permission",docstatus=1,reconciliation_status="Exceeded",processing_status="Pending",treatment="Convert to Leave",excess_minutes=15,shift_start="2026-01-01 08:00",shift_end="2026-01-01 16:00")
    def test_minutes_not_arbitrarily_converted_to_half_day(self):
        with self.assertRaises(Denied):self.m.create_leave(self.doc)
        self.f.get_doc.assert_not_called()
    def test_draft_processing_not_completed(self):
        self.doc.db_set=Mock()
        self.m._mark(self.doc,"Leave Application","L1")
        values=self.doc.db_set.call_args.args[0]
        self.assertTrue(self.doc.db_set.call_args.kwargs["notify"])
        self.assertEqual(values["processing_status"],"Pending")
    def test_waiver_requires_reason(self):
        with self.assertRaises(Denied):self.m.waive(self.doc)
    def test_close_requires_actual_native_completion(self):
        m=load(M+".time_lifecycle","employee_mobility/time_lifecycle.py")
        self.doc.workflow_state="Closed";self.doc.get_doc_before_save=Mock(return_value=None)
        with self.assertRaises(Denied):m.guard_permission_update(self.doc)
