"""QOrg print typography policy for standard, custom and managed print views."""
from __future__ import annotations

import json
import re
from urllib.parse import quote

import frappe
from qorg.printing.rule_selection import select_print_rule

_MARKER = 'data-qorg-print-typography="1"'
_SAFE = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{0,60}$")

def is_valid_font_family(value):
    return isinstance(value, str) and bool(_SAFE.fullmatch(value.strip()))


def packaged_font_faces():
    """One source for all locally installed, allowlisted font assets."""
    from qorg.qorg.design_system.service import get_local_font_faces
    formats = {".woff2": "woff2", ".woff": "woff", ".ttf": "truetype", ".otf": "opentype"}
    ranges = {"arabic": "U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF",
              "latin": "U+0000-024F"}
    declarations = {}
    for face in get_local_font_faces():
        family, url, weight = face.get("family"), face.get("url"), face.get("weight")
        if not is_valid_font_family(family) or not isinstance(url, str):
            continue
        if not re.fullmatch(r"/assets/qorg/fonts/[A-Za-z0-9_.-]+\.(woff2|woff|ttf|otf)", url, re.I):
            continue
        if not isinstance(weight, int) or not 100 <= weight <= 900:
            continue
        subset = ranges.get(face.get("subset"))
        css = ("@font-face{font-family:" + json.dumps(family) + ";src:url(" + json.dumps(url)
               + ") format(" + json.dumps(formats["." + url.rsplit(".", 1)[1].lower()])
               + ");font-weight:" + str(weight) + ";font-style:normal;"
               + ("unicode-range:" + subset + ";" if subset else "") + "}")
        declarations.setdefault(family, []).append(css)
    return declarations


def resolve_fonts(doctype=None, print_format=None):
    """Exact Print Format > generic DocType > Print Settings global defaults."""
    if not frappe.db.exists("DocType", "Print Settings"):
        return {"ar": "", "en": ""}
    settings = frappe.get_single("Print Settings")
    result = {"ar": settings.get("qorg_print_font_ar") or "",
              "en": settings.get("qorg_print_font_en") or ""}
    rule = select_print_rule(settings, doctype, print_format)
    if rule:
        for lang, field in (("ar", "qorg_print_font_ar"), ("en", "qorg_print_font_en")):
            result[lang] = rule.get(field) or result[lang]
    return {key: value.strip() if is_valid_font_family(value) else ""
            for key, value in result.items()}


def typography_style(doctype=None, print_format=None, *, fonts=None):
    fonts = fonts if fonts is not None else resolve_fonts(doctype, print_format)
    ar, en = fonts["ar"], fonts["en"]
    if not (ar or en):
        return ""
    imports = []
    local = packaged_font_faces()
    selected = tuple(dict.fromkeys((ar, en)))
    for family in selected:
        if is_valid_font_family(family) and family not in local and family not in ("Arial", "DejaVu Sans"):
            imports.append('@import url("https://fonts.googleapis.com/css2?family=%s:wght@400;700&display=swap");' % quote(family))
    for family in selected:
        imports.extend(local.get(family, []))
    arabic = json.dumps(ar or en or "Arial")
    english = json.dumps(en or ar or "Arial")
    # Restrict changes to print document text; do not touch icons or unrelated Desk UI.
    css = (".print-format, .print-format-doc, .official-memo, .universal-print{font-family:" + english + "," + arabic + ",Arial,sans-serif !important;}"
           ".print-format:lang(ar), .print-format-doc:lang(ar), .print-format-doc [lang|=ar], .official-memo:lang(ar), .universal-print:lang(ar), .print-format [lang|=ar]{font-family:" + arabic + "," + english + ",Arial,sans-serif !important;}"
           ".print-format [lang|=en], .print-format-doc [lang|=en]{font-family:" + english + "," + arabic + ",Arial,sans-serif !important;}"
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
