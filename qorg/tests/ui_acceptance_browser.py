"""Actual Chromium smoke test against the disposable CI site, not a production URL.

Authentication uses the native login endpoint; the navigation, cards and action
buttons are exercised in rendered Desk pages. No production records are modified.
"""
from pathlib import Path
import os
import re
import json
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright, expect
from ui_acceptance_lifecycle import verify_procurement_method
from ui_acceptance_roles import verify_roles
from ui_acceptance_passengers import verify_passenger_feedback
from ui_acceptance_web_presentation import verify_web_presentation
from ui_acceptance_print_physical import verify_physical_page_numbers, verify_repeated_letterhead

ORIGIN = "http://qorg-ci.localhost:8000"
SUBJECT = "CI Browser Acceptance Task"
OTHER_SUBJECT = "CI Browser Excluded Task"
METRIC_LABEL = "CI Filtered Task Count"
ACTION_LABEL = "CI Open Tasks"
PAGES = (
    ("my-work-center", ".experience-my-work"),
    ("executive-brief", ".experience-executive-brief"),
    ("experience-preview", ".experience-profile-preview-page"),
)


def verify_responsive_theme_geometry(page):
    """Probe real loaded Desk styles without editing configuration or records."""
    result = page.evaluate("""() => {
        const probe = document.createElement('div');
        probe.style.cssText = 'position:absolute;inset:0 auto auto 0;opacity:0;pointer-events:none';
        const card = '<button class="mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action">' +
            '<span class="mw-metric-icon qorg-home-metric__icon"></span>' +
            '<span class="mw-metric-label">Other workflow responsibilities</span>' +
            '<strong>12345</strong><span class="mw-metric-arrow">›</span></button>';
        const stage = '<span class="experience-journey__stage" data-state="completed">' +
            '<b>Vehicle Assignment and Trip</b><i></i><em>Completed</em>' +
            '<span class="experience-journey__evidence"><a>CI-RECORD</a></span></span>';
        probe.innerHTML = '<div class="experience-my-work" style="padding:0;max-inline-size:none">' +
            '<section class="experience-summary-host"><div class="mw-cards" style="--experience-grid-columns:4">' +
            card.repeat(4) + '</div></section></div>' +
            '<div class="experience-journey__rail" style="width:700px;--qorg-journey-completed-color:#137934">' +
            stage.repeat(2) + '</div>';
        document.body.append(probe);
        try {
            const root = probe.querySelector('.experience-my-work');
            const grid = root.querySelector('.mw-cards');
            const cards = [1260, 1024, 800, 480].map(width => {
                root.style.inlineSize = width + 'px';
                const label = grid.querySelector('.mw-metric-label');
                return [width, getComputedStyle(grid).gridTemplateColumns.split(' ').length,
                    getComputedStyle(label).wordBreak];
            });
            const rail = probe.querySelector('.experience-journey__rail');
            const journeys = [];
            for (const dir of ['ltr', 'rtl']) {
                rail.dir = dir;
                for (const [width, marker] of [[120,16], [120,36], [280,16], [280,36]]) {
                    rail.style.setProperty('--qorg-journey-stage-min-width', width + 'px');
                    rail.style.setProperty('--qorg-journey-marker-size', marker + 'px');
                    const first = rail.firstElementChild;
                    const box = first.getBoundingClientRect();
                    const dot = first.querySelector('i');
                    const mark = dot.getBoundingClientRect();
                    const line = getComputedStyle(first, '::after');
                    journeys.push({dir, width, marker, actualWidth:box.width, actualMarker:mark.width,
                        alignment:Math.abs(mark.top + mark.height/2 - box.top - parseFloat(line.top) - 1),
                        separated:mark.bottom <= first.querySelector('em').getBoundingClientRect().top + 1,
                        color:getComputedStyle(dot).backgroundColor});
                }
            }
            return {cards, journeys};
        } finally { probe.remove(); }
    }""")
    assert [row[1] for row in result["cards"]] == [4, 3, 2, 1], result
    assert all(row[2] == "normal" for row in result["cards"]), result
    for row in result["journeys"]:
        assert abs(row["actualWidth"] - row["width"]) < 1, row
        assert abs(row["actualMarker"] - row["marker"]) < 1, row
        assert row["alignment"] <= 2 and row["separated"], row
        assert row["color"] == "rgb(19, 121, 52)", row
    print("PASS: content-pane metric columns and journey theme geometry at min/max sizes in LTR/RTL", flush=True)


