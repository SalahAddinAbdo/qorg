from __future__ import annotations

import frappe

from qorg.printing.provisioning import _with_browser_numbering
from qorg.printing.typography import inject_typography


def get_context(context):
    """Attach QOrg browser numbering to Frappe's standalone print view."""
    html = context.get("html") or ""
    if not html:
        return

    doctype = context.get("doctype") or frappe.form_dict.get("doctype") or ""
    print_format = (
        context.get("print_format")
        or frappe.form_dict.get("format")
        or frappe.form_dict.get("print_format")
        or ""
    )
    context.html = inject_typography(_with_browser_numbering(html, doctype, print_format), doctype, print_format)


def pdf_body_html(jenv, template, print_format, args):
    """Extend Frappe's classic HTML preview (including the Desk iframe).

    Preserve the previous installed renderer instead of rendering the Jinja
    template independently. PDF generation is handled separately.
    """
    hook = "qorg.printing.printview_context.pdf_body_html"
    chain = frappe.get_hooks("pdf_body_html") or []
    if isinstance(chain, str):
        chain = [chain]
    previous = next((fn for fn in reversed(chain) if fn != hook),
                    "frappe.utils.pdf.pdf_body_html")
    html = frappe.get_attr(previous)(jenv=jenv, template=template,
                                    print_format=print_format, args=args)
    doc = args.get("doc")
    if not doc or not html:
        return html
    # The resolved Print Format document is authoritative, including when
    # Frappe falls back from a restricted or missing requested format.
    name = getattr(print_format, "name", None) or "Standard"
    request = getattr(frappe.local, "request", None)
    path = getattr(request, "path", "") or ""
    generator = frappe.form_dict.get("pdf_generator")
    if not generator or generator == "chrome" or path.rstrip("/") == "/printview":
        from qorg.printing.native_pdf_numbering import strip_frappe_standard_numbering
        html = strip_frappe_standard_numbering(html)
    return inject_typography(_with_browser_numbering(html, doc.doctype, name),
                             doc.doctype, name)
