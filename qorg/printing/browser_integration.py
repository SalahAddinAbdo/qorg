"""Attach QOrg policy to both classic fragments and full builder documents.

No Print Format record is modified here; the resolved native renderer remains
responsible for the document and its permission checks.
"""
from __future__ import annotations

import re

import frappe
from frappe.utils import cint

from qorg.printing.provisioning import _with_browser_numbering, _browser_numbering_bootstrap, upgrade_numbering_asset_urls
from qorg.printing.typography import inject_typography, typography_style

_BODY = re.compile(r"<body\b[^>]*>", re.I)
_HEAD = re.compile(r"<head\b[^>]*>", re.I)
_CONTEXT = re.compile(r'<div id="qorg-browser-print-context"[^>]*></div>')


def attach_browser_policy(html, doctype, print_format, *, repeat=None, no_letterhead=None):
    if not html:
        return html
    html = upgrade_numbering_asset_urls(html)
    body = _BODY.search(html)
    if not body:
        return inject_typography(_with_browser_numbering(html, doctype, print_format), doctype, print_format)
    # The builder emits a complete HTML document. Prepending a div before its
    # DOCTYPE puts Chromium in quirks mode and can move the head/body.
    marker = _browser_numbering_bootstrap(doctype, print_format)
    if repeat is not None and 'id="qorg-browser-letterhead-policy"' not in html:
        marker += (f'<div id="qorg-browser-letterhead-policy" data-repeat="{cint(repeat)}" '
                   f'data-no-letterhead="{cint(no_letterhead)}" hidden></div>')
    if _CONTEXT.search(html):
        context = marker.split("\n", 1)[0]
        html = _CONTEXT.sub(lambda _: context, html, count=1)
        if repeat is not None and 'id="qorg-browser-letterhead-policy"' not in html:
            extra = marker[marker.index('<div id="qorg-browser-letterhead-policy"'):]
            html = _BODY.sub(lambda match: match.group(0) + extra, html, count=1)
    else:
        html = _BODY.sub(lambda match: match.group(0) + marker, html, count=1)
    if 'data-qorg-print-typography="1"' not in html:
        css = typography_style(doctype, print_format)
        if css:
            html = _HEAD.sub(lambda match: match.group(0) + css, html, count=1)
    return html


@frappe.whitelist()
def get_html_and_style(doc: str | dict, name: str | None = None, print_format: str | None = None,
                       no_letterhead: bool | None = None, letterhead: str | None = None,
                       trigger_print: bool = False, style: str | None = None, settings: str | dict | None = None):
    """Extend the authorized native preview response, including builder HTML."""
    from frappe.www.printview import get_html_and_style as native_preview, resolve_print_format

    result = native_preview(doc=doc, name=name, print_format=print_format,
                            no_letterhead=no_letterhead, letterhead=letterhead,
                            trigger_print=trigger_print, style=style, settings=settings)
    if not result.get("html"):
        return result
    # Only resolve identity AFTER native authorization/render has succeeded.
    doctype = doc if isinstance(doc, str) and isinstance(name, str) else frappe.parse_json(doc).get("doctype")
    if not doctype:
        return result
    resolved, _ = resolve_print_format(print_format, frappe.get_meta(doctype))
    effective_name = getattr(resolved, "name", None) or "Standard"
    repeat = frappe.db.get_single_value("Print Settings", "repeat_header_footer")
    result["html"] = attach_browser_policy(result["html"], doctype, effective_name,
                                           repeat=repeat, no_letterhead=no_letterhead)
    return result
