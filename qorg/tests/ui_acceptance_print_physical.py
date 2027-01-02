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



def verify_numbering_settings_matrix(context, output):
    """Validate exact number content + geometry on actual physical PDF sheets."""
    from io import BytesIO
    from pypdf import PdfReader
    page = context.new_page()
    url = ORIGIN + "/printview?ci_numbering_matrix=1"
    fixture = """<!doctype html><html lang="en"><head><style>
    body{margin:0;font:12px Arial}.print-format{width:100%}
    section:not(:last-child){break-after:page}
    </style></head><body><div class="print-format"><section>CI FIRST</section>
    <section>CI SECOND</section></div></body></html>"""
    base = {"enabled": True, "show_first_page": True, "position": "Bottom Center",
            "anchor": "Page Edge", "format": "Page Number of Total", "language": "English",
            "page_size": "A4", "page_orientation": "Portrait", "page_top_margin": 12,
            "page_bottom_margin": 12, "safe_edge_margin": 3, "font_size": 10,
            "repeat_header_footer": False}
    last_css = ""
    def render(label, **changes):
        nonlocal last_css
        page.wait_for_timeout(120)
        page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)", {**base, **changes})
        last_css = page.locator("#qorg-native-print-page-counters").text_content()
        pdf = page.pdf(prefer_css_page_size=True, display_header_footer=False)
        (output / ("numbering-matrix-" + label + ".pdf")).write_bytes(pdf)
        sheets = PdfReader(BytesIO(pdf)).pages
        assert len(sheets) == 2, (label, len(sheets))
        return sheets
    def positions(sheet, label="Page"):
        boxes = []
        def visitor(text, cm, tm, font, size):
            if label not in text:
                return
            x = tm[4]*cm[0] + tm[5]*cm[2] + cm[4]
            y = tm[4]*cm[1] + tm[5]*cm[3] + cm[5]
            boxes.append((x, y, size * abs(cm[0])))
        sheet.extract_text(visitor_text=visitor)
        assert boxes, (label, sheet.extract_text())
        return boxes[0]
    try:
        page.route(url, lambda route: route.fulfill(content_type="text/html", body=fixture))
        page.goto(url)
        page.add_script_tag(path=str(Path(__file__).resolve().parents[1] /
                                     "public/js/browser_print_page_numbering_v3.js"))
        # Chromium implementation probe: these rules can position a margin
        # counter on the inner side of a repeated header/footer, if supported.
        probe = context.new_page()
        try:
            probe.set_content("<div>CI PROBE</div>")
            for declaration in ("", "transform:translateY(30mm);", "position:relative;top:30mm;", "margin-top:30mm;margin-bottom:-30mm;"):
                probe.evaluate("""decl => {
                    document.querySelector('#probe')?.remove();
                    const style=document.createElement('style'); style.id='probe';
                    style.textContent='@page{size:A4;margin:12mm;@top-center{content:"Page Probe";font-size:12px;vertical-align:top;'+decl+'}}';
                    document.head.append(style);
                }""", declaration)
                sheet = PdfReader(BytesIO(probe.pdf(prefer_css_page_size=True))).pages[0]
                print("Margin-box placement probe", declaration, positions(sheet), flush=True)
        finally:
            probe.close()
        points = {}
        for side in ("Top", "Bottom"):
            for alignment in ("Left", "Center", "Right"):
                position = side + " " + alignment
                sheets = render(position.replace(" ", "-"), position=position)
                for index, sheet in enumerate(sheets, 1):
                    assert f"Page {index} of 2" in sheet.extract_text()
                points[position] = positions(sheets[0])
            assert points[side+" Left"][0] < points[side+" Center"][0] < points[side+" Right"][0], points
        assert points["Top Center"][1] > points["Bottom Center"][1], points
        for fmt, expected in (("Number", "1"), ("Number of Total", "1 / 2"),
                              ("Page Number", "Page 1"), ("Page Number of Total", "Page 1 of 2")):
            sheets = render(fmt.replace(" ", "-"), format=fmt)
            text = sheets[0].extract_text().replace("CI FIRST", "").strip()
            assert text == expected, (fmt, text)
        sheets = render("Arabic", language="Arabic")
        assert "1" in sheets[0].extract_text() and "2" in sheets[0].extract_text()
        assert "الصفحة" in last_css and "direction:rtl" in last_css, last_css
        bigger = positions(render("font-size", font_size=22)[0])
        assert bigger[2] > points["Bottom Center"][2] * 1.5, (bigger, points)
        shifted = positions(render("offset-mm", horizontal_offset=15, vertical_offset=-5)[0])
        assert shifted[0] > points["Bottom Center"][0] + 20 and shifted[1] > points["Bottom Center"][1] + 5, (shifted, points)
        percent = positions(render("offset-percent", offset_unit="%", horizontal_offset=5, vertical_offset=-3)[0])
        assert percent[0] > points["Bottom Center"][0] + 10 and percent[1] > points["Bottom Center"][1] + 10, (percent, points)
        safe = positions(render("safe-edge", safe_edge_margin=9)[0])
        assert safe[1] > points["Bottom Center"][1] + 10, (safe, points)
        landscape = render("landscape", page_size="A5", page_orientation="Landscape")[0]
        assert abs(float(landscape.mediabox.width) - 210*72/25.4) < 3
        assert abs(float(landscape.mediabox.height) - 148*72/25.4) < 3
        custom = render("custom", page_size="Custom", custom_page_width=170, printable_page_height=200,
                        page_top_margin=16, page_bottom_margin=19)[0]
        assert abs(float(custom.mediabox.width) - 170*72/25.4) < 3
        assert abs(float(custom.mediabox.height) - 235*72/25.4) < 3
        print("PASS: physical numbering six positions, four formats, Arabic, font size, mm/percent offsets, safe edge, paper geometry", flush=True)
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
    for variant in ("automatic", "manual-break", "numbering-off", "no-native-counter", "nonfixed-footer", "repeat-off", "repeat-off-manual", "repeat-on-stale-marker", "below-header", "edge-top", "edge-bottom", "css-fixed-footer", "repeat-off-css-fixed", "repeat-off-numbering-off", "no-letterhead"):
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
            if variant in ("nonfixed-footer", "css-fixed-footer", "repeat-off-css-fixed"):
                markup = markup.replace("position:fixed;bottom:0;left:0;", "")
            if variant in ("css-fixed-footer", "repeat-off-css-fixed"):
                markup = markup.replace("height:10mm", "height:10mm").replace(
                    "</style>", "@media print{#footer-html .letter-head-footer>div{position:fixed;bottom:0;left:0}} </style>")
            if variant == "no-letterhead":
                markup = markup.replace('data-no-letterhead="0"', 'data-no-letterhead="1"').replace(header, "").replace(footer, "")
            if variant == "repeat-on-stale-marker":
                markup = markup.replace('data-repeat="1"', 'data-repeat="0"')
            repeat = not variant.startswith("repeat-off")
            has_letterhead = variant != "no-letterhead"
            numbering = variant not in ("numbering-off", "repeat-off-numbering-off")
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
            effective = {**config, "enabled": numbering, "repeat_header_footer": repeat}
            if variant in ("below-header", "edge-top"):
                effective.update(position="Top Center", anchor="Below Header" if variant == "below-header" else "Page Edge")
            elif variant == "edge-bottom":
                effective.update(anchor="Page Edge")
            page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)", effective)
            assert page.locator(".qorg-repeated-letterhead").count() == (2 if repeat and has_letterhead else 0)
            original_footer = page.locator(".print-format .letter-head-footer").filter(has_text="CI REPEATED FOOTER")
            assert (original_footer.count() >= 1) == has_letterhead
            if variant == "no-native-counter":
                assert page.locator("#qorg-native-print-page-counters").count() == 0
                assert page.locator(".qorg-browser-page-number").count() > 0
                expect(page.locator(".qorg-browser-page-number").first).to_be_visible()
                print("PASS: QOrg number retained when no native counter exists", flush=True)
                continue
            if not numbering:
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
                if repeat and has_letterhead:
                    assert content.count("CI REPEATED HEADER") == 1, (variant, index, content)
                    assert content.count("CI REPEATED FOOTER") == 1, (variant, index, content)
                if numbering:
                    assert content.count(f"Page {index} of {len(sheets)}") == 1, content
                    if repeat and has_letterhead:
                        coords = {}
                        def visit(text, cm, tm, font, size):
                            y = tm[4]*cm[1] + tm[5]*cm[3] + cm[5]
                            for label in ("CI REPEATED FOOTER", "CI REPEATED HEADER", "Page"):
                                if label in text:
                                    coords[label] = y
                            if "CI-ROW-" in text:
                                coords.setdefault("rows", []).append(y)
                        sheet.extract_text(visitor_text=visit)
                        number, head, foot = (coords[key] for key in ("Page", "CI REPEATED HEADER", "CI REPEATED FOOTER"))
                        if variant == "below-header":
                            assert head > number and (not coords.get("rows") or number > max(coords["rows"])), (variant, index, coords)
                        elif variant == "edge-top":
                            assert number > head, (variant, index, coords)
                        elif variant == "edge-bottom":
                            assert number < foot, (variant, index, coords)
                        else:
                            assert number > foot and (not coords.get("rows") or min(coords["rows"]) > number), (variant, index, coords)
                else:
                    assert not re.search(r"Page \d+ of \d+", content), content
            if not has_letterhead:
                assert "CI REPEATED HEADER" not in combined and "CI REPEATED FOOTER" not in combined
            elif not repeat:
                assert combined.count("CI REPEATED HEADER") == 1, (variant, combined)
                assert combined.count("CI REPEATED FOOTER") == 1, (variant, combined)
            for index in range(1, 111):
                assert combined.count(f"CI-ROW-{index:03d}") == 1, index
            if variant in ("manual-break", "repeat-off-manual"):
                assert combined.count("CI MANUAL BREAK CONTENT") == 1
            print(f"PASS: physical letterhead repetition {variant}, {len(sheets)} sheets without row loss", flush=True)
        finally:
            page.close()