def verify_compact_indicators_and_memorandum(page):
    """Check the real Desk cascade and both managed print templates in Chromium."""
    root = Path(__file__).resolve().parents[1]
    template_root = root / "qorg" / "organizational_correspondence" / "templates"
    styles = ["\n".join(re.findall(r"<style>(.*?)</style>", (template_root / filename).read_text(), re.S)[-2:])
              for filename in ("official_memorandum.html", "official_memorandum_without_signatures.html")]
    result = page.evaluate("""(styles) => {
        const probe = document.createElement('div');
        probe.style.cssText = 'position:absolute;inset:0 auto auto 0;opacity:0;pointer-events:none';
        const card = label => '<button class="experience-configured-metric mw-workspace-metric qorg-wp-metric experience-standard-card">' +
            '<span class="experience-configured-metric-icon"></span><strong>123</strong><span>' + label + '</span></button>';
        const labels = ['Open Task', 'Material Request', 'Open Purchase Orders', 'Shared With Me',
            'Mentions Awaiting My Response'];
        probe.innerHTML = '<div class="experience-my-work" style="padding:0;max-inline-size:none">' +
            '<section class="experience-configured-metrics" style="--experience-grid-columns:5">' +
            labels.map(card).join('') + '</section></div>';
        document.body.append(probe);
        try {
            const root = probe.querySelector('.experience-my-work');
            const cards = [...root.querySelectorAll('button')];
            const geometry = [];
            for (const dir of ['ltr', 'rtl']) {
                root.dir = dir;
                for (const width of [1450, 1250, 1140, 1024, 800, 480]) {
                    root.style.inlineSize = width + 'px';
                    geometry.push({dir, width, heights:cards.map(c => c.getBoundingClientRect().height),
                        labelsFit:cards.every(c => {
                            const box = c.getBoundingClientRect(), label = c.lastElementChild.getBoundingClientRect();
                            return label.bottom <= box.bottom + 1 && label.top >= box.top - 1;
                        })});
                }
            }
            const memoColors = styles.map(css => {
                const style = document.createElement('style');
                style.textContent = css;
                const memo = document.createElement('div');
                memo.innerHTML = '<div class="official-memo"><div class="memo-body">' +
                    '<p style="color:#b12020"><span style="color:#427ac2">Rich text</span> ' +
                    '<a style="color:#328b18" href="#">Link</a></p></div>' +
                    '<table class="data-table"><tr><th>Title</th><td>Value</td></tr></table></div>' +
                    '<div class="letter-head" style="color:rgb(20, 95, 120)">Letterhead</div>';
                probe.append(style, memo);
                const result = [...memo.querySelectorAll('.official-memo, .official-memo *')].map(el =>
                    [getComputedStyle(el).color, getComputedStyle(el).webkitTextFillColor]);
                const letterhead = getComputedStyle(memo.querySelector('.letter-head')).color;
                style.remove(); memo.remove();
                return {result, letterhead};
            });
            return {geometry, memoColors};
        } finally { probe.remove(); }
    }""", styles)
    baseline = result["geometry"][0]["heights"][0]
    for row in result["geometry"]:
        assert all(abs(height - baseline) <= 1 for height in row["heights"]), row
        assert row["labelsFit"], row
    for memo in result["memoColors"]:
        assert all(colors == ["rgb(0, 0, 0)", "rgb(0, 0, 0)"] for colors in memo["result"]), memo
        assert memo["letterhead"] == "rgb(20, 95, 120)", memo
    print("PASS: compact configured KPI cards at sidebar/mobile widths and black rich text in both memorandum formats", flush=True)


