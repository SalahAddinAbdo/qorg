"""Real Desk rating and server denial through separate employee sessions."""
import json
from urllib.parse import quote

from playwright.sync_api import expect
from ui_acceptance_roles import login

ACTUAL = "ci-uat-passenger@example.com"
INELIGIBLE = ("ci-uat-absent@example.com", "ci-uat-nonpassenger@example.com")


def verify_passenger_feedback(browser, origin, output):
    collection = origin + "/api/resource/Trip%20Feedback"
    context = login(browser, origin, ACTUAL)
    page = context.new_page()
    try:
        response = context.request.get(collection, params={
            "fields": json.dumps(["name", "vehicle_trip", "reviewer"]),
            "filters": json.dumps([["reviewer_user", "=", ACTUAL]]),
        })
        assert response.ok, response.status
        rows = response.json()["data"]
        assert len(rows) == 1, rows
        name, trip, reviewer = (rows[0][field] for field in ("name", "vehicle_trip", "reviewer"))
        endpoint = collection + "/" + quote(name, safe="")
        page.goto(origin + "/desk/trip-feedback/" + quote(name, safe=""), wait_until="domcontentloaded")
        page.wait_for_function("""name => window.cur_frm?.doctype === 'Trip Feedback'
            && cur_frm.doc.name === name && cur_frm.doc.docstatus === 0""", arg=name, timeout=90_000)
        roles = page.evaluate("() => frappe.user_roles")
        assert "Employee" in roles and "System Manager" not in roles, roles
        grid = page.locator('.frappe-control[data-fieldname="items"]:visible')
        grid.locator(".grid-row .btn-open-row").first.click()
        star = grid.locator('.grid-row-open .frappe-control[data-fieldname="rating"] .control-input svg[data-rating="5"]:visible')
        expect(star).to_be_visible(timeout=30_000)
        box = star.bounding_box()
        star.click(position={"x": box["width"] * 0.75, "y": box["height"] * 0.5})
        page.wait_for_function("() => cur_frm.doc.items[0].rating === 1")
        # The native v16 grid form freezes the parent toolbar until collapsed.
        # Close it as a user would instead of bypassing the backdrop.
        grid.locator(".grid-row-open .grid-collapse-row:visible").click()
        expect(grid.locator(".grid-row-open")).to_have_count(0, timeout=30_000)
        expect(page.locator("#freeze.grid-form:visible")).to_have_count(0, timeout=30_000)
        page.locator(".page-actions:visible").get_by_role("button", name="Save", exact=True).click()
        page.wait_for_function("() => !cur_frm.is_dirty() && cur_frm.doc.driver_rating === 5", timeout=60_000)
        page.locator(".page-actions:visible").get_by_role("button", name="Submit", exact=True).click()
        page.locator(".modal:visible").get_by_role("button", name="Yes", exact=True).click()
        page.wait_for_function("() => cur_frm.doc.docstatus === 1", timeout=60_000)
        record = context.request.get(endpoint)
        assert record.ok
        data = record.json()["data"]
        assert data["docstatus"] == 1 and data["driver_rating"] == 5 and data["reviewer"] == reviewer
        page.screenshot(path=str(output / "trip-feedback-confirmed-passenger.png"), full_page=True)
        print("PASS: confirmed passenger rated five stars in Desk and submitted", flush=True)
    except Exception:
        print("Passenger Desk validation message:", page.locator(".modal:visible").all_inner_texts(), flush=True)
        page.screenshot(path=str(output / "trip-feedback-passenger-failure.png"), full_page=True)
        raise
    finally:
        context.close()

    for user in INELIGIBLE:
        context = login(browser, origin, user)
        page = context.new_page()
        try:
            page.goto(origin + "/desk/trip-feedback", wait_until="domcontentloaded")
            page.wait_for_function("""() => window.frappe?.get_route?.()?.[0] === 'List'
                && frappe.get_route()?.[1] === 'Trip Feedback'""", timeout=90_000)
            response = context.request.get(collection, params={
                "filters": json.dumps([["vehicle_trip", "=", trip]]),
            })
            assert response.ok and response.json()["data"] == [], response.status
            denied = context.request.get(endpoint)
            assert not denied.ok and denied.json().get("exc_type") in ("PermissionError", "DoesNotExistError")
            headers = {"X-Frappe-CSRF-Token": page.evaluate("() => frappe.csrf_token")}
            # Test both identity inferred from the session and a forged reviewer.
            for values in ({"vehicle_trip": trip}, {"vehicle_trip": trip, "reviewer": reviewer}):
                denied = context.request.post(origin + "/api/method/frappe.client.insert",
                    headers=headers, data={"doc": {"doctype": "Trip Feedback", **values}})
                assert not denied.ok and denied.json().get("exc_type") == "PermissionError", (
                    user, denied.status, denied.json().get("exc_type"))
            page.screenshot(path=str(output / ("trip-feedback-" + user.split("@")[0] + ".png")), full_page=True)
            print(f"PASS: {user} cannot list, read, create or impersonate passenger feedback", flush=True)
        except Exception:
            page.screenshot(path=str(output / ("trip-feedback-" + user.split("@")[0] + "-failure.png")), full_page=True)
            raise
        finally:
            context.close()