def verify_preview_container_rules(context, output):
    page = context.new_page()
    url = ORIGIN + "/printview?ci_preview_rules=1"
    try:
        fixture = """<!doctype html><html><body><div class="print-format">
        <div class="print-page custom-sheet">First custom sheet</div>
        <div class="print-page custom-sheet">Second custom sheet</div>
        <div class="page-break">Explicit first break</div><div class="page-break">Explicit second break</div>
        <div class="page-break"></div></div></body></html>"""
        page.route(url, lambda route: route.fulfill(content_type="text/html", body=fixture))
        page.goto(url)
        page.add_script_tag(path=str(Path(__file__).resolve().parents[1] /
                                     "public/js/browser_print_page_numbering_v3.js"))
        page.wait_for_timeout(150)
        result = page.evaluate("""() => {
            Object.defineProperty(window,'CSSMarginRule',{value:undefined,configurable:true});
            const api=window.qorgBrowserPageNumbering, base={enabled:true,show_first_page:true,format:"Number of Total",
                page_size:"A4",position:"Bottom Center",repeat_header_footer:false};
            api.render({...base,selector:".custom-sheet"});
            const custom=[...document.querySelectorAll(".custom-sheet .qorg-browser-page-number")].map(n=>n.textContent);
            api.render({...base,interpretation:"Each Page Break Is a Page Container"});
            const breaks=[...document.querySelectorAll(".page-break .qorg-browser-page-number")].map(n=>n.textContent);
            return {custom,breaks,source:document.documentElement.dataset.qorgPageContainerSource};
        }""")
        assert result == {"custom": ["1 / 2", "2 / 2"], "breaks": ["1 / 2", "2 / 2"], "source": "page-break"}, result
        print("PASS: model-specific page container selector and explicit page break interpretation", flush=True)
    finally:
        page.close()


