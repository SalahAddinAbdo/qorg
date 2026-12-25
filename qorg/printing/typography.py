"""QOrg print typography policy for standard, custom and managed print views."""
from __future__ import annotations

import json
import re
from urllib.parse import quote

import frappe

_MARKER = 'data-qorg-print-typography="1"'
_SAFE = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{0,60}$")


def resolve_fonts(doctype=None, print_format=None):
    """Exact Print Format > generic DocType > Print Settings global defaults."""
    if not frappe.db.exists("DocType", "Print Settings"):
        return {"ar": "", "en": ""}
    settings = frappe.get_single("Print Settings")
    result = {"ar": settings.get("qorg_print_font_ar") or "",
              "en": settings.get("qorg_print_font_en") or ""}
    matches = [r for r in (settings.get("qorg_rules") or [])
               if r.enabled and r.document_type == doctype]
    exact = sorted((r for r in matches if print_format and r.target_print_format == print_format),
                   key=lambda r: r.idx)
    generic = sorted((r for r in matches if not r.target_print_format), key=lambda r: r.idx)
    rule = (exact or generic or [None])[0]
    if rule:
        for lang, field in (("ar", "qorg_print_font_ar"), ("en", "qorg_print_font_en")):
            result[lang] = rule.get(field) or result[lang]
    return {key: value.strip() if isinstance(value, str) and _SAFE.fullmatch(value.strip()) else ""
            for key, value in result.items()}


def typography_style(doctype=None, print_format=None, *, fonts=None):
    fonts = fonts if fonts is not None else resolve_fonts(doctype, print_format)
    ar, en = fonts["ar"], fonts["en"]
    if not (ar or en):
        return ""
    imports = []
    for family in dict.fromkeys((ar, en)):
        if family and family not in ("Almarai", "Arial", "DejaVu Sans"):
            imports.append('@import url("https://fonts.googleapis.com/css2?family=%s:wght@400;700&display=swap");' % quote(family))
    if "Almarai" in (ar, en):
        for weight in (300, 400, 700, 800):
            for subset, unicode in (("arabic", "U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF"),
                                    ("latin", "U+0000-024F")):
                imports.append("@font-face{font-family:'Almarai';src:url('/assets/qorg/fonts/Almarai-%s-%s.woff2') format('woff2');font-weight:%s;unicode-range:%s;}" % (weight, subset, weight, unicode))
    arabic = json.dumps(ar or en or "Arial")
    english = json.dumps(en or ar or "Arial")
    # Restrict changes to print document text; do not touch icons or unrelated Desk UI.
    css = (".print-format, .official-memo, .universal-print{font-family:" + english + "," + arabic + ",Arial,sans-serif !important;}"
           ".print-format:lang(ar), .official-memo[lang=ar], .universal-print:lang(ar){font-family:" + arabic + "," + english + ",Arial,sans-serif !important;}"
           ".official-memo .memo-body p,.official-memo .memo-body div,.official-memo .memo-body li{font-family:inherit !important;}")
    return '<style ' + _MARKER + '>' + '\n'.join(imports) + '\n' + css + '</style>'


def inject_typography(html, doctype=None, print_format=None):
    """Idempotent HTML injection for Frappe's /printview response."""
    if not html or _MARKER in html:
        return html
    style = typography_style(doctype, print_format)
    return (style + '\n' + html) if style else html


@frappe.whitelist()
def get_preview_typography(doctype=None, print_format=None):
    """Return only resolved CSS, not the Print Settings document or rule rows."""
    if not doctype or not frappe.db.exists("DocType", doctype):
        return {"css": "", "fonts": {"ar": "", "en": ""}}
    # A user must be allowed to read this document type before retrieving its print policy.
    if not frappe.has_permission(doctype, "read"):
        frappe.throw("Not permitted", frappe.PermissionError)
    fonts = resolve_fonts(doctype, print_format)
    return {"css": typography_style(fonts=fonts), "fonts": fonts}
