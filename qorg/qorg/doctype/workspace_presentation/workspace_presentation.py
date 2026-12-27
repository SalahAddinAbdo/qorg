import re
import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.experience.page_presentation import validate_page_rows

COLOR = re.compile(r'^#[0-9A-Fa-f]{6}$')


class WorkspacePresentation(Document):
    def validate(self):
        self.metric_columns = max(1, min(int(self.metric_columns or 4), 4))
        if len(self.actions or []) > 3:
            frappe.throw(_("A workspace header can contain at most three actions."))
        if len(self.metrics or []) > 12:
            frappe.throw(_("A workspace can contain at most twelve configured indicators or data views."))
        # Preview has no page-specific registered providers; linked Widget Definitions
        # remain available and are checked by the same page contract.
        validate_page_rows(frappe._dict(preview_page_metrics=self.metrics or [], preview_page_actions=self.actions or []))
        for row in self.metrics or []:
            if row.color_source == 'Custom' and (not COLOR.fullmatch(row.primary_color or '') or not COLOR.fullmatch(row.secondary_color or '')):
                frappe.throw(_("Two valid custom colors are required in metric row {0}.").format(row.idx))
