"""First acceptance batch, real Desk sessions with distinct non-admin users."""
import os
from urllib.parse import quote

from playwright.sync_api import expect
from ui_acceptance_lifecycle import verify_procurement_method

OFFICER = "ci-uat-officer@example.com"
MANAGER = "ci-uat-manager@example.com"
SUBJECT = "CI Browser Role Procurement Method"


def login(browser, origin, user):
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    response = context.request.post(origin + "/api/method/login", form={
        "usr": user, "pwd": os.environ["QORG_CI_ROLE_PASSWORD"],
    })
    if not response.ok:
        context.close()
        raise AssertionError(f"CI role login failed: {user}, HTTP {response.status}")
    return context


def verify_theme(page, context, origin, expected, role):
    page.goto(origin + "/desk", wait_until="domcontentloaded")
    page.wait_for_function("() => typeof window.frappe?.new_doc === 'function'", timeout=90_000)
    roles = page.evaluate("() => frappe.user_roles")
    assert role in roles and "System Manager" not in roles, roles
    expect(page.locator("html")).to_have_attribute("data-qorg-scope", "desk", timeout=90_000)
    expect(page.locator("style#qorg-theme-runtime")).to_have_count(1, timeout=90_000)
    response = context.request.get(origin + "/api/method/qorg.qorg.design_system.api.get_ui_configuration")
    assert response.ok and response.json()["message"]["user_theme_mode"] == expected
    expect(page.locator("html")).to_have_attribute("data-theme", expected.lower(), timeout=90_000)
    assert page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--qorg-brand-primary').trim()")
    print(f"PASS: configured {expected} theme applied in isolated role session", flush=True)


def verify_roles(browser, origin, output):
    officer = login(browser, origin, OFFICER)
    try:
        page = officer.new_page()
        verify_theme(page, officer, origin, "Light", "Procurement Officer")
        page.evaluate("""() => frappe.new_doc("Procurement Method", {
            naming_series: "PRO-.YYYY.-.#####", procurement_mode: "Direct"
        })""")
        page.wait_for_function("""() => window.cur_frm?.doctype === 'Procurement Method'
            && cur_frm.is_new()""", timeout=60_000)
        field = page.locator('.frappe-control[data-fieldname="method_name"] input:visible')
        expect(field).to_be_visible()
        field.fill(SUBJECT)
        field.press("Tab")
        page.locator(".page-actions:visible").get_by_role("button", name="Save", exact=True).click()
        page.wait_for_function("""() => window.cur_frm?.doctype === 'Procurement Method'
            && !cur_frm.is_new() && cur_frm.doc.docstatus === 0""", timeout=60_000)
        name = page.evaluate("() => cur_frm.doc.name")
        endpoint = origin + "/api/resource/Procurement%20Method/" + quote(name, safe="")
        record = officer.request.get(endpoint)
        assert record.ok and record.json()["data"]["docstatus"] == 0
        expect(page.locator(".page-actions:visible").get_by_role("button", name="Submit", exact=True)).to_have_count(0)
        # Call the native backend explicitly: hiding an action is insufficient.
        denied = officer.request.post(origin + "/api/method/frappe.client.submit",
            headers={"X-Frappe-CSRF-Token": page.evaluate("() => frappe.csrf_token")},
            data={"doc": record.json()["data"]})
        assert not denied.ok, "Procurement Officer must not submit a draft directly through RPC"
        assert denied.json().get("exc_type") == "PermissionError", (denied.status, denied.json().get("exc_type"))
        assert officer.request.get(endpoint).json()["data"]["docstatus"] == 0
        page.screenshot(path=str(output / "procurement-officer-draft.png"), full_page=True)
        print("PASS: officer Desk draft, no Submit, server permission denied, persisted Draft", flush=True)
    except Exception:
        page.screenshot(path=str(output / "procurement-officer-failure.png"), full_page=True)
        raise
    finally:
        officer.close()

    manager = login(browser, origin, MANAGER)
    try:
        page = manager.new_page()
        verify_theme(page, manager, origin, "Dark", "Procurement Manager")
        verify_procurement_method(page, manager, origin, output, subject=SUBJECT,
                                  officer_draft=name, evidence_prefix="procurement-manager")
        print("PASS: manager approved officer draft, cancelled, amended and resubmitted", flush=True)
    except Exception:
        page.screenshot(path=str(output / "procurement-manager-failure.png"), full_page=True)
        raise
    finally:
        manager.close()
