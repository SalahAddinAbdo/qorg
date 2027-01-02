"""Real Chromium printing regressions. Runs with or without a Frappe bench."""
from pathlib import Path
import os
import re
from playwright.sync_api import sync_playwright, expect

ORIGIN = "http://qorg-ci.localhost:8000"


def verify_physical_page_numbers(context, output):
    """Test automatic sheet counting using the real Chromium PDF output."""
    from io import BytesIO
    from pypdf import PdfReader

    page = context.new_page()
    url = ORIGIN + "/printview?ci_numbering_probe=1"
    fixture = """<!doctype html><html lang="en"><head>
    <style>@page { size: A4; margin: 12mm; }
    body { margin: 0; } section:not(:last-child) { break-after: page; }</style>
    </head><body><div class="print-format">
    <section>First sheet</section><section>Second sheet</section>
    <section>Third sheet</section></div></body></html>"""
    try:
        page.route(url, lambda route: route.fulfill(content_type="text/html", body=fixture))
        page.goto(url)
        page.add_script_tag(path=str(Path(__file__).resolve().parents[1] /
                                     "public/js/browser_print_page_numbering_v3.js"))
        page.wait_for_timeout(150)  # Let the initial context-free probe refresh settle.
        config = {"enabled": True, "show_first_page": True, "position": "Bottom Center",
                  "anchor": "Page Edge", "format": "Page Number of Total", "language": "English",
                  "page_size": "A4", "page_top_margin": 12, "page_bottom_margin": 12}
        for show_first in (True, False):
            page.wait_for_timeout(150)  # Drain any afterprint refresh from the previous PDF.
            page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)",
                          {**config, "show_first_page": show_first})
            assert page.locator("#qorg-native-print-page-counters").count() == 1
            pdf = page.pdf(prefer_css_page_size=True, display_header_footer=False)
            (output / f"physical-page-numbers-{show_first}.pdf").write_bytes(pdf)
            sheets = PdfReader(BytesIO(pdf)).pages
            assert len(sheets) == 3, len(sheets)
            for index, sheet in enumerate(sheets, 1):
                content = sheet.extract_text()
                expected = f"Page {index} of 3"
                assert (expected in content) == (show_first or index > 1), content
                assert "Page 1 of 1" not in content, content
            print(f"PASS: physical Chromium PDF pages, first-page visibility={show_first}", flush=True)
    finally:
        page.close()