def verify_native_theme_contract(page):
    """Give independent settings distinct values to catch cascade overrides.

    This uses the loaded Desk styles, not a second copy of the CSS, and restores
    all test-only DOM and tokens immediately. No site settings are persisted.
    """
    checks = page.evaluate("""() => {
        const html = document.documentElement;
        const previousSummary = html.getAttribute('data-qorg-journey-show-summary');
        const probe = document.createElement('div');
        probe.style.cssText = 'position:absolute;inset:0 auto auto 0;width:800px;opacity:0;pointer-events:none';
        probe.innerHTML = '<div class="frappe-control"><div class="control-input">' +
            '<input class="form-control" data-probe="field" type="text">' +
            '<div class="input-group"><input class="form-control" data-probe="group" type="text">' +
            '<span class="input-group-btn"><button class="btn btn-default" type="button">Go</button></span></div></div></div>' +
            '<div class="frappe-control" data-fieldtype="MultiSelectList"><div class="multiselect-list dropdown">' +
            '<div class="form-control cursor-pointer input-xs" tabindex="0" aria-expanded="false" data-probe="multi"><div class="status-text">Account</div></div></div></div>' +
            '<div class="modal-content" data-probe="dialog"></div>' +
            '<div class="dropdown-menu show" data-probe="menu">' +
            '<button class="dropdown-item active" data-probe="menu-item">Selected</button></div>' +
            '<div class="body-sidebar"><div class="standard-sidebar-item active-sidebar" data-probe="sidebar">' +
            '<span class="sidebar-item-label" data-probe="sidebar-label">Active</span></div></div>' +
            '<div class="widget number-widget-box" data-qorg-palette="1" data-probe="widget">Metric</div>' +
            '<div class="experience-journey__compact-title"><strong>Journey</strong><small>Current ' +
            '<span class="experience-journey__summary-count" data-probe="count">1/3</span></small></div>' +
            '<div class="experience-journey__progress-track" data-probe="progress"></div>';
        const tokens = {
            'field-bg':'#123456', 'field-text':'#f2c345', 'field-border':'#285471',
            'field-focus':'#b84281', 'control-bg':'#abcdef', 'text':'#203040',
            'elevated-bg':'#e1d2c3', 'surface-bg':'#ffffff', 'menu-bg':'#c1d2e3',
            'menu-active-bg':'#acbdef', 'menu-active-text':'#102938',
            'sidebar-active-bg':'#b9d8a7', 'sidebar-active-text':'#294867',
            'desk-field-height':'43px', 'desk-field-radius':'13px',
            'desk-card-radius':'11px', 'workspace-widget-radius':'21px',
            'brand-primary':'#202020'
        };
        const saved = Object.keys(tokens).map(key => {
            const name = '--qorg-' + key;
            return [name, html.style.getPropertyValue(name), html.style.getPropertyPriority(name)];
        });
        document.body.append(probe);
        const get = name => probe.querySelector('[data-probe="' + name + '"]');
        const style = name => getComputedStyle(get(name));
        try {
            for (const [key, value] of Object.entries(tokens))
                html.style.setProperty('--qorg-' + key, value);
            const normalMulti = [style('multi').backgroundColor, style('multi').color,
                style('multi').borderTopColor, style('multi').minHeight, style('multi').borderTopLeftRadius];
            get('multi').focus({preventScroll:true});
            const focusMulti = style('multi').borderTopColor;
            get('field').focus({preventScroll:true});
            probe.dir = 'ltr';
            const ltr = [style('group').borderTopLeftRadius, style('group').borderTopRightRadius];
            probe.dir = 'rtl';
            const rtl = [style('group').borderTopLeftRadius, style('group').borderTopRightRadius];
            html.setAttribute('data-qorg-journey-show-summary', '0');
            const hidden = [style('count').display, style('progress').display];
            html.setAttribute('data-qorg-journey-show-summary', '1');
            const shown = [style('count').display, style('progress').display];
            return {
                field:[style('field').backgroundColor, style('field').color,
                    style('field').borderTopColor, style('field').minHeight, style('field').borderTopLeftRadius],
                normalBorder:style('group').borderTopColor, normalMulti, focusMulti,
                corners:{ltr,rtl},
                dialog:[style('dialog').backgroundColor,style('dialog').borderTopLeftRadius],
                menu:[style('menu').backgroundColor,style('menu-item').backgroundColor,style('menu-item').color],
                sidebar:[style('sidebar').backgroundColor,style('sidebar-label').color],
                widget:style('widget').borderTopLeftRadius, hidden, shown
            };
        } finally {
            probe.remove();
            for (const [name, value, priority] of saved) {
                if (value) html.style.setProperty(name,value,priority);
                else html.style.removeProperty(name);
            }
            if (previousSummary === null) html.removeAttribute('data-qorg-journey-show-summary');
            else html.setAttribute('data-qorg-journey-show-summary', previousSummary);
        }
    }""")
    assert checks["field"] == ["rgb(18, 52, 86)", "rgb(242, 195, 69)", "rgb(184, 66, 129)", "43px", "13px"], checks
    assert checks["normalBorder"] == "rgb(40, 84, 113)", checks
    assert checks["normalMulti"] == ["rgb(18, 52, 86)", "rgb(242, 195, 69)", "rgb(40, 84, 113)", "43px", "13px"], checks
    assert checks["focusMulti"] == "rgb(184, 66, 129)", checks
    assert checks["corners"] == {"ltr": ["13px", "0px"], "rtl": ["0px", "13px"]}, checks
    assert checks["dialog"] == ["rgb(225, 210, 195)", "11px"], checks
    assert checks["menu"] == ["rgb(193, 210, 227)", "rgb(172, 189, 239)", "rgb(16, 41, 56)"], checks
    assert checks["sidebar"] == ["rgb(185, 216, 167)", "rgb(41, 72, 103)"], checks
    assert checks["widget"] == "21px", checks
    assert checks["hidden"] == ["none", "none"] and all(x != "none" for x in checks["shown"]), checks
    print("PASS: actual native field, grouped input, dialog, menu, sidebar, widget and journey settings", flush=True)


def verify_print_presentation(context, output):
    """Exercise the served native print view and both language policies.
    Config probes are browser-local and do not mutate site Print Settings."""
    records = context.request.get(
        ORIGIN + "/api/resource/Task",
        params={"filters": json.dumps([["subject", "=", SUBJECT]]), "fields": '["name"]'}
    )
    assert records.ok, records.status
    name = records.json()["data"][0]["name"]
    options = context.request.get(ORIGIN + "/api/method/qorg.printing.font_options.get_print_font_options")
    assert options.ok, options.status
    assert "Almarai" in options.json()["message"]["ar"]
    for lang in ("en", "ar"):
        page = context.new_page()
        try:
            params = urlencode({"doctype": "Task", "name": name, "format": "Standard", "_lang": lang})
            response = page.goto(ORIGIN + "/printview?" + params, wait_until="domcontentloaded")
            assert response.ok, response.status
            expect(page.locator(".print-format:not(.qorg-repeated-letterhead)").first).to_be_visible(timeout=60_000)
            page.wait_for_function("() => !!window.qorgBrowserPageNumbering", timeout=60_000)
            result = page.evaluate("""(lang) => {
                const root = document.querySelector(".print-format:not(.qorg-repeated-letterhead)");
                const sheet = document.createElement("section");
                sheet.className = "qorg-ci-print-sheet";
                sheet.style.setProperty("min-height", "85mm");
                root.append(sheet);
                try {
                    const api = window.qorgBrowserPageNumbering;
                    const config = {enabled:true, selector:".qorg-ci-print-sheet",
                        page_size:"A4", page_orientation:"Landscape", page_top_margin:10,
                        page_bottom_margin:10, language:lang === "ar" ? "Arabic" : "English",
                        format:"Page Number of Total", show_first_page:true,
                        position:"Bottom Center", footer_reserve_height:12, footer_gap:3,
                        safe_edge_margin:3};
                    api.render(config);
                    const number = sheet.querySelector(".qorg-browser-page-number");
                    const result = {label:number.textContent, height:sheet.style.minHeight,
                        expectedHeight:api.geometry(config).printableHeight+"mm", bottom:number.style.bottom, direction:number.dir};
                    api.render({enabled:false});
                    result.restored = sheet.style.minHeight;
                    result.remaining = sheet.querySelectorAll(".qorg-browser-page-number").length;
                    return result;
                } finally { sheet.remove(); }
            }""", lang)
            assert result["height"] == result.pop("expectedHeight"), result
            assert result == {"label": "الصفحة 1 من 1" if lang == "ar" else "Page 1 of 1",
                              "height": result["height"], "bottom": "15mm", "direction": "rtl" if lang == "ar" else "ltr",
                              "restored": "85mm", "remaining": 0}, result
            page.screenshot(path=str(output / f"native-print-{lang}.png"), full_page=True)
            print(f"PASS: native print view {lang}, page geometry and disabling numbering", flush=True)
        finally:
            page.close()


