from __future__ import annotations

import frappe
from frappe.website.page_renderers.template_page import TemplatePage

from qorg.printing.provisioning import _with_browser_numbering
from qorg.printing.typography import inject_typography


class QOrgPrintViewPage(TemplatePage):
    """Extend only Frappe's standalone ``/printview`` response.

    Custom page renderers are evaluated before Frappe's built-in renderers.
    This renderer deliberately keeps Frappe's standard printview template and
    controller, then augments the completed body. It does not modify Frappe,
    Print Format records, PDF generation methods, or document print routes.
    """

    def can_render(self):
        return self.path.strip("/") == "printview"

    def render(self):
        self.set_standard_path("printview")
        return super().render()

    def update_context(self):
        super().update_context()

        body = self.context.get("body") or ""
        if not body:
            return

        doctype = self.context.get("doctype") or frappe.form_dict.get("doctype") or ""
        print_format = (
            self.context.get("print_format")
            or frappe.form_dict.get("format")
            or frappe.form_dict.get("print_format")
            or ""
        )
        self.context.body = inject_typography(_with_browser_numbering(body, doctype, print_format), doctype, print_format)
