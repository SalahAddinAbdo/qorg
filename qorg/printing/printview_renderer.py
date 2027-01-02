from __future__ import annotations

import frappe
from frappe.website.page_renderers.template_page import TemplatePage

from qorg.printing.browser_integration import attach_browser_policy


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
        # get_print(as_pdf=True) renders printview internally with an explicit
        # renderer. A real browser request to /printview remains browser-owned.
        request = getattr(frappe.local, "request", None)
        path = getattr(request, "path", "") or ""
        if (frappe.form_dict.get("pdf_generator") in ("chrome", "PlutoPrint")
                and path.rstrip("/") != "/printview"
                and not self.context.get("standalone") and doctype):
            from qorg.printing.browser_page_numbering import get_effective_settings
            from qorg.printing.native_pdf_numbering import apply_native_pdf_numbering

            body = apply_native_pdf_numbering(body,
                get_effective_settings(doctype, print_format),
                self.context.get("lang") or getattr(frappe.local, "lang", "en"))
        self.context.body = attach_browser_policy(body, doctype, print_format,
            repeat=frappe.db.get_single_value("Print Settings", "repeat_header_footer"),
            no_letterhead=self.context.get("no_letterhead"))