def verify_native_builder_frame(context, output):
    """Exercise the v16 builder's distinct document root and native CSS frame."""
    from io import BytesIO
    from pypdf import PdfReader
    rows = "".join(f"<tr><td>BUILDER-ROW-{i:03d}</td></tr>" for i in range(1, 91))
    table = "<table class='content-rows'><tbody>" + rows + "</tbody></table>"
    head = "<div class='letter-head'>BUILDER HEADER</div><div class='document-header-content'>LAYOUT HEADER</div>"
    foot = "<div class='letter-head'>BUILDER FOOTER</div><div class='document-footer-content'>LAYOUT FOOTER</div>"
    css = """@page {size:A4;margin:12mm;@top-right{content:"NATIVE " counter(page) " / " counter(pages)}}
    body{margin:0;font:12px Arial}.print-repeating-frame{width:100%;table-layout:fixed;border-collapse:collapse}
    .print-repeating-frame>thead{display:table-header-group}.print-repeating-frame>tfoot{display:table-footer-group}
    .print-repeating-frame>thead>tr>td,.print-repeating-frame>tbody>tr>td,.print-repeating-frame>tfoot>tr>td{padding:0}
    .content-rows{width:100%;border-collapse:collapse}.content-rows td{height:10mm;border:1px solid #ccc}
    .content-rows tr{break-inside:avoid}.print-frame-footer{display:none}
    @media print{.print-repeating-frame>tfoot>tr>td{visibility:hidden}.print-frame-footer{display:block;position:fixed;left:0;right:0;bottom:0}}
    """
    repeating = "<table class='print-repeating-frame'><thead><tr><td>"+head+"</td></tr></thead><tfoot><tr><td>"+foot+"</td></tr></tfoot><tbody><tr><td>"+table+"</td></tr></tbody></table><div class='print-frame-footer'>"+foot+"</div>"
    single = "<header><div class='letter-head'>BUILDER HEADER</div></header><div class='document-header-content'>LAYOUT HEADER</div>"+table+"<div class='print-footer-once'>"+foot+"</div>"
    config = {"enabled":True,"show_first_page":True,"position":"Bottom Center","anchor":"Above Footer",
              "format":"Page Number of Total","language":"English","page_size":"A4","page_top_margin":12,
              "page_bottom_margin":12,"footer_reserve_height":12,"footer_gap":3,"safe_edge_margin":3}
    for variant, native_repeat, repeat, enabled in (
        ("repeat",True,True,True),("native-number-only",True,True,False),
        ("repeat-off",True,False,True),("single",False,False,True),("repeat-on",False,True,True)):
        page = context.new_page()
        url = ORIGIN + "/printview?ci_native_builder=" + variant
        try:
            fixture = "<!doctype html><html><head><style>"+css+"</style></head><body class='print-format-doc'>"+(repeating if native_repeat else single)+"</body></html>"
            page.route(url, lambda route: route.fulfill(content_type="text/html", body=fixture))
            page.goto(url)
            page.add_script_tag(path=str(Path(__file__).resolve().parents[1] / "public/js/browser_print_page_numbering_v3.js"))
            page.add_style_tag(path=str(Path(__file__).resolve().parents[1] / "public/css/browser_print_page_numbering_v3.css"))
            page.wait_for_timeout(150)
            page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)",
                          {**config,"enabled":enabled,"repeat_header_footer":repeat})
            if enabled:
                assert page.locator("#qorg-native-print-page-counters").count() == 1
            if native_repeat:
                assert page.locator(".qorg-letterhead-print-frame").count() == 0, "do not wrap native frame"
            pdf = page.pdf(prefer_css_page_size=True, display_header_footer=False)
            (output / f"native-builder-{variant}.pdf").write_bytes(pdf)
            sheets = PdfReader(BytesIO(pdf)).pages
            assert len(sheets) >= 3, (variant,len(sheets))
            combined = ""
            for index, sheet in enumerate(sheets, 1):
                content = sheet.extract_text()
                combined += content
                if repeat:
                    for label in ("BUILDER HEADER","BUILDER FOOTER","LAYOUT HEADER","LAYOUT FOOTER"):
                        assert content.count(label) == 1, (variant,index,content)
                if enabled:
                    assert content.count(f"Page {index} of {len(sheets)}") == 1, (variant,index,content)
                    assert "NATIVE " not in content, (variant,index,content)
                else:
                    assert f"NATIVE {index} / {len(sheets)}" in content, content
            if not repeat:
                for label in ("BUILDER HEADER","BUILDER FOOTER","LAYOUT HEADER","LAYOUT FOOTER"):
                    assert combined.count(label) == 1, (variant,label,combined)
            if not repeat:
                assert combined.index("BUILDER HEADER") < combined.index("BUILDER-ROW-001") < combined.index("BUILDER-ROW-090") < combined.index("BUILDER FOOTER"), (variant,combined)
            for index in range(1,91):
                assert combined.count(f"BUILDER-ROW-{index:03d}") == 1, (variant,index)
            print(f"PASS: native builder {variant} — {len(sheets)} physical sheets; layout zones, letterhead and counters", flush=True)
        finally:
            page.close()


