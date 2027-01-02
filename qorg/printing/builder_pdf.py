"""Native PDF download integration for Frappe's visual builder.

The public Frappe download endpoint is extended only for enabled, HTML-based
builder formats. Classic PDFs and independent rendering engines are delegated
to Frappe unchanged; no global monkey-patch or Print Format record rewrite.
"""
from __future__ import annotations

import frappe


@frappe.concurrent_limit()
def render_builder_pdf(print_format, doc, policy, *, letterhead=None, no_letterhead=0,
                       style=None, settings=None, password=None):
    from frappe.utils.print_format_generator import PrintFormatGenerator
    from qorg.printing.native_pdf_numbering import apply_native_pdf_numbering

    class NumberedBuilderGenerator(PrintFormatGenerator):
        # Suppress the builder's own built-in counter ONLY in this instance.
        # The real per-sheet replacement is created in the native PDF overlay.
        def _render_overlay(self, kind, with_page_no=True):
            return super()._render_overlay(kind, with_page_no=False)

        def _render_page_no_overlay(self, kind):
            return None

        def _build_html_for_chrome(self):
            html = super()._build_html_for_chrome()
            physical = dict(policy)
            if self.context.get("page_width") and self.context.get("page_height"):
                physical.update(page_size="Custom", custom_page_width=self.context.page_width,
                                printable_page_height=self.context.page_height,
                                page_top_margin=0, page_bottom_margin=0)
            return apply_native_pdf_numbering(html, physical, getattr(frappe.local, "lang", "en"))

    generator = NumberedBuilderGenerator(
        print_format, doc, letterhead, style=style,
        settings=frappe.parse_json(settings) if settings else None,
        no_letterhead=no_letterhead,
    )
    # The native generator owns page geometry, letterhead repeat policy,
    # layout zones, background rendering and the actual PDF overlay merge.
    return generator.render_pdf(password=password)


@frappe.whitelist(allow_guest=True)
def download_pdf(doctype: str, name: str, format: str | None = None, doc=None,
                 no_letterhead: bool | int = 0, language: str | None = None,
                 letterhead: str | None = None, pdf_generator: str | None = None,
                 style: str | None = None, settings: str | None = None):
    from frappe.utils.print_format import download_pdf as native_download, validate_print_permission

    args = dict(doctype=doctype, name=name, format=format, doc=doc, no_letterhead=no_letterhead,
                language=language, letterhead=letterhead, pdf_generator=pdf_generator,
                style=style, settings=settings)
    if not format or format == "Standard" or doc is not None:
        return native_download(**args)

    # Check document access before inspecting or resolving the chosen format.
    document = frappe.get_doc(doctype, name)
    validate_print_permission(document)
    from frappe.printing.doctype.print_format.classic_converter import uses_beta_renderer
    from frappe.utils.print_utils import resolve_pdf_generator
    from frappe.www.printview import resolve_print_format, validate_print

    resolved, _ = resolve_print_format(format, document.meta)
    if not uses_beta_renderer(resolved) or resolve_pdf_generator(resolved, pdf_generator) not in ("chrome", "PlutoPrint"):
        return native_download(**args)

    from qorg.printing.browser_page_numbering import get_effective_settings
    policy = get_effective_settings(doctype, resolved.name)
    if not policy["enabled"]:
        return native_download(**args)

    from frappe.translate import print_language
    from frappe.core.doctype.access_log.access_log import make_access_log

    with print_language(language):
        validate_print(document)
        for hook in frappe.get_hooks("on_print_pdf"):
            frappe.call(hook, doctype=doctype, name=name, print_format=resolved.name)
        pdf = render_builder_pdf(resolved, document, policy, letterhead=letterhead,
                                 no_letterhead=no_letterhead, style=style, settings=settings)
        make_access_log(doctype=doctype, document=name, file_type="PDF", method="Print",
                        page=f"Print Format: {resolved.name}")
    frappe.local.response.filename = f"{name.replace(' ', '-').replace('/', '-')}.pdf"
    frappe.local.response.filecontent = pdf
    frappe.local.response.type = "pdf"
