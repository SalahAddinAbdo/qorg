"""Classic Chrome PDF numbering using Frappe's native header/footer counters.

The engine renders a separate header/footer PDF and fills .page/.topage
after counting physical body pages. Do not run the browser preview script
in that separate renderer or let its @page counters print a second number.
"""
from __future__ import annotations

from bs4 import BeautifulSoup


def strip_frappe_standard_numbering(html):
    """Remove only the built-in classic Standard footer counter.

    Letterhead-specific custom counters and arbitrary elements are untouched.
    """
    if "page-number" not in (html or ""):
        return html
    soup = BeautifulSoup(html, "html.parser")
    changed = False
    for node in soup.select("p.text-center.small.page-number.visible-pdf"):
        if node.select_one(":scope > span.page") and node.select_one(":scope > span.topage"):
            node.decompose()
            changed = True
    return str(soup) if changed else html


def apply_native_pdf_numbering(html, config, language="en"):
    soup = BeautifulSoup(strip_frappe_standard_numbering(html) or "", "html.parser")
    # Respect explicitly authored letterhead page placeholders; do not replace
    # unrelated customized HTML. Frappe already uses these as its source.
    for header in soup.find_all(id=["header-html", "footer-html"]):
        if header.select_one(".page, .topage"):
            return html

    position = config["position"].lower().split()
    top = position[0] == "top"
    align = position[1]
    edge = "top" if top else "bottom"
    anchor = config["anchor"]
    if anchor == "Automatic":
        anchor = "Below Header" if top else "Above Footer"
    target_id = "header-html" if top else "footer-html"
    target = soup.find(id=target_id)
    if not target:
        target = soup.new_tag("div", id=target_id)
        soup.append(target)

    if not config["enabled"]:
        # Frappe's _add_page_number skips an existing native counter. A zero
        # height sentinel suppresses its independent Print Format setting.
        hidden = soup.new_tag("span", attrs={"class": "page", "style": "display:none!important"})
        target.append(hidden)
        return str(soup)

    safe = float(config["safe_edge_margin"])
    size = float(config["font_size"])
    sizes = {"A3": (297, 420), "A4": (210, 297), "A5": (148, 210),
             "LETTER": (215.9, 279.4), "LEGAL": (215.9, 355.6), "TABLOID": (279.4, 431.8)}
    w, h = sizes.get(config["page_size"].upper(), (210, config["printable_page_height"]))
    if config["page_orientation"] == "Landscape":
        w, h = h, w
    x, y = float(config["horizontal_offset"]), float(config["vertical_offset"])
    if config["offset_unit"] == "%":
        x, y = x * w / 100, y * h / 100
    left = max(safe, safe + (x if align == "left" else 2 * x if align == "center" else 0))
    right = max(safe, safe - (x if align == "right" else 2 * x if align == "center" else 0))
    if anchor == "Above Footer":
        footer_content = soup.new_tag("div", attrs={"style":
            f"min-height:{float(config['footer_reserve_height']):g}mm;display:flow-root"})
        for child in list(target.contents):
            footer_content.append(child.extract())
        target.append(footer_content)
    gap = float(config["footer_gap"]) if anchor == "Above Footer" else safe
    # Anchor relative to the actual header/footer contents; native Chrome
    # measures their height, so a long letterhead cannot overlap the number.
    near = max(0, gap + (y if top else -y))
    far = max(safe, safe + (-y if top else y))
    padding_top, padding_bottom = (near, far) if top else (far, near)
    arabic = config["language"] == "Arabic" or (
        config["language"] == "Automatic" and str(language).lower().startswith("ar"))
    cls = "qorg-native-pdf-number"
    if not config["show_first_page"]:
        cls += " qorg-native-pdf-hide-first"
    node = soup.new_tag("div", attrs={"class": cls,
        "dir": "rtl" if arabic else "ltr",
        "style": f"text-align:{align}!important;font-size:{size:g}px!important;line-height:1.2;font-weight:600;"
                 f"padding:{padding_top:g}mm {right:g}mm {padding_bottom:g}mm {left:g}mm;"
                 "box-sizing:border-box;white-space:nowrap;display:block;"})
    fmt = config["format"]
    if fmt in ("Page Number", "Page Number of Total"):
        node.append("الصفحة " if arabic else "Page ")
    node.append(soup.new_tag("span", attrs={"class": "page"}))
    if fmt in ("Number of Total", "Page Number of Total"):
        node.append(" / " if fmt == "Number of Total" else " من " if arabic else " of ")
        node.append(soup.new_tag("span", attrs={"class": "topage"}))
    # Page Edge is the outer side; Below Header / Above Footer is the inner side.
    if (top and anchor == "Page Edge") or (not top and anchor == "Above Footer"):
        target.insert(0, node)
    else:
        target.append(node)
    if not config["show_first_page"]:
        style = soup.new_tag("style")
        style.string = ".wrapper:first-child .qorg-native-pdf-hide-first{visibility:hidden!important}"
        soup.insert(0, style)
    return str(soup)