def verify_terminal_print_break(context, output):
    """The Frappe terminal page-break plus repeating footer must not emit an empty sheet."""
    from io import BytesIO
    from pypdf import PdfReader
    url = ORIGIN + "/printview?ci_terminal_break=1"
    config = {"enabled": True, "show_first_page": True, "position": "Bottom Center",
              "anchor": "Above Footer", "format": "Page Number of Total", "language": "English",
              "page_size": "A4", "page_top_margin": 12, "page_bottom_margin": 14,
              "repeat_header_footer": True}
    for variant, expected in (("short", 1), ("manual-two", 2), ("real-trailing-content", 2), ("builder-min-height", 1)):
        page = context.new_page()
        try:
            header = '<div class="letter-head-container"><div class="letter-head">TERMINAL HEADER</div></div>'
            footer = '<div id="footer-html"><div class="letter-head-footer"><div style="position:fixed;bottom:0;height:10mm">TERMINAL FOOTER</div></div></div>'
            css = """@page{size:A4;margin:12mm}body{margin:0;font:12px Arial}
            .print-format{width:100%}.letter-head{height:16mm}.page-break{page-break-after:always}
            .print-page{display:flex;flex-direction:column}.signature{height:45mm;break-inside:avoid}
            @media print{html,body{height:100%;min-height:100vh}}"""
            content = '<div class="print-page page-break">' + header + '<div style="height:105mm">CI FIRST CONTENT</div><div class="signature">CI SIGNATURE</div></div>'
            if variant == "manual-two":
                content += '<div class="print-page page-break"><div>CI SECOND CONTENT</div></div>'
            elif variant == "real-trailing-content":
                content += '<div>CI SECOND CONTENT</div>'
            if variant == "builder-min-height":
                body = '<body class="print-format-doc"><div class="signature">CI FIRST CONTENT</div><div class="print-footer-once">TERMINAL FOOTER</div></body>'
            else:
                body = '<body><div class="print-format-gutter"><div class="print-format">' + content + footer + '</div></div></body>'
            fixture = '<!doctype html><html lang="en"><head><style>' + css + '</style></head>' + body + '</html>'
            page.route(url, lambda route: route.fulfill(content_type="text/html", body=fixture))
            page.goto(url)
            page.add_script_tag(path=str(Path(__file__).resolve().parents[1]/"public/js/browser_print_page_numbering_v3.js"))
            page.wait_for_timeout(150)
            page.evaluate("(config) => window.qorgBrowserPageNumbering.render(config)", config)
            pdf = page.pdf(prefer_css_page_size=True, display_header_footer=False)
            sheets = PdfReader(BytesIO(pdf)).pages
            texts = [sheet.extract_text() for sheet in sheets]
            (output / f"terminal-break-{variant}.pdf").write_bytes(pdf)
            assert len(sheets) == expected, (variant, texts)
            assert "CI FIRST CONTENT" in texts[0] and f"Page 1 of {expected}" in texts[0], (variant, texts)
            if expected == 2:
                assert "CI SECOND CONTENT" in texts[1] and "Page 2 of 2" in texts[1], (variant, texts)
            print(f"PASS: terminal print break {variant}: {expected} sheets", flush=True)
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
            verify_numbering_settings_matrix(context, output)
            verify_preview_container_rules(context, output)
            verify_native_builder_frame(context, output)
            verify_terminal_print_break(context, output)
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()

