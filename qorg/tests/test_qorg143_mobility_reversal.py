"""Source tests for mobility replacement and cancellation; no live site."""
import json
from datetime import date
import re
import sys
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import APP, load

M = "qorg.qorg.employee_mobility"


class TravelReportReplacementTests(Base):
    def setUp(self):
        super().setUp()
        self.u.strip_html = lambda s: re.sub("<[^>]*>", "", s)
        self.u.getdate = lambda s: date.fromisoformat(str(s)[:10])
        with patch.dict(sys.modules, {"frappe.model.document": mod("document", Document=object)}):
            self.m = load("qorg.qorg.doctype.travel_report.travel_report", "doctype/travel_report/travel_report.py")
        self.report = self.m.TravelReport()
        self.report.name = "REPORT-1"
        self.report.travel_request = "TR1"
        self.report.employee = "EMP"
        self.report.company = "C"
        self.report.docstatus = 0
        self.report.actual_departure = "2026-12-01 08:00"
        self.report.actual_return = "2026-12-01 10:00"
        self.report.report_date = "2026-12-01"
        self.report.results = []
        self.report.get_doc_before_save = Mock(return_value=None)
        self.report.refresh_financials = Mock()
        self.request = Doc(name="TR1", employee="EMP", company="C", docstatus=1, qorg_returned=1,
                           qorg_travel_report=None)
        self.f.get_doc.return_value = self.request
        self.f.db.get_value.return_value = None

    def test_active_duplicate_and_reparent_denied(self):
        self.report.validate()
        self.f.get_doc.assert_called_with("Travel Request", "TR1", for_update=True)
        self.f.db.get_value.assert_called_with("Travel Report",
            {"travel_request": "TR1", "name": ["!=", "REPORT-1"], "docstatus": ["<", 2]},
            "name", for_update=True)
        self.f.db.get_value.return_value = "REPORT-2"
        with self.assertRaises(Denied):
            self.report.validate()
        self.f.db.get_value.return_value = None
        self.report.get_doc_before_save.return_value = Doc(travel_request="TR-OTHER")
        with self.assertRaises(Denied):
            self.report.validate()

    def test_draft_summary_required_only_at_submit(self):
        self.report.validate()
        for summary in ("", "<p><br></p>", "<p>&nbsp;</p>"):
            self.report.executive_summary = summary
            with self.assertRaises(Denied):
                self.report.before_submit()
        self.report.executive_summary = "<p>Completed field visit.</p>"
        self.report.before_submit()

    def test_backlink_releases_only_the_current_report(self):
        self.report.on_update()
        self.f.db.set_value.assert_called_once_with("Travel Request", "TR1", "qorg_travel_report", "REPORT-1")
        self.f.db.set_value.reset_mock()
        guard = Mock()
        with patch.dict(sys.modules, {M+".travel_workflow":mod("workflow",guard_closed_travel_source=guard)}):
            self.request.qorg_travel_report = "REPORT-2"
            self.report.before_cancel()
            self.f.db.set_value.assert_not_called()
            self.request.qorg_travel_report = "REPORT-1"
            self.report.before_discard()
            self.f.db.set_value.assert_called_once_with("Travel Request","TR1","qorg_travel_report",None)
        self.assertEqual(guard.call_count,2)

    def test_schema_history_allows_replacement_without_removing_index(self):
        for dt, field in (("travel_report","travel_request"),("vehicle_trip","vehicle_request")):
            path = APP / "doctype" / dt / (dt+".json")
            fields = {f["fieldname"]:f for f in json.loads(path.read_text())["fields"]}
            self.assertFalse(fields[field].get("unique"))
            self.assertTrue(fields[field]["search_index"])
        fields = {f["fieldname"]:f for f in json.loads(
            (APP/"doctype"/"travel_report"/"travel_report.json").read_text())["fields"]}
        self.assertFalse(fields["executive_summary"].get("reqd"))


class TravelNullableCostTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda value, precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        self.engine=load(M+".cost_engine","employee_mobility/cost_engine.py")

    def test_no_cost_with_unset_monetary_fields(self):
        row=Doc(idx=1,qorg_method="No Cost",qorg_zero_reason="No fee",qorg_exchange_rate=2)
        self.engine.calculate_row(row)
        self.assertEqual((row.qorg_base_calculated,row.qorg_base_requested,row.qorg_base_approved), (0,0,0))
        self.assertEqual((row.total_amount,row.funded_amount),(0,0))

    def test_fixed_amount_unapproved_row_and_optional_requested_amount(self):
        for optional,expected in ((0,20),(1,0)):
            row=Doc(idx=1,qorg_method="Fixed Amount",qorg_unit_rate=10,qorg_exchange_rate=2,
                    qorg_optional_item=optional)
            self.engine.calculate_row(row)
            self.assertEqual((row.qorg_base_calculated,row.qorg_base_requested,row.qorg_base_approved),(20,expected,0))

    def test_manual_amount_retains_approved_value(self):
        row=Doc(idx=1,qorg_method="Manual Amount",qorg_requested_amount=10,qorg_approved_amount=8,qorg_exchange_rate=2)
        self.engine.calculate_row(row)
        self.assertEqual((row.qorg_base_calculated,row.qorg_base_requested,row.qorg_base_approved),(20,20,16))
