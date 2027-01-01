"""Regression tests covering observed live background refresh failures."""
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod
from qorg.tests.test_qorg143_remediation import Record, load
import sys


class JourneyNamingTests(Base):
    def test_instance_key_is_present_before_insert(self):
        m = load("qorg.qorg.experience.journey_instance_service", "experience/journey_instance_service.py")
        root = Doc(doctype="Vehicle Request", name="VREQ-1", company="C")
        instance = Doc()
        instance.update = lambda values: dict.update(instance, values)
        self.f.db.exists.side_effect = lambda dt, name: dt == "DocType"
        self.f.new_doc = Mock(return_value=instance)
        self.f.log_error = Mock()

        def insert():
            self.assertEqual(instance.instance_key, m._instance_name("Fleet", "Vehicle Request", "VREQ-1"))
            instance.name = instance.instance_key

        instance.insert = Mock(side_effect=insert)
        payload = {"key": "fleet", "definition_name": "Fleet", "label": "Fleet", "stages": []}
        name = m.persist_journey_instance(root, payload)
        self.assertEqual(name, instance.instance_key)
        instance.insert.assert_called_once()
        self.f.log_error.assert_not_called()

    def test_controller_sets_key_before_naming_and_protects_identity(self):
        with patch.dict(sys.modules, {"frappe.model.document": mod("document", Document=Doc)}):
            m = load("qorg.qorg.doctype.document_journey_instance.document_journey_instance",
                     "doctype/document_journey_instance/document_journey_instance.py")
        doc = m.DocumentJourneyInstance(journey="Fleet", root_document_type="Vehicle Request",
                                        root_document="VREQ-1", instance_key="spoofed")
        doc.before_naming()
        self.assertTrue(doc.instance_key.startswith("DJI-"))
        key = doc.instance_key
        doc.before_validate()
        self.assertEqual(doc.instance_key, key)
        self.assertEqual(doc.guidance_only, 1)


class PeriodAvailabilityTests(Base):
    def test_current_period_is_company_and_date_scoped(self):
        m = load("qorg.qorg.finance_period_control.budget_refresh", "finance_period_control/budget_refresh.py")
        self.u.today = lambda: "2027-01-01"
        self.f.db.exists.return_value = None
        self.assertFalse(m._has_current_period("C"))
        self.f.db.exists.assert_called_with("Budget Period", {
            "company": "C", "from_date": ["<=", "2027-01-01"], "to_date": [">=", "2027-01-01"]})
        self.f.db.exists.return_value = "BP-2027"
        self.assertTrue(m._has_current_period("C"))
