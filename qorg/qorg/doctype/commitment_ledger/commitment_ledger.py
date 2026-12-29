from frappe.model.document import Document

from qorg.qorg.procurement_contracting.commitment_engine import rebuild_ledger


class CommitmentLedger(Document):
    def validate(self):
        rebuild_ledger(self)

    def get_invalid_links(self, *args, **kwargs):
        invalid, cancelled = super().get_invalid_links(*args, **kwargs)
        previous = self.get_doc_before_save()
        historical = {r.name: r for r in previous.entries} if previous else {}
        for row in self.entries or []:
            row.flags.previous_commitment_entry = historical.get(row.name)
        if previous:
            # The last reference is a derived audit pointer, recomputed in validate.
            unchanged = {
                field for field, kind in (("last_reference_name", "last_reference_doctype"),
                                          ("material_request", None), ("procurement_process", None))
                if self.get(field) == previous.get(field)
                and (not kind or self.get(kind) == previous.get(kind))
            }
            cancelled = [link for link in cancelled if link[0] not in unchanged]
        return invalid, cancelled
