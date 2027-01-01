"""Actual Chromium smoke test against the disposable CI site, not a production URL.

Authentication uses the native login endpoint; the navigation, cards and action
buttons are exercised in rendered Desk pages. No production records are modified.
"""
from pathlib import Path
import os
import re

from playwright.sync_api import sync_playwright, expect
from ui_acceptance_lifecycle import verify_procurement_method
from ui_acceptance_roles import verify_roles
from ui_acceptance_passengers import verify_passenger_feedback
from ui_acceptance_web_presentation import verify_web_presentation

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
