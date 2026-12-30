"""Native Desk toolbar acceptance for a QOrg submittable setup document."""
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import expect


def verify_procurement_method(page, context, origin, output: Path, *,
                              subject="CI Browser Lifecycle Procurement Method",
                              officer_draft=None, evidence_prefix="procurement-method"):
    if not officer_draft:
        # The native new-document route pre-fills the naming series and mode.
        # The remaining input, saves and status transitions are through the UI.
        page.goto(origin + "/desk/management-overview", wait_until="domcontentloaded")
        page.wait_for_function("() => typeof window.frappe?.new_doc === 'function'", timeout=90_000)
        page.evaluate("""() => {
            frappe.new_doc("Procurement Method", {
                naming_series: "PRO-.YYYY.-.#####", procurement_mode: "Direct"
            });
        }""")
        page.wait_for_function("""() => window.cur_frm?.doctype === 'Procurement Method'
            && cur_frm.is_new()""", timeout=60_000)
        field = page.locator('.frappe-control[data-fieldname="method_name"] input:visible')
        expect(field).to_be_visible()
        field.fill(subject)
        field.press("Tab")

    def toolbar(title):
        button = page.locator(".page-actions:visible").get_by_role("button", name=title, exact=True)
        expect(button).to_be_visible(timeout=60_000)
        button.click()

    def confirm():
        button = page.locator(".modal:visible").get_by_role("button", name="Yes", exact=True)
        expect(button).to_be_visible(timeout=60_000)
        button.click()

    def status(value):
        page.wait_for_function(
            """value => window.cur_frm?.doctype === 'Procurement Method'
                && !cur_frm.is_new() && cur_frm.doc.docstatus === value""", arg=value, timeout=60_000
        )
        name = page.evaluate("() => cur_frm.doc.name")
        response = context.request.get(origin + "/api/resource/Procurement%20Method/" + quote(name, safe=""))
        if not response.ok:
            raise AssertionError(f"Could not read native document status: HTTP {response.status}")
        record = response.json()["data"]
        assert record["docstatus"] == value
        assert record["method_name"] == subject
        return record

    if officer_draft:
        page.goto(origin + "/desk/procurement-method/" + quote(officer_draft, safe=""),
                  wait_until="domcontentloaded")
        page.wait_for_function("name => window.cur_frm?.doc?.name === name",
                               arg=officer_draft, timeout=90_000)
    else:
        toolbar("Save")
    original = status(0)
    toolbar("Submit")
    confirm()
    assert status(1)["name"] == original["name"]
    page.screenshot(path=str(output / f"{evidence_prefix}-submitted.png"), full_page=True)
    toolbar("Cancel")
    confirm()
    assert status(2)["name"] == original["name"]
    page.screenshot(path=str(output / f"{evidence_prefix}-cancelled.png"), full_page=True)
    toolbar("Amend")
    page.wait_for_function("""name => window.cur_frm?.is_new()
        && cur_frm.doc.amended_from === name""", arg=original["name"], timeout=60_000)
    toolbar("Save")
    amended = status(0)
    assert amended["amended_from"] == original["name"]
    assert amended["name"] != original["name"]
    toolbar("Submit")
    confirm()
    assert status(1)["name"] == amended["name"]
    response = context.request.get(origin + "/api/resource/Procurement%20Method/" + quote(original["name"], safe=""))
    assert response.ok and response.json()["data"]["docstatus"] == 2
    page.screenshot(path=str(output / f"{evidence_prefix}-amended.png"), full_page=True)
    print("PASS: Procurement Method Desk save, submit, cancel, amend, resubmit; persisted DocStatus verified", flush=True)