def verify_repeated_letterhead(context, output):
    """Real Chromium PDF, automatic table pagination, fixed customer footer."""
    from io import BytesIO
    from pypdf import PdfReader

    rows = "".join(f"<tr><td>CI-ROW-{i:03d}</td><td>Automatic table content</td></tr>"
                   for i in range(1, 111))
    header = '<div class="letter-head-container"><div class="letter-head">CI REPEATED HEADER</div></div>'
    footer = ('<div id="footer-html" class="visible-pdf"><div class="letter-head-footer">'
              '<div style="position:fixed;bottom:0;left:0;width:100%;height:10mm">CI REPEATED FOOTER</div>'
              '</div><p class="text-center small page-number visible-pdf">Page <span class="page"></span> of <span class="topage"></span></p></div>')
    fixture = ("""<!doctype html><html lang="en"><head><style>
    @page {size:A4; margin:12mm}
    body{margin:0;font:12px Arial}.print-format{width:100%}
    .letter-head{height:16mm;background:#eee}
    .page-number.visible-pdf{display:none}table{border-collapse:collapse;width:100%}
    th,td{height:8mm;border:1px solid #999}thead{display:table-header-group}tr{break-inside:avoid}
    </style></head><body><div id="qorg-browser-letterhead-policy" data-repeat="1" data-no-letterhead="0" hidden></div>
    <div class="print-format"><div class="print-page">""" + header +
        "<table><thead><tr><th>Row</th><th>Details</th></tr></thead><tbody>" + rows +
        "</tbody></table></div>" + footer + "</div></body></html>")
    config = {"enabled": True, "show_first_page": True, "position": "Bottom Center",
              "anchor": "Above Footer", "format": "Page Number of Total", "language": "English",
              "page_size": "A4", "page_top_margin": 12, "page_bottom_margin": 12,
              "footer_reserve_height": 12, "footer_gap": 3, "safe_edge_margin": 3,
              "repeat_header_footer": True}
    for variant in ("automatic", "manual-break", "numbering-off", "no-native-counter", "nonfixed-footer", "repeat-off", "repeat-off-manual", "repeat-on-stale-marker"):
        page = context.new_page()
        url = ORIGIN + "/printview?ci_letterhead_probe=" + variant
        try:
            markup = fixture
            if variant in ("manual-break", "repeat-off-manual"):
                # Existing explicit pages can include their own Letter Head.
                # The print runtime must not repeat AND retain that copy.
                markup = fixture.replace("</tbody></table></div>",
                    "</tbody></table></div><div style='break-before:page' class='print-page'>" +
                    header + "<p>CI MANUAL BREAK CONTENT</p></div>")
            if variant == "nonfixed-footer":
                markup = markup.replace("position:fixed;bottom:0;left:0;", "")
            if variant == "repeat-on-stale-marker":
                markup = markup.replace('data-repeat="1"', 'data-repeat="0"')
            repeat = not variant.startswith("repeat-off")
            page.route(url, lambda route: route.fulfill(content_type="text/html", body=markup))
            page.goto(url)
            page.add_script_tag(path=str(Path(__file__).resolve().parents[1] /
                                         "public/js/browser_print_page_numbering_v3.js"))
            page.add_style_tag(path=str(Path(__file__).resolve().parents[1] /
                                        "public/css/browser_print_page_numbering_v3.css"))
            page.wait_for_timeout(150)
            if variant == "no-native-counter":
                # Deliberately disable the replacement capability. The app
                # must retain its own visible overlay, never hide it blindly.
                page.evaluate("() => Object.defineProperty(window,'CSSMarginRule',{value:undefined,configurable:true})")
            page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)",
                          {**config, "enabled": variant != "numbering-off", "repeat_header_footer": repeat})
            assert page.locator(".qorg-repeated-letterhead").count() == (2 if repeat else 0)
            original_footer = page.locator(".print-format .letter-head-footer").filter(has_text="CI REPEATED FOOTER")
            assert original_footer.count() >= 1
            if variant == "no-native-counter":
                assert page.locator("#qorg-native-print-page-counters").count() == 0
                assert page.locator(".qorg-browser-page-number").count() > 0
                expect(page.locator(".qorg-browser-page-number").first).to_be_visible()
                print("PASS: QOrg number retained when no native counter exists", flush=True)
                continue
            if variant == "numbering-off":
                assert page.locator("#qorg-native-print-page-counters").count() == 0
            else:
                assert page.locator("#qorg-native-print-page-counters").count() == 1
                # Even a long logical page must keep its screen preview number.
                expect(page.locator(".qorg-browser-page-number").first).to_be_visible()
            # Keep diagnostics with CI evidence for customer-specific print CSS.
            page.emulate_media(media="print")
            geometry = page.locator(".qorg-repeated-letterhead").evaluate_all("""nodes => nodes.map(node => {
                const css = getComputedStyle(node), rect = node.getBoundingClientRect();
                return {text:node.textContent.trim(),position:css.position,top:css.top,bottom:css.bottom,
                        height:rect.height,display:css.display,visibility:css.visibility};
            })""")
            print(f"Letterhead print geometry {variant}: {geometry}", flush=True)
            # Keep print media active; screen emulation would bypass the page rules.
            pdf = page.pdf(prefer_css_page_size=True, display_header_footer=False)
            (output / f"letterhead-{variant}.pdf").write_bytes(pdf)
            sheets = PdfReader(BytesIO(pdf)).pages
            assert len(sheets) >= 3, len(sheets)
            combined = ""
            for index, sheet in enumerate(sheets, 1):
                content = sheet.extract_text()
                combined += content
                if repeat:
                    assert content.count("CI REPEATED HEADER") == 1, (variant, index, content)
                    assert content.count("CI REPEATED FOOTER") == 1, (variant, index, content)
                if variant != "numbering-off":
                    assert content.count(f"Page {index} of {len(sheets)}") == 1, content
                else:
                    assert not re.search(r"Page \d+ of \d+", content), content
            if not repeat:
                assert combined.count("CI REPEATED HEADER") == 1, (variant, combined)
                assert combined.count("CI REPEATED FOOTER") == 1, (variant, combined)
            for index in range(1, 111):
                assert combined.count(f"CI-ROW-{index:03d}") == 1, index
            if variant in ("manual-break", "repeat-off-manual"):
                assert combined.count("CI MANUAL BREAK CONTENT") == 1
            print(f"PASS: physical letterhead repetition {variant}, {len(sheets)} sheets without row loss", flush=True)
        finally:
            page.close()


def main():
    output = Path(os.environ.get("QORG_UI_EVIDENCE_DIR", "print-evidence"))
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width":1440,"height":1000})
        try:
            verify_physical_page_numbers(context, output)
            verify_repeated_letterhead(context, output)
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()

