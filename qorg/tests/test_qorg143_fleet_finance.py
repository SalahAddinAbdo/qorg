"""Fleet accounting and settings branch tests using explicitly mocked Frappe APIs."""
from unittest.mock import Mock, patch
import sys
from types import ModuleType
from qorg.tests.test_qorg143_fleet_time_remediation import MobilityBase, M
from qorg.tests.test_qorg143_security_remediation import Denied, Doc
from qorg.tests.test_qorg143_remediation import Record, load


class FuelTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.m = load(M+".fleet_finance", "employee_mobility/fleet_finance.py")
        self.m.currency_precision = Mock(return_value=2)
        self.f.new_doc = Mock(return_value=Record(precision=lambda field: 3 if field=="fuel_qty" else 2))
        self.f.db.sql.return_value=[]
        self.trip=Record(name="T1", company="C1", fuel_entries=[])
    def row(self, **updates):
        row=Record(idx=1, quantity=2, unit_price=10, currency="USD", exchange_rate=1,
                   supplier="S1", invoice="receipt", payment_method="Employee Paid", base_amount=20)
        row.update(updates)
        return row
    def invoice(self, **updates):
        row=Record(docstatus=1, company="C1", supplier="S1", currency="USD", conversion_rate=1, base_grand_total=40, is_return=0)
        row.update(updates)
        return row
    def pay(self, **updates):
        row=Record(docstatus=1, company="C1", party="S1", party_type="Supplier", payment_type="Pay", base_paid_amount=40)
        row.update(updates)
        return row
    def test_multiple_foreign_receipts_exact_native_value(self):
        self.trip.fuel_entries=[self.row(),self.row(quantity=3,unit_price=5,currency="EUR",exchange_rate=2,invoice="other")]
        self.assertEqual(self.m.employee_paid_log_values(self.trip), {"fuel_qty":5,"price":10,"supplier":"S1","invoice":None})
    def test_multi_supplier_does_not_mislabel(self):
        self.trip.fuel_entries=[self.row(),self.row(supplier="S2")]
        self.assertIsNone(self.m.employee_paid_log_values(self.trip)["supplier"])
    def test_unrepresentable_average_rejected(self):
        self.trip.fuel_entries=[self.row(quantity=2,unit_price=1), self.row(quantity=1,unit_price=0)]
        with self.assertRaises(Denied):self.m.employee_paid_log_values(self.trip)
    def test_company_currency_rate_cannot_be_forged(self):
        with self.assertRaises(Denied):self.m.fuel_amounts(self.row(exchange_rate=2),"USD")
    def test_employee_paid_cannot_have_native_payment(self):
        self.trip.fuel_entries=[self.row(payment_entry="PAY")]
        with self.assertRaises(Denied):self.m.validate_fuel_references(self.trip,"USD")
    def test_receipt_not_counted_twice_from_same_invoice(self):
        self.trip.fuel_entries=[self.row(payment_method="Purchase Invoice",purchase_invoice="PI"),self.row(payment_method="Purchase Invoice",purchase_invoice="PI")]
        self.f.db.get_value.return_value=self.invoice()
        self.f.db.sql.return_value=[(10,)]
        with self.assertRaises(Denied):self.m.validate_fuel_references(self.trip,"USD")
        self.assertIn("FOR UPDATE", self.f.db.sql.call_args.args[0])
    def test_partial_invoice_can_cover_multiple_trips(self):
        self.trip.fuel_entries=[self.row(payment_method="Purchase Invoice",purchase_invoice="PI")]
        self.f.db.get_value.return_value=self.invoice()
        self.f.db.sql.return_value=[(20,)]
        self.m.validate_fuel_references(self.trip,"USD")
    def test_wrong_supplier_currency_or_credit_note_rejected(self):
        self.trip.fuel_entries=[self.row(payment_method="Purchase Invoice",purchase_invoice="PI")]
        for inv in (self.invoice(supplier="S2"),self.invoice(currency="EUR"),self.invoice(is_return=1),self.invoice(conversion_rate=2)):
            self.f.db.get_value.return_value=inv
            with self.assertRaises(Denied):self.m.validate_fuel_references(self.trip,"USD")
    def test_payment_which_settles_invoice_must_use_invoice_source(self):
        self.trip.fuel_entries=[self.row(payment_method="Payment Entry",payment_entry="PE")]
        self.f.db.get_value.return_value=self.pay()
        self.f.get_all.return_value=["PI"]
        with self.assertRaises(Denied):self.m.validate_fuel_references(self.trip,"USD")
    def test_partial_payment_is_not_expense_cap_when_invoice_source_is_set(self):
        self.trip.fuel_entries=[self.row(payment_method="Purchase Invoice",purchase_invoice="PI",payment_entry="PE")]
        self.f.db.get_value.side_effect=[self.pay(base_paid_amount=5),self.invoice()]
        self.f.get_all.return_value=["PI"]
        self.m.validate_fuel_references(self.trip,"USD")
        self.assertEqual(self.f.db.sql.call_count,1)
        self.assertIn("purchase_invoice",self.f.db.sql.call_args.args[0])
    def test_direct_payment_cannot_be_overallocated(self):
        self.trip.fuel_entries=[self.row(payment_method="Payment Entry",payment_entry="PE")]
        self.f.db.get_value.return_value=self.pay()
        self.f.db.sql.return_value=[(30,)]
        with self.assertRaises(Denied):self.m.validate_fuel_references(self.trip,"USD")

    def test_managed_claim_native_mapping_preserves_amount_and_sets_context(self):
        native=ModuleType("hrms.hr.doctype.vehicle_log.vehicle_log")
        native.make_expense_claim=Mock(return_value=Record(expenses=[Record(amount=50)],currency="INR"))
        self.f.db.get_value.return_value=Record(qorg_vehicle_trip="T1",qorg_project=None,docstatus=1)
        self.f.get_doc.return_value=Record(company="C1",project="P1",docstatus=1)
        with patch.dict(sys.modules,{native.__name__:native}):
            claim=self.m.make_vehicle_expense_claim("LOG")
        self.assertEqual((claim.company,claim.currency,claim.exchange_rate,claim.project),("C1","USD",1,"P1"))
        self.assertEqual(claim.expenses[0].amount,50)

    def test_managed_claim_guard_rejects_wrong_currency_employee_or_duplicate(self):
        self.f.db.get_value.return_value=Record(qorg_vehicle_trip="T1",docstatus=1,employee="E1")
        self.f.get_doc.return_value=Record(company="C1",driver="E1",docstatus=1)
        self.f.db.exists.return_value=False
        claim=Doc(name="CL1",vehicle_log="LOG",docstatus=0,company="C1",employee="E1",currency="USD",exchange_rate=1)
        self.m.validate_managed_vehicle_claim(claim)
        for field,bad,good in (("currency","EUR","USD"),("exchange_rate",2,1),("employee","E2","E1"),("company","C2","C1")):
            setattr(claim,field,bad)
            with self.assertRaises(Denied):self.m.validate_managed_vehicle_claim(claim)
            setattr(claim,field,good)
        self.f.db.exists.return_value=True
        with self.assertRaises(Denied):self.m.validate_managed_vehicle_claim(claim)

    def test_ordinary_claim_remains_native(self):
        self.f.db.get_value.return_value=Record(qorg_vehicle_trip=None)
        self.m.validate_managed_vehicle_claim(Doc(name="CL1",vehicle_log="LOG",docstatus=0))
        self.f.get_doc.assert_not_called()


