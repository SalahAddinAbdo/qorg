from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.utils import cint, flt
from qorg.printing.rule_selection import select_print_rule

SAFE_SELECTOR = re.compile(r"^[#.a-zA-Z0-9_\- ,>+~:()\[\]=\"\']{0,240}$")


def _value(value, global_value):
    return global_value if value in (None, "", "Use Global") else value


def _clamp(value, low, high):
    return max(low, min(high, flt(value)))


def _number_or_default(value, default):
    return default if value in (None, "") else flt(value)


def _row_values(row, defaults):
    custom = row and row.page_number_mode not in (None, "", "Use Global")
    enabled = defaults["enabled"] if not custom else row.page_number_mode == "Show"
    adjustment = row and row.position_adjustment_mode == "Custom"
    selector = (row.page_container_selector or "").strip() if row else ""
    if selector and (
        not SAFE_SELECTOR.fullmatch(selector) or selector in ("html", "body", "*")
    ):
        frappe.throw(_("Invalid page container selector."))

    unit = _value(row.offset_unit if adjustment else None, defaults["offset_unit"])
    low, high = (-20, 20) if unit == "%" else (-30, 30)

    position = _value(row.page_number_position if row else None, defaults["position"])
    anchor = _value(row.page_number_anchor if row else None, defaults["anchor"])
    if position not in ("Top Left", "Top Center", "Top Right", "Bottom Left", "Bottom Center", "Bottom Right"):
        position = "Bottom Center"
    # An inherited anchor may be incompatible with a format-specific position.
    if anchor not in ("Automatic", "Page Edge",
                      "Below Header" if position.startswith("Top") else "Above Footer"):
        anchor = "Automatic"

    return {
        "enabled": enabled,
        "repeat_header_footer": defaults["repeat_header_footer"],
        "position": position,
        "anchor": anchor,
        "format": _value(
            row.page_number_format if row else None, defaults["format"]
        ),
        "language": _value(
            row.page_number_language if row else None, defaults["language"]
        ),
        "font_size": int(
            _clamp(
                row.page_number_font_size
                if row and row.page_number_font_size
                else defaults["font_size"],
                8,
                24,
            )
        ),
        "show_first_page": defaults["show_first_page"]
        if not row or row.page_number_first_page in (None, "", "Use Global")
        else row.page_number_first_page == "Yes",
        "offset_unit": unit,
        "horizontal_offset": _clamp(
            row.horizontal_offset if adjustment else defaults["horizontal_offset"],
            low,
            high,
        ),
        "vertical_offset": _clamp(
            row.vertical_offset if adjustment else defaults["vertical_offset"],
            low,
            high,
        ),
        "safe_edge_margin": _clamp(
            row.safe_edge_margin if adjustment else defaults["safe_edge_margin"],
            0,
            15,
        ),
        "footer_reserve_height": defaults["footer_reserve_height"],
        "footer_gap": defaults["footer_gap"],
        "page_size": defaults["page_size"],
        "page_orientation": defaults["page_orientation"],
        "page_top_margin": defaults["page_top_margin"],
        "page_bottom_margin": defaults["page_bottom_margin"],
        "printable_page_height": defaults["printable_page_height"],
        "custom_page_width": defaults["custom_page_width"],
        "selector": selector,
        "interpretation": row.page_break_interpretation
        if row and row.page_break_interpretation
        else "Automatic",
    }


@frappe.whitelist()
def get_effective_settings(doctype=None, print_format=None):
    settings = frappe.get_single("Print Settings")
    defaults = {
        "enabled": bool(cint(settings.get("qorg_enable_browser_page_numbers"))),
        "repeat_header_footer": bool(cint(settings.get("repeat_header_footer"))),
        "position": settings.get("qorg_default_page_number_position")
        or "Bottom Center",
        "anchor": settings.get("qorg_default_page_number_anchor") or "Automatic",
        "format": settings.get("qorg_default_page_number_format")
        or "Page Number of Total",
        "language": settings.get("qorg_default_page_number_language")
        or "Automatic",
        "font_size": cint(settings.get("qorg_default_page_number_font_size")) or 10,
        "show_first_page": bool(
            cint(settings.get("qorg_default_page_number_first_page"))
        ),
        "offset_unit": settings.get("qorg_default_offset_unit") or "mm",
        "horizontal_offset": flt(settings.get("qorg_default_horizontal_offset")),
        "vertical_offset": flt(settings.get("qorg_default_vertical_offset")),
        "safe_edge_margin": _clamp(
            _number_or_default(settings.get("qorg_default_safe_edge_margin"), 3), 0, 15
        ),
        "footer_reserve_height": _clamp(
            _number_or_default(settings.get("qorg_default_footer_reserve_height"), 12), 0, 40
        ),
        "footer_gap": _clamp(
            _number_or_default(settings.get("qorg_default_page_number_footer_gap"), 3), 0, 15
        ),
        "page_size": settings.get("qorg_default_page_size") or "A4",
        "page_orientation": settings.get("qorg_default_page_orientation") or "Portrait",
        "page_top_margin": _clamp(
            _number_or_default(settings.get("qorg_default_page_top_margin"), 10), 0, 100
        ),
        "page_bottom_margin": _clamp(
            _number_or_default(settings.get("qorg_default_page_bottom_margin"), 10), 0, 100
        ),
        "custom_page_width": _clamp(_number_or_default(settings.get("pdf_page_width"), 210) or 210, 50, 500),
        "printable_page_height": _clamp(
            _number_or_default(settings.get("qorg_default_printable_page_height"), 277),
            100,
            500,
        ),
    }
    if doctype and not print_format:
        # Native preview may omit format when the DocType has a default.
        # Do not mistake the default format for a generic rule.
        print_format = frappe.db.get_value("DocType", doctype, "default_print_format") or "Standard"
    row = select_print_rule(settings, doctype, print_format)
    return _row_values(row, defaults)
