"""Adapt only the standard-party lookup for QOrg's configured party models."""
import frappe
from frappe import _


class UnifiedContractPartyMixin:
    def set_missing_values(self):
        # ERPNext v16's implementation assumes party_type and party_name
        # identify a native Customer, Supplier or Employee. In particular,
        # looking up a DocType without a name may read an unrelated party.
        if self.party_type and self.party_name:
            return super().set_missing_values()
        if not self.get("qorg_contract_type"):
            # QOrg relaxes native field metadata to support extended types;
            # restore standard mandatory semantics for unclassified contracts.
            frappe.throw(_("Party Type and Party Name are required for a standard Contract."))
        if self.party_name:
            frappe.throw(_("Select the Party Type for the specified standard party."))
        contract_type = frappe.get_cached_doc("Contract Type", self.qorg_contract_type)
        if contract_type.party_model in ("No Counterparty", "Extended Party", "Multiple Parties") or (
            contract_type.party_model == "Either Standard or Extended"
            and self.get("qorg_counterparty_doctype") and self.get("qorg_counterparty")
        ):
            # Native party_type defaults to Customer even on non-standard
            # forms. A default type without an actual party is not a party.
            self.party_type = None
        self.party_full_name = None
        # Preserve native template loading; all other native validation still
        # runs, followed by the configured QOrg party validation hook.
        if self.contract_template and not self.contract_terms:
            self.set_template_details()

    def validate_document_party(self):
        if self.get("qorg_contract_type") and self.document_type and self.document_name and not (
            self.party_type and self.party_name
        ):
            frappe.throw(_("A standard party is required when linking a native transaction to this Contract."))
        return super().validate_document_party()
