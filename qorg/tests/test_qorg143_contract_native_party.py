"""Regression checks for ERPNext's standard party lookup and QOrg party models."""
from types import SimpleNamespace
from unittest.mock import Mock

from qorg.tests.test_qorg143_remediation import load
from qorg.tests.test_qorg143_security_remediation import Base, Denied


class ContractNativePartyTests(Base):
    def setUp(self):
        super().setUp()
        module = load("qorg.qorg.unified_contracts.native_controller", "unified_contracts/native_controller.py")

        class Native:
            def set_missing_values(self):
                self.native_lookup()
            def validate_document_party(self):
                self.native_validate()
            def get(self, key):
                return getattr(self, key, None)

        class Contract(module.UnifiedContractPartyMixin, Native):
            pass

        self.doc = Contract()
        self.doc.party_type = "Customer"
        self.doc.party_name = None
        self.doc.party_full_name = "Unrelated cached customer"
        self.doc.qorg_contract_type = "Internal"
        self.doc.contract_template = None
        self.doc.contract_terms = None
        self.doc.native_lookup = Mock()
        self.doc.native_validate = Mock()
        self.doc.set_template_details = Mock()
        self.doc.document_type = None
        self.doc.document_name = None
        self.f.get_cached_doc.return_value = SimpleNamespace(party_model="No Counterparty")

    def test_native_standard_party_uses_native_lookup(self):
        self.doc.party_name = "CUSTOMER-1"
        self.doc.set_missing_values()
        self.doc.native_lookup.assert_called_once()
        self.f.get_cached_doc.assert_not_called()

    def test_no_counterparty_does_not_lookup_unrelated_customer(self):
        self.doc.set_missing_values()
        self.assertIsNone(self.doc.party_type)
        self.assertIsNone(self.doc.party_full_name)
        self.doc.native_lookup.assert_not_called()

    def test_extended_party_keeps_native_template_loading(self):
        self.f.get_cached_doc.return_value.party_model = "Extended Party"
        self.doc.contract_template = "Template"
        self.doc.set_missing_values()
        self.doc.set_template_details.assert_called_once()
        self.doc.native_lookup.assert_not_called()
        self.assertIsNone(self.doc.party_type)

    def test_either_model_preserves_real_standard_party(self):
        self.f.get_cached_doc.return_value.party_model = "Either Standard or Extended"
        self.doc.party_name = "CUSTOMER-1"
        self.doc.set_missing_values()
        self.doc.native_lookup.assert_called_once()
        self.assertEqual(self.doc.party_type,"Customer")

    def test_unclassified_contract_cannot_bypass_native_required_party(self):
        self.doc.qorg_contract_type = None
        with self.assertRaises(Denied):
            self.doc.set_missing_values()
        self.doc.native_lookup.assert_not_called()

    def test_native_transaction_requires_standard_party(self):
        self.doc.document_type = "Sales Order"
        self.doc.document_name = "SO-1"
        with self.assertRaises(Denied):
            self.doc.validate_document_party()
        self.doc.native_validate.assert_not_called()
        self.doc.party_name = "CUSTOMER-1"
        self.doc.validate_document_party()
        self.doc.native_validate.assert_called_once()