def verify_saved_numbering_policy(context, output):
    """Save real Print Settings, then observe the actual Desk preview iframe."""
    records = context.request.get(ORIGIN + "/api/resource/Task",
        params={"filters": json.dumps([["subject", "=", SUBJECT]]), "fields": '["name"]'})
    assert records.ok, records.status
    name = records.json()["data"][0]["name"]
    preview = context.new_page()
    original = None
    generated_formats = []
    try:
        # Read the native authenticated Desk bootstrap without executing its
        # scripts. Desk can redirect/reload while initializing the workspace,
        # invalidating a Playwright JavaScript context between two calls.
        # The session cookie and CSRF token are still checked by Frappe.
        bootstrap = context.request.get(ORIGIN + "/desk")
        assert bootstrap.ok, (bootstrap.status, bootstrap.url)
        token = re.search(r'frappe\.csrf_token\s*=\s*"([^"]+)"', bootstrap.text())
        assert token, ("Missing native Desk CSRF token", bootstrap.url)
        csrf = token.group(1)
        def get_settings():
            response = context.request.get(ORIGIN + "/api/method/frappe.client.get",
                params={"doctype": "Print Settings", "name": "Print Settings"})
            assert response.ok, (response.status, response.text())
            return response.json()["message"]
        def save(doc):
            # Saving Print Settings can reload Desk. Use the authenticated
            # request context rather than a transient page JS namespace.
            response = context.request.post(ORIGIN + "/api/method/frappe.client.save",
                data={"doc": json.dumps(doc)}, headers={"X-Frappe-CSRF-Token": csrf})
            assert response.ok, (response.status, response.text())
            return response.json()["message"]
        def apply_managed():
            # Replicate the explicit Apply Managed Print Formats action.
            # A saved generic rule governs numbering immediately, but the
            # generated Q Universal Print Format must first be provisioned.
            response = context.request.post(ORIGIN + "/api/method/qorg.qorg.project_management.print_settings_integration.apply_print_formats",
                headers={"X-Frappe-CSRF-Token": csrf}, timeout=120_000)
            assert response.ok, (response.status, response.text())
            return response.json()["message"]
        original = get_settings()
        import copy
        doc = copy.deepcopy(original)
        doc.update(repeat_header_footer=1, qorg_enable_browser_page_numbers=1, qorg_default_page_number_position="Top Left",
                   qorg_default_page_number_anchor="Page Edge", qorg_default_page_number_format="Number of Total",
                   qorg_default_page_number_font_size=17, qorg_default_page_number_first_page=1,
                   qorg_default_page_number_language="English", qorg_default_offset_unit="mm",
                   qorg_default_horizontal_offset=4, qorg_default_vertical_offset=2,
                   qorg_default_safe_edge_margin=2, qorg_default_page_top_margin=12,
                   qorg_default_page_bottom_margin=14)
        rows = doc.setdefault("qorg_rules", [])
        for row in rows:
            if row["document_type"] == "Task":
                row["enabled"] = 0
        generic = next((row for row in rows if row["document_type"] == "Task"
                        and not row.get("target_print_format")), None)
        if generic is None:
            generic = {"doctype":"Managed Print Format Rule", "document_type":"Task",
                       "print_profile":"Q Universal"}
            rows.append(generic)
        generic.update(enabled=1, page_number_mode="Use Global", page_number_position="Use Global",
                       page_number_anchor="Use Global", page_number_format="Use Global",
                       page_number_language="Use Global", page_number_font_size=0,
                       page_number_first_page="Use Global", position_adjustment_mode="Use Global")
        doc = save(doc)
        def effective_policy():
            response = context.request.get(ORIGIN + "/api/method/qorg.printing.browser_page_numbering.get_effective_settings",
                params={"doctype":"Task", "print_format":"Standard"})
            assert response.ok, (response.status,response.text())
            return response.json()["message"]
        assert effective_policy()["repeat_header_footer"] is True
        applied = apply_managed()
        assert applied.get("enabled", 0) > 0, applied
        doc = get_settings()
        managed = context.request.get(ORIGIN + "/api/resource/Print Format/Q Universal - Task")
        assert managed.ok, (managed.status, managed.text())
        managed = managed.json()["data"]
        assert managed["doc_type"] == "Task" and not managed["disabled"] and managed["custom_format"], managed["name"]
        # Create formats AFTER saving the rule; no pre-injected QOrg HTML
        # is necessary. Include the real Frappe classic and visual builders.
        headers = {"X-Frappe-CSRF-Token": csrf}
        def create_format(title, values):
            response = context.request.post(ORIGIN + "/api/resource/Print Format",
                data={"name":title,"doc_type":"Task","print_format_for":"DocType","standard":"No",**values},
                headers=headers)
            assert response.ok, (response.status,response.text())
            generated_formats.append(response.json()["data"]["name"])
            return generated_formats[-1]
        custom = create_format("CI QOrg User Jinja", {"custom_format":1,"print_format_type":"Jinja",
                "html":"<div>CI USER TEMPLATE {{ doc.subject }}</div>"})
        classic = create_format("CI QOrg Classic Layout", {"custom_format":0,"print_format_builder":1,
                "format_data":json.dumps([{"fieldname":"subject","fieldtype":"Data","label":"Subject"}])})
        response = context.request.post(ORIGIN + "/api/method/frappe.printing.doctype.print_format.print_format.create_custom_format",
            data={"doctype":"Task","name":"CI QOrg Visual Builder","based_on":"Standard","beta":True},headers=headers)
        assert response.ok, (response.status,response.text())
        visual = response.json()["message"]["name"]
        generated_formats.append(visual)
        # Force the native builder's own number in a different position. QOrg
        # must replace it only when enabled, not add a second visible number.
        response = context.request.put(ORIGIN + "/api/resource/Print Format/" + visual,
            data={"page_number":"Bottom Right","pdf_generator":"chrome"},headers=headers)
        assert response.ok,(response.status,response.text())
        failures = []
        for title in ("Standard", "Q Universal - Task", custom, classic, visual):
            print_page = context.new_page()
            try:
                params = {"doctype":"Task","name":name,"format":title,"_lang":"en"}
                result = print_page.goto(ORIGIN + "/printview?" + urlencode(params),wait_until="domcontentloaded")
                assert result.ok,(title,result.status)
                print_page.wait_for_function("""() => !!window.qorgBrowserPageNumbering &&
                    !!document.querySelector("#qorg-native-print-page-counters")""",timeout=60000)
                identity = print_page.evaluate("() => window.qorgBrowserPageNumbering.context()")
                assert identity["print_format"] == title,(title,identity)
                css = print_page.locator("#qorg-native-print-page-counters").text_content()
                assert "@top-left" in css and "font-size:17px" in css,(title,css)
                assert print_page.get_by_text(SUBJECT,exact=False).count() > 0,title
                print_page.screenshot(path=str(output / ("print-format-" + title.replace(" ","-") + ".png")),full_page=True)
                print("PASS: actual standalone format " + title,flush=True)
            except Exception as error:
                failures.append(f"{title}: {error}")
                print(f"FAIL: actual standalone format {title}: {error}", flush=True)
            finally:
                print_page.close()
        # The Desk iframe uses the native endpoint, which bypasses the
        # traditional pdf_body_html hook for the visual builder.
        try:
            result = context.request.get(ORIGIN + "/api/method/frappe.www.printview.get_html_and_style",
                params={"doc":"Task","name":name,"print_format":visual})
            assert result.ok,(result.status,result.text())
            builder_html = result.json()["message"]["html"]
            assert builder_html.lstrip().lower().startswith("<!doctype html>"),builder_html[:120]
            assert 'data-print-format="' + visual + '"' in builder_html
            assert 'browser_print_page_numbering_v3.js' in builder_html
            native_pdf = context.request.get(ORIGIN + "/api/method/frappe.utils.print_format.download_pdf",
                params={"doctype":"Task","name":name,"format":visual,"language":"en"})
            assert native_pdf.ok,(native_pdf.status,native_pdf.text())
            from io import BytesIO
            from pypdf import PdfReader
            native_sheets = PdfReader(BytesIO(native_pdf.body())).pages
            native_text = native_sheets[0].extract_text()
            assert f"1 / {len(native_sheets)}" in native_text,native_text
            assert "1 of " not in native_text,native_text
            (output / "native-builder-download.pdf").write_bytes(native_pdf.body())
            print("PASS: actual visual builder preview API and native Chrome download",flush=True)
        except Exception as error:
            failures.append(f"visual builder API and PDF: {error}")
            print(f"FAIL: visual builder API and PDF: {error}", flush=True)
        try:
            preview.goto(ORIGIN + "/desk/print/Task/" + name, wait_until="domcontentloaded")
            preview.wait_for_function("""() => [...document.querySelectorAll('.preview-beta-wrapper iframe')].some(
                f => f.contentDocument?.querySelector('#qorg-native-print-page-counters'))""", timeout=90_000)
            frame = next(f for f in preview.frames if f.url == "about:srcdoc" and
                         f.locator("#qorg-native-print-page-counters").count())
            def native_css():
                return frame.locator("#qorg-native-print-page-counters").text_content()
            assert "@top-left" in native_css() and "font-size:17px" in native_css(), native_css()
            assert "margin-bottom:14mm" in native_css(), native_css()
            generic = next(row for row in doc["qorg_rules"] if row["document_type"] == "Task"
                           and not row.get("target_print_format"))
            generic.update(page_number_mode="Show", page_number_position="Bottom Right",
                           page_number_anchor="Above Footer", page_number_format="Page Number",
                           page_number_language="Arabic", page_number_font_size=22,
                           page_number_first_page="No", position_adjustment_mode="Custom",
                           offset_unit="%", horizontal_offset=-5, vertical_offset=-3, safe_edge_margin=4)
            doc["repeat_header_footer"] = 0
            doc = save(doc)
            assert effective_policy()["repeat_header_footer"] is False
            # Same loaded iframe, not a new browser or an injected fake config.
            frame.evaluate("() => window.qorgBrowserPageNumbering.refresh()")
            css = native_css()
            assert "@bottom-right" in css and "font-size:22px" in css, css
            assert "الصفحة" in css and "@page :first" in css and "direction:rtl" in css, css
            assert "counter(pages)" not in css, css
            generic = next(row for row in doc["qorg_rules"] if row["document_type"] == "Task"
                           and not row.get("target_print_format"))
            generic["page_number_mode"] = "Hide"
            doc = save(doc)
            frame.evaluate("() => window.qorgBrowserPageNumbering.refresh()")
            assert frame.locator("#qorg-native-print-page-counters").count() == 0
            assert frame.locator(".qorg-browser-page-number").count() == 0
            preview.screenshot(path=str(output / "saved-numbering-policy.png"), full_page=True)
            print("PASS: saved global settings, model overrides and disabling in native Desk iframe", flush=True)
        except Exception as error:
            failures.append(f"saved policy in Desk iframe: {error}")
            print(f"FAIL: saved policy in Desk iframe: {error}", flush=True)
        assert not failures, " | ".join(failures)
    finally:
        if original is not None:
            latest = get_settings()
            original["modified"] = latest["modified"]
            save(original)
            apply_managed()
        for title in generated_formats:
            response = context.request.delete(ORIGIN + "/api/resource/Print Format/" + title,
                headers={"X-Frappe-CSRF-Token":csrf})
            assert response.ok,(title,response.status,response.text())
        preview.close()


