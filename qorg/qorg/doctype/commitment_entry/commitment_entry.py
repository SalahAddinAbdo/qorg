from frappe.model.document import Document

from qorg.qorg.finance_period_control.settlement_v2 import REVERSAL_TOKEN


class CommitmentEntry(Document):
    def get_invalid_links(self, *args, **kwargs):
        invalid, cancelled = super().get_invalid_links(*args, **kwargs)
        if not cancelled:
            return invalid, cancelled
        # Always retain missing links and unrelated cancelled accounting dimensions.
        previous = self.flags.get("previous_commitment_entry")
        generated = getattr(self, "_commitment_reversal", None) is REVERSAL_TOKEN
        audit_fields = (("reference_name", "reference_doctype"),
                        ("source_parent_name", "source_parent_doctype"), ("gl_entry", None))
        allowed = set()
        for field, kind in audit_fields:
            if generated or (previous and previous.event_key == self.event_key
                             and previous.get(field) == self.get(field)
                             and (not kind or previous.get(kind) == self.get(kind))):
                allowed.add(field)
        return invalid, [link for link in cancelled if link[0] not in allowed]
