"""Passenger authorization regression tests with explicit Frappe doubles."""
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied
from qorg.tests.test_qorg143_remediation import Record, load


class FeedbackTests(Base):
    def setUp(self):
        super().setUp()
        self.u.add_days = lambda date, days: date
        from datetime import datetime
        self.u.get_datetime = lambda value: value if isinstance(value, datetime) else datetime.fromisoformat(value)
        self.m = load("qorg.qorg.employee_mobility.feedback", "employee_mobility/feedback.py")
        self.trip = Doc(name="TR", docstatus=1, trip_status="Closed", driver="D", passengers_confirmed=1,
            passengers=[
                Record(passenger_type="Employee", employee="E1", attended_trip=1),
                Record(passenger_type="Employee", employee="E2", attended_trip=0),
                Record(passenger_type="Employee", employee="D", attended_trip=1),
                Record(passenger_type="External Person", external_person="EP", employee="E3", attended_trip=1),
            ])
        self.doc = Doc(vehicle_trip="TR", reviewer="E1", reviewer_user="alice", docstatus=0)
        self.f.db.get_value.side_effect = lambda dt, *args, **kwargs: "alice" if dt == "Employee" else 1
        self.f.db.get_single_value.return_value = 3

    def test_only_confirmed_employee_passenger(self):
        self.assertEqual(self.m.eligible_employees(self.trip), {"E1"})
        self.assertEqual(self.m.assert_reviewer(self.doc, self.trip), "alice")

    def test_not_confirmed_passenger_is_denied(self):
        self.doc.reviewer = "E2"
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_driver_cannot_evaluate_own_trip(self):
        self.doc.reviewer = "D"
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_nonpassenger_is_denied(self):
        self.doc.reviewer = "OTHER"
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_unconfirmed_trip_denied(self):
        self.trip.passengers_confirmed = 0
        self.assertEqual(self.m.eligible_employees(self.trip), set())
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_manager_cannot_enter_another_passengers_evaluation(self):
        self.f.session.user = "manager"
        self.f.get_roles.return_value = ["Fleet Manager"]
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip, allow_request=True)
        with self.m.feedback_request("TR","E1"):
            self.assertEqual(self.m.assert_reviewer(self.doc, self.trip, allow_request=True), "alice")
            with self.assertRaises(Denied):
                self.m.assert_reviewer(self.doc, self.trip)
        self.assertIsNone(self.f.flags.qorg_feedback_request)

    def test_shared_user_cannot_evaluate_two_passenger_identities(self):
        self.trip.passengers[1]["attended_trip"] = 1
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_account_mismatch_denied(self):
        self.doc.reviewer_user = "other"
        with self.assertRaises(Denied):
            self.m.assert_reviewer(self.doc, self.trip)

    def test_normalized_rating_and_separate_driver_average(self):
        self.doc["items"] = [Record(category="Driver", criterion="Safety", weight=60, rating=0.8, idx=1),
                             Record(category="Vehicle", criterion="Cleanliness", weight=40, rating=0.4, idx=2)]
        # Mapping-based Doc has dict.items, unlike Frappe; use simple namespace here.
        from types import SimpleNamespace
        review = SimpleNamespace(items=self.doc["items"], docstatus=1, safety_incident=0)
        self.m.calculate_scores(review)
        self.assertAlmostEqual(review.driver_rating, 4)
        self.assertAlmostEqual(review.overall_rating, 3.2)
        self.assertAlmostEqual(review.items[0].weighted_score, 2.4)
        self.assertEqual(review.follow_up_required, 0)

    def test_low_driver_rating_flagged_even_if_overall_good(self):
        from types import SimpleNamespace
        review = SimpleNamespace(items=[Record(category="Driver", criterion="Safety", weight=10, rating=0.4, idx=1),
                                       Record(category="Service", criterion="Support", weight=90, rating=1, idx=2)],
                                 docstatus=1, safety_incident=0)
        self.m.calculate_scores(review)
        self.assertEqual(review.driver_rating, 2)
        self.assertEqual(review.follow_up_required, 1)

    def test_half_star_and_incomplete_draft(self):
        from types import SimpleNamespace
        review = SimpleNamespace(items=[Record(category="Driver", criterion="Safety", weight=50, rating=0.1, idx=1),
                                       Record(category="Service", criterion="Support", weight=50, rating=0, idx=2)],
                                 docstatus=0, safety_incident=0)
        self.m.calculate_scores(review)
        self.assertEqual(review.driver_rating, 0)
        review.docstatus = 1
        with self.assertRaises(Denied):
            self.m.calculate_scores(review)
        review.items[1].rating = 1
        self.m.calculate_scores(review)
        self.assertEqual(review.driver_rating, 0.5)

    def test_invalid_legacy_numeric_rating_rejected(self):
        from types import SimpleNamespace
        review = SimpleNamespace(items=[Record(category="Driver", criterion="Safety", weight=100, rating=4, idx=1)],
                                 docstatus=1, safety_incident=0)
        with self.assertRaises(Denied):
            self.m.calculate_scores(review)
        review.items[0].rating = 0.123
        with self.assertRaises(Denied):
            self.m.calculate_scores(review)

    def test_template_must_include_driver(self):
        with self.assertRaises(Denied):
            self.m.validate_criteria([Record(category="Vehicle", criterion="Cleanliness", weight=100)])

    def test_template_rejects_duplicate_and_negative_weights(self):
        for rows in [
            [Record(category="Driver",criterion="Safety",weight=50), Record(category="Driver",criterion="safety",weight=50)],
            [Record(category="Driver",criterion="Safety",weight=-1), Record(category="Vehicle",criterion="Condition",weight=101)],
        ]:
            with self.assertRaises(Denied):
                self.m.validate_criteria(rows)

    def test_query_ignores_caller_supplied_employee_and_searchfield(self):
        self.f.db.sql.return_value = [("TR", "2026-12-27")]
        result = self.m.eligible_trip_query("Vehicle Trip", "TR", "injection", 0, 300, {"employee": "OTHER"})
        self.assertEqual(result[0][0], "TR")
        query, params = self.f.db.sql.call_args.args
        self.assertNotIn("injection", query)
        self.assertEqual(params, ("alice", "%TR%", 50, 0))
        self.assertIn("p.attended_trip=1", query)
        self.assertIn("p.employee!=t.driver", query)

    def test_guest_cannot_search_eligible_trips(self):
        self.f.session.user = "Guest"
        self.assertEqual(self.m.eligible_trip_query("Vehicle Trip", "", "name", 0, 20), [])
        self.f.db.sql.assert_not_called()

    def test_snapshot_rejects_changed_weight_or_reviewer(self):
        from types import SimpleNamespace
        class Feedback(SimpleNamespace):
            def get(self, field, default=None):
                return getattr(self, field, default)
        original = Feedback(vehicle_trip="TR", reviewer="E1", items=[Record(category="Driver",criterion="Safety",weight=100)])
        altered = Feedback(vehicle_trip="TR", reviewer="E1", items=[Record(category="Driver",criterion="Safety",weight=50)])
        with self.assertRaises(Denied):
            self.m.assert_snapshot(altered, original)
        altered.items = original.items
        altered.reviewer = "E2"
        with self.assertRaises(Denied):
            self.m.assert_snapshot(altered, original)


    def test_snapshot_accepts_desk_serialized_dates_but_rejects_changed_date(self):
        from datetime import date
        from types import SimpleNamespace
        class Feedback(SimpleNamespace):
            def get(self, field, default=None):
                return getattr(self, field, default)
        original = Feedback(vehicle_trip="TR", reviewer="E1", reviewer_user="alice",
            feedback_date=date(2026, 12, 27), feedback_due_date=date(2027, 1, 3),
            items=[Record(category="Driver",criterion="Safety",weight=100)])
        desk = Feedback(**vars(original))
        desk.feedback_date = "2026-12-27"
        desk.feedback_due_date = "2027-01-03"
        self.m.assert_snapshot(desk, original)
        desk.feedback_due_date = "2027-01-04"
        with self.assertRaises(Denied):
            self.m.assert_snapshot(desk, original)
        desk.feedback_due_date = None
        with self.assertRaises(Denied):
            self.m.assert_snapshot(desk, original)

    def test_submitted_followup_datetime_serialization_does_not_change_snapshot(self):
        from datetime import datetime
        from types import SimpleNamespace
        class Feedback(SimpleNamespace):
            def get(self, field, default=None):
                return getattr(self, field, default)
        original = Feedback(vehicle_trip="TR", reviewer="E1",
            follow_up_resolved_on=datetime(2026,12,27,9,0),
            items=[Record(category="Driver",criterion="Safety",weight=100,rating=1,weighted_score=5)])
        doc = Feedback(**vars(original))
        doc.get_doc_before_save = lambda: original
        doc.follow_up_resolved_on = "2026-12-27 09:00:00"
        self.m.assert_submitted_unchanged(doc)
        doc.follow_up_resolved_on = "2026-12-27 10:00:00"
        with self.assertRaises(Denied):
            self.m.assert_submitted_unchanged(doc)


class TravelStateTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.employee_mobility.travel_state", "employee_mobility/travel_state.py")

    def test_native_submitted_may_depart_without_workflow(self):
        doc = Record(docstatus=1, workflow_state=None, qorg_returned=0, qorg_departed=0)
        self.assertTrue(self.m.can_depart(doc))
        self.assertFalse(self.m.can_return(doc))
        self.assertFalse(self.m.can_claim(doc))

    def test_return_claim_and_close(self):
        doc = Record(docstatus=1, qorg_departed=1, qorg_returned=1)
        self.assertTrue(self.m.can_return(doc))
        self.assertTrue(self.m.can_claim(doc))
        self.assertFalse(self.m.can_depart(doc))
        doc["qorg_closed_on"] = "2026-12-27"
        self.assertFalse(self.m.can_claim(doc))

    def test_legacy_closed_and_controlled_reopening(self):
        doc = Record(docstatus=1, workflow_state="Closed", qorg_returned=1)
        self.assertTrue(self.m.is_closed(doc))
        doc["qorg_reopened_on"] = "2026-12-27"
        self.assertTrue(self.m.can_claim(doc))
        doc["qorg_closed_on"] = "2026-12-28"
        self.assertFalse(self.m.can_claim(doc))

    def test_cancelled_cannot_act(self):
        self.assertFalse(self.m.can_depart(Record(docstatus=2)))
        self.assertFalse(self.m.can_claim(Record(docstatus=2, qorg_returned=1)))
