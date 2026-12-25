from __future__ import annotations
import re
from urllib.parse import urlparse, parse_qs
import frappe
from qorg.qorg.design_system.service import get_local_font_faces

@frappe.whitelist()
def get_print_font_options():
    """Read the same configured and packaged font families used by QOrg design settings."""
    if not frappe.has_permission("Print Settings", "read"):
        frappe.throw("Not permitted", frappe.PermissionError)
    settings = frappe.get_single("Q Org Design System Settings")
    families = {"ar": {"Almarai", "Noto Sans Arabic", "Arial"},
                "en": {"Inter", "Arial"}}
    for face in get_local_font_faces():
        family = str(face.get("family") or "")
        subset = face.get("subset") or "all"
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,60}", family):
            for lang in ("ar", "en"):
                if subset in ("all", "arabic" if lang == "ar" else "latin"):
                    families[lang].add(family)
    for lang, field in (("ar", "arabic_font_family"), ("en", "primary_font_family")):
        family = str(settings.get(field) or "").split(",", 1)[0].strip().strip("\"'")
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,60}", family):
            families[lang].add(family)
    # The Design System can persist multiple Google families in one CSS2 URL.
    # Include those saved families without querying or trusting arbitrary URLs.
    stylesheet = str(settings.get("font_stylesheet_url") or "").strip()
    parsed = urlparse(stylesheet)
    if parsed.scheme == "https" and parsed.netloc == "fonts.googleapis.com" and parsed.path.startswith("/css2"):
        for entry in parse_qs(parsed.query).get("family", []):
            family = entry.split(":", 1)[0].replace("+", " ").strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,60}", family):
                # The stylesheet does not encode a reliable language tag;
                # offer it in both lists and let the user decide.
                families["ar"].add(family)
                families["en"].add(family)
    # A family can contain both Arabic and Latin glyphs (e.g. Almarai).
    # Both Select fields must accept the same available family names.
    all_families = families["ar"] | families["en"]
    return {lang: sorted(all_families, key=str.casefold) for lang in families}