def main():
    output = Path(os.environ.get("QORG_UI_EVIDENCE_DIR", "ui-evidence"))
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, args=["--host-resolver-rules=MAP qorg-ci.localhost 127.0.0.1"]
        )
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = context.new_page()
        try:
            response = context.request.post(
                ORIGIN + "/api/method/login",
                form={"usr": "Administrator", "pwd": os.environ["QORG_CI_ADMIN_PASSWORD"]},
            )
            if not response.ok:
                raise AssertionError(f"Isolated CI login failed: HTTP {response.status}")

            lifecycle_error = None
            try:
                verify_procurement_method(page, context, ORIGIN, output)
            except Exception as exc:
                # Continue with the separate presentation smoke so one failed
                # document does not hide evidence from the other four surfaces.
                lifecycle_error = exc
                page.screenshot(path=str(output / "lifecycle-failure.png"), full_page=True)
                print(f"FAIL: document lifecycle: {exc}", flush=True)

            def open_surface(route, root_selector, metric_selector, action_selector):
                requests = []
                def record_request(request):
                    requests.append(request.url)
                page.on("request", record_request)
                page.goto(f"{ORIGIN}/desk/{route}", wait_until="domcontentloaded")
                root = page.locator(root_selector).filter(visible=True)
                expect(root).to_be_visible(timeout=90_000)
                expect(root.locator("header").first).to_be_visible(timeout=90_000)
                card = root.locator(metric_selector).filter(has_text=METRIC_LABEL)
                expect(card).to_have_count(1, timeout=90_000)
                expect(card.locator("strong")).to_have_text("1")
                action = root.locator(action_selector).filter(has_text=ACTION_LABEL)
                expect(action).to_be_visible()
                page.screenshot(path=str(output / f"{route}.png"), full_page=True)
                page.remove_listener("request", record_request)
                if route in ("my-work-center", "executive-brief"):
                    method = "my_work.get_my_work" if route == "my-work-center" else "executive_brief.get_executive_brief"
                    assert sum(method in url for url in requests) == 1, requests
                    assert not any("page_presentation.get_page_presentation" in url for url in requests), requests
                return root, card, action

            for route, root_selector in PAGES:
                root, card, _action = open_surface(
                    route, root_selector, ".experience-configured-metric", ".experience-configured-action"
                )
                # Native operational indicators must not be shown in parallel.
                expect(root.locator(".mw-summary:visible,.mw-more:visible,.eb-metrics:visible,.experience-analytics-panel:visible")).to_have_count(0)
                card.click()
                page.wait_for_function(
                    "() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'",
                    timeout=60_000,
                )
                expect(page.get_by_text(SUBJECT, exact=True).filter(visible=True).first).to_be_visible(timeout=60_000)
                expect(page.get_by_text(OTHER_SUBJECT, exact=True).filter(visible=True)).to_have_count(0)
                _root, _card, action = open_surface(
                    route, root_selector, ".experience-configured-metric", ".experience-configured-action"
                )
                action.click()
                page.wait_for_function(
                    "() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'",
                    timeout=60_000,
                )
                print(f"PASS: {route} header, configured card, filtered navigation, action", flush=True)
                if route in ("my-work-center", "executive-brief"):
                    # Fresh and long-lived Desk sessions use the same shared
                    # code revision as the current page.
                    for asset in ("experience_page_components.js", "experience_shared_pages.css"):
                        urls = page.locator("script[src],link[href]").evaluate_all(
                            "nodes => nodes.map(n => n.src || n.href)")
                        assert any(asset + "?v=" in url for url in urls), (asset, urls)
                    root, _, _ = open_surface(route, root_selector, ".experience-configured-metric",
                                               ".experience-configured-action")
                    scoped = root.locator(".experience-configured-metric").filter(has_text="CI Personal Scope Count")
                    expect(scoped.locator("strong")).to_have_text("1" if route == "my-work-center" else "3")
                    expect(root).to_have_class(re.compile('experience-sections-configured'))
                    # Both card groups must precede every visible content section.
                    order = root.locator(":scope > [data-page-section]:visible").evaluate_all(
                        "nodes => nodes.map(n => n.dataset.pageSection)")
                    assert order.index("KPI Cards") < order.index("Widget Metric Cards"), order
                    assert all(order.index("Widget Metric Cards") < i for i, key in enumerate(order)
                               if key not in ("Header", "Quick Actions", "KPI Cards", "Widget Metric Cards")), order
                    if route == "my-work-center":
                        verify_responsive_theme_geometry(page)
                        verify_compact_indicators_and_memorandum(page)
                        verify_native_theme_contract(page)
                        order = root.locator(":scope > [data-page-section]").evaluate_all(
                            "nodes => nodes.map(n => n.dataset.pageSection)")
                        assert order.index("Needs Attention") < order.index("Responsibilities"), order
                        # The fixture explicitly ranks Data Views before work.
                        # Employee action queues must nonetheless precede all
                        # configured data lists (including filter-only renders).
                        assert order.index("Responsibilities") < order.index("Data Views"), order
                        assert order.index("Widget Metric Cards") < order.index("Needs Attention"), order
                        expect(root.locator(".mw-recent")).not_to_be_visible()
                        # The actual rendered row is compact while retaining a usable target.
                        first_row = root.locator(".mw-item:visible").first
                        if first_row.count():
                            assert first_row.evaluate("el => parseFloat(getComputedStyle(el).paddingTop)") <= 10
                            assert first_row.bounding_box()["height"] >= 44
                        scoped.click()
                        page.wait_for_function("() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'", timeout=60_000)
                        expect(page.get_by_text("CI Work Scope Assigned", exact=True).filter(visible=True)).to_have_count(1)
                        expect(page.get_by_text("CI Work Scope Unassigned", exact=True).filter(visible=True)).to_have_count(0)
                        expect(page.get_by_text("CI Work Scope Completed", exact=True).filter(visible=True)).to_have_count(0)
                        root, _, _ = open_surface(route, root_selector, ".experience-configured-metric",
                                                   ".experience-configured-action")
                        root.locator(".experience-configured-metric").filter(has_text="CI Assigned Work").click()
                        dialog = page.locator(".modal:visible").filter(has_text="My work records")
                        expect(dialog.get_by_role("button", name="Next", exact=True)).to_be_enabled(timeout=60_000)
                        assert root.locator(".mw-header").evaluate("el => el.nextElementSibling.matches('.mw-filter-summary')")
                        queue_row = dialog.locator(".experience-record-list-item").first
                        expect(queue_row).to_be_visible()
                        assert queue_row.evaluate("el => getComputedStyle(el).display === 'grid'")
                        assert queue_row.locator(".experience-record-list-details strong").evaluate(
                            "el => getComputedStyle(el).textOverflow === 'ellipsis'")
                        assert queue_row.locator(".experience-queue-action").evaluate(
                            "el => getComputedStyle(el).whiteSpace === 'nowrap'")
                        dialog.get_by_role("button", name="Next", exact=True).click()
                        expect(dialog.get_by_role("button", name="Previous", exact=True)).to_be_enabled(timeout=60_000)
                        page.keyboard.press("Escape")
                        print("PASS: personal assignment scope, completed exclusion and work queue pagination", flush=True)
                    else:
                        attention = root.locator(".experience-executive-attention")
                        expect(attention).to_be_visible()
                        ratio = attention.bounding_box()["width"] / root.bounding_box()["width"]
                        assert 0.42 <= ratio <= 0.51, ratio
                        workload = root.locator(".eb-workload")
                        expect(workload).to_be_visible()
                        a_box, w_box = attention.bounding_box(), workload.bounding_box()
                        assert abs(a_box["y"] - w_box["y"]) <= 2, (a_box, w_box)
                        assert abs(a_box["width"] - w_box["width"]) <= 2, (a_box, w_box)
                        assert abs(a_box["height"] - w_box["height"]) <= 2, (a_box, w_box)
                        expect(workload.locator(".eb-workload-item").first).to_be_visible()
                        assert abs(a_box["x"] - w_box["x"]) >= a_box["width"], (a_box, w_box)
                        page.set_viewport_size({"width": 540, "height": 900})
                        page.wait_for_function("""() => {
                            const root = document.querySelector('.experience-executive-brief');
                            const attention = root?.querySelector('.experience-executive-attention');
                            return attention && attention.getBoundingClientRect().width /
                                root.getBoundingClientRect().width > 0.85;
                        }""", timeout=15_000)
                        page.set_viewport_size({"width": 1440, "height": 1000})
                        print("PASS: management scope counts all permitted matching records independently of assignment", flush=True)
                    root, _, _ = open_surface(route, root_selector, ".experience-configured-metric",
                                               ".experience-configured-action")
                    saved = root.locator(".experience-linked-widget-metrics .mw-card").filter(has_text="CI Saved Widget Count")
                    expect(saved).to_have_count(1, timeout=90_000)
                    expect(saved.locator("strong")).to_have_text("1")
                    records = root.locator(".experience-content-widget").filter(has_text="CI Saved Widget Records")
                    expect(records.locator(".experience-record-list-item")).to_have_count(1)
                    expect(records.locator(".experience-record-list-title")).to_have_text(SUBJECT)
                    expect(records.get_by_text(OTHER_SUBJECT, exact=True)).to_have_count(0)
                    expect(records.locator(".mw-panel-head .experience-record-count")).to_have_text("1 / 1")
                    record_row = records.locator(".experience-record-list-item")
                    assert record_row.evaluate("el => getComputedStyle(el).borderRadius === '0px'")
                    open_button = records.locator(".experience-record-open")
                    assert open_button.evaluate("el => getComputedStyle(el).whiteSpace === 'nowrap'")
                    records.locator(".mw-panel-head").hover()
                    page.wait_for_timeout(250)
                    before = open_button.evaluate("el => getComputedStyle(el).backgroundColor")
                    open_button.hover()
                    page.wait_for_timeout(250)
                    after = open_button.evaluate("el => getComputedStyle(el).backgroundColor")
                    # Grid items are blockified by CSS; inline-flex computes
                    # to flex in this layout. Verify geometry and actual colors.
                    assert open_button.evaluate("el => getComputedStyle(el).display.includes('flex')")
                    color = open_button.evaluate("""el => {
                        const panel = el.closest('.experience-record-panel');
                        const probe = document.createElement('span');
                        panel.append(probe);
                        probe.style.backgroundColor = 'var(--qorg-wp-primary)';
                        const primary = getComputedStyle(probe).backgroundColor;
                        probe.style.backgroundColor = 'var(--qorg-wp-secondary)';
                        const secondary = getComputedStyle(probe).backgroundColor;
                        probe.remove();
                        return [primary, secondary];
                    }""")
                    assert before == color[0] and after == color[1], (before, after, color)
                    row_box, btn_box = record_row.bounding_box(), open_button.bounding_box()
                    assert row_box["y"] <= btn_box["y"] and btn_box["y"] + btn_box["height"] <= row_box["y"] + row_box["height"] + 1
                    table = root.locator(".experience-content-widget").filter(has_text="CI Saved Widget Status")
                    expect(table.locator("tbody tr")).to_have_count(1)
                    expect(table.locator("tbody tr td").first).to_have_text("Draft")
                    expect(table.locator("tbody tr td").last).to_have_text("1")
                    page.screenshot(path=str(output / f"{route}-saved-widgets.png"), full_page=True)
                    records.locator(".experience-record-open").click()
                    page.wait_for_function("subject => window.cur_frm?.doctype === 'Task' && cur_frm.doc.subject === subject",
                                           arg=SUBJECT, timeout=60_000)
                    root, _, _ = open_surface(route, root_selector, ".experience-configured-metric",
                                               ".experience-configured-action")
                    root.locator(".experience-linked-widget-metrics .mw-card").filter(has_text="CI Saved Widget Count").click()
                    page.wait_for_function("() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'",
                                           timeout=60_000)
                    expect(page.get_by_text(SUBJECT, exact=True).filter(visible=True).first).to_be_visible(timeout=60_000)
                    expect(page.get_by_text(OTHER_SUBJECT, exact=True).filter(visible=True)).to_have_count(0)
                    print(f"PASS: {route} saved widget metric, record list, native docstatus table and navigation", flush=True)


            _root, card, action = open_surface(
                "management-overview", "#qorg-workspace-presentation",
                ".qorg-wp-metric", ".qorg-wp-action",
            )
            card.click()
            page.wait_for_function(
                "() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'",
                timeout=60_000,
            )
            expect(page.get_by_text(SUBJECT, exact=True).filter(visible=True).first).to_be_visible(timeout=60_000)
            expect(page.get_by_text(OTHER_SUBJECT, exact=True).filter(visible=True)).to_have_count(0)
            _root, _card, action = open_surface(
                "management-overview", "#qorg-workspace-presentation",
                ".qorg-wp-metric", ".qorg-wp-action",
            )
            action.click()
            page.wait_for_function(
                "() => window.frappe?.get_route?.()?.[0] === 'List' && frappe.get_route()?.[1] === 'Task'",
                timeout=60_000,
            )
            print("PASS: workspace header, metric and quick action", flush=True)
            try:
                verify_roles(browser, ORIGIN, output)
            except Exception as exc:
                print(f"FAIL: first acceptance roles: {exc}", flush=True)
                if lifecycle_error is None:
                    lifecycle_error = exc
            try:
                verify_passenger_feedback(browser, ORIGIN, output)
            except Exception as exc:
                print(f"FAIL: passenger feedback acceptance: {exc}", flush=True)
                if lifecycle_error is None:
                    lifecycle_error = exc
            try:
                verify_web_presentation(browser, context, ORIGIN, output)
            except Exception as exc:
                print(f"FAIL: portal presentation: {exc}", flush=True)
                if lifecycle_error is None:
                    lifecycle_error = exc
            for print_test in (verify_print_presentation, verify_physical_page_numbers,
                               verify_saved_numbering_policy, verify_repeated_letterhead):
                try:
                    print_test(context, output)
                except Exception as exc:
                    print(f"FAIL: {print_test.__name__}: {exc}", flush=True)
                    if lifecycle_error is None:
                        lifecycle_error = exc
            if lifecycle_error is not None:
                raise lifecycle_error
        except Exception:
            page.screenshot(path=str(output / "failure.png"), full_page=True)
            raise
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()