class FleetSettingTests(MobilityBase):
    def setUp(self):
        super().setUp()
        self.n=load(M+".fleet_notify","employee_mobility/fleet_notify.py")
        self.e=load(M+".fleet_engine","employee_mobility/fleet_engine.py")
        self.f.clear_document_cache=Mock()
        self.f.db.exists.return_value=True
        self.f.db.get_value.return_value=Record(module="QOrg",is_standard=0,document_type="Vehicle Trip",
            event="Minutes After",datetime_changed="planned_return",minutes_offset=10,message=self.n.LEGACY_OVERDUE_MESSAGE)
    def test_legacy_notification_uses_setting_without_overwriting_recipients(self):
        self.assertEqual(self.n.sync_return_grace(45),"updated")
        changes=self.f.db.set_value.call_args.args[2]
        self.assertEqual(changes["minutes_offset"],45)
        self.assertEqual(set(changes),{"minutes_offset","message"})
    def test_custom_message_and_disabled_state_preserved(self):
        self.f.db.get_value.return_value["message"]="User message"
        self.assertEqual(self.n.sync_return_grace(45),"updated")
        self.assertEqual(self.f.db.set_value.call_args.args[2],{"minutes_offset":45})
    def test_unowned_notification_not_changed(self):
        self.f.db.get_value.return_value["module"]="HR"
        self.assertEqual(self.n.sync_return_grace(45),"customized")
        self.f.db.set_value.assert_not_called()
    def test_native_notification_minimum(self):
        self.assertEqual(self.n.return_grace_minutes(0),10)
    def request(self, **updates):
        row=Record(company="C1",branch="B1",required_from="2026-12-01 08:00",required_until="2026-12-01 12:00",name="R1")
        row.update(updates);return row
    def optional_driver_settings(self):
        self.f.get_single.return_value=Record(allocation_buffer=0,require_driver_profile=0,require_valid_training=0,require_valid_fitness=0)
        self.f.db.sql.return_value=[]
    def test_optional_profile_allows_active_unprofiled_employee(self):
        self.optional_driver_settings()
        self.f.get_all.side_effect=[[],[Record(name="E1",branch="B1")],[]]
        self.assertEqual([row.employee for row in self.e.driver_candidates(self.request())],["E1"])
    def test_optional_profile_cannot_bypass_inactive_profile(self):
        self.optional_driver_settings()
        self.f.get_all.side_effect=[[],[Record(name="E1",branch="B1")],["E1"]]
        self.assertEqual(self.e.driver_candidates(self.request()),[])
    def test_training_or_vehicle_class_requires_profile(self):
        self.optional_driver_settings()
        self.f.get_all.return_value=[]
        self.assertEqual(self.e.driver_candidates(self.request(required_class="Light")),[])
        self.f.get_all.assert_called_once()
        self.f.get_all.reset_mock()
        self.f.get_single.return_value["require_valid_training"]=1
        self.assertEqual(self.e.driver_candidates(self.request()),[])
        self.f.get_all.assert_called_once()
