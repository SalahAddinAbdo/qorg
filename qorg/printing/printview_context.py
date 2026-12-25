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
