from __future__ import annotations
import re
from urllib.parse import urlparse, parse_qs
import frappe
from qorg.qorg.design_system.service import SETTINGS, get_local_font_faces

@frappe.whitelist()
def get_print_font_options():
    """Read the same configured and packaged font families used by QOrg design settings."""
    if not frappe.has_permission("Print Settings", "read"):
        frappe.throw("Not permitted", frappe.PermissionError)
    return available_print_fonts(print_settings=frappe.get_single("Print Settings"))


def available_print_fonts(settings=None, print_settings=None):
    settings = settings if settings is not None else frappe.get_single(SETTINGS)
    families = {"ar": {"Almarai", "Noto Sans Arabic", "Arial", "Cairo", "DejaVu Sans"},
                "en": {"Inter", "Arial", "DejaVu Sans"}}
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
    # Preserve already selected valid names even if a source is later changed.
    if print_settings is not None:
        for item in [print_settings, *(print_settings.get("qorg_rules") or [])]:
            for lang in ("ar", "en"):
                family = str(item.get("qorg_print_font_" + lang) or "").strip()
                if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,60}", family):
                    families[lang].add(family)
    # Mixed-language print formats may deliberately use either family.
    all_families = families["ar"] | families["en"]
    return {lang: sorted(all_families, key=str.casefold) for lang in families}
