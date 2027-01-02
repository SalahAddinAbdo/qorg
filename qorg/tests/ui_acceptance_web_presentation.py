"""Visual and interaction smoke for native Web Forms in the disposable site."""
import json
import re

from playwright.sync_api import expect
from ui_acceptance_roles import login


BOOTSTRAP = re.compile(r'(<script type="application/json" id="qorg-login-bootstrap">)(.*?)(</script>)', re.S)


def verify_login_bootstrap(browser, origin):
    """Fresh guest navigation has authoritative settings before native markup paints."""
    context = browser.new_context()
    page = context.new_page()
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    try:
        response = page.goto(origin + "/login", wait_until="domcontentloaded")
        assert response.ok
        match = BOOTSTRAP.search(response.text())
        assert match, "Login server bootstrap is missing"
        config = json.loads(match.group(2))
        assert config.get("theme") and config.get("ui_tokens")
        if str(config.get("enable_login_experience")) in ("1", "True"):
            expect(page.locator(".qorg-login-shell")).to_be_visible(timeout=30_000)
            page.wait_for_function("() => document.documentElement.dataset.qorgLoginReady === '1'")
        expect(page.locator(".for-login")).to_be_visible(timeout=30_000)
        assert page.evaluate("() => !document.documentElement.dataset.qorgLoginPending")
        assert not any("get_login_experience" in url or "get_ui_configuration" in url for url in requests), requests
        print("PASS: guest login uses server settings without an extra settings request", flush=True)
    finally:
        context.close()


def verify_disabled_login(browser, origin):
    """Disabled presentation must override stale local storage and preserve native authentication."""
    context = browser.new_context()
    page = context.new_page()
    try:
        page.add_init_script("localStorage.setItem('qorg-login-experience-v1.3', JSON.stringify({enable_login_experience: 1}))")
        def disabled_page(route):
            response = route.fetch()
            def disable(match):
                config = json.loads(match.group(2))
                config["enable_login_experience"] = 0
                payload = json.dumps(config).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
                return match.group(1) + payload + match.group(3)
            body, replaced = BOOTSTRAP.subn(disable, response.text(), count=1)
            assert replaced == 1, "Login server bootstrap is missing"
            route.fulfill(response=response, body=body)
        page.route(origin + "/login", disabled_page)
        page.goto(origin + "/login", wait_until="domcontentloaded")
        expect(page.locator(".qorg-login-shell")).to_have_count(0, timeout=30_000)
        expect(page.locator(".for-login")).to_be_visible(timeout=30_000)
        assert page.locator(".for-forgot").count() > 0, "native recovery section was removed"
        assert page.evaluate("() => !document.documentElement.dataset.qorgLoginMounted && !document.documentElement.dataset.qorgLoginPending")
        print("PASS: disabled login overrides stale settings and preserves native authentication", flush=True)
    finally:
        context.close()


def verify_portal_theme_tokens(page):
    """Use distinct test colors on an actual portal page, without saving settings."""
    computed = page.evaluate("""() => {
        const probe = document.createElement("div");
        probe.className = "qorg-portal";
        probe.style.setProperty("--qorg-button-text", "#19354a");
        probe.style.setProperty("--qorg-control-bg", "#dde4e9");
        probe.style.setProperty("--qorg-web-card-radius", "19px");
        probe.innerHTML = '<nav class="qorg-supplier-nav"><a class="qorg-supplier-nav__link is-active"><span>Active</span></a></nav><div class="qorg-status-grid"><div class="qorg-status-item"><strong>Example</strong></div></div>';
        document.body.append(probe);
        const active = getComputedStyle(probe.querySelector("a span"));
        const status = getComputedStyle(probe.querySelector(".qorg-status-item"));
        const result = {ink: active.color, background: status.backgroundColor, radius: status.borderTopLeftRadius};
        probe.remove();
        return result;
    }""")
    assert computed == {"ink": "rgb(25, 53, 74)", "background": "rgb(221, 228, 233)", "radius": "19px"}, computed


def verify_web_presentation(browser, admin_context, origin, output):
    verify_login_bootstrap(browser, origin)
    verify_disabled_login(browser, origin)
    for language, size in (("en", {"width": 1440, "height": 1000}),
                           ("ar", {"width": 390, "height": 844})):
        context = login(browser, origin, f"ci-uat-web-{language}@example.com")
        page = context.new_page()
        page.set_viewport_size(size)
        try:
            response = page.goto(origin + "/external-profile-form/new?_lang=" + language, wait_until="domcontentloaded")
            assert response.ok, response.status
            form = page.locator(".web-form-container.qorg-managed-presentation")
            expect(form).to_be_visible(timeout=90_000)
            page.wait_for_function("() => window.frappe?.web_form?.fields_dict?.first_name", timeout=90_000)
            assert form.evaluate("(el) => getComputedStyle(el).getPropertyValue('--qorg-web-content-width').trim()") == "980px"
            expect(form.locator(".web-form-stepper")).to_be_visible()
            expect(form.locator(".btn-next:visible")).to_have_count(1)
            expect(form.locator(".experience-webform-steps")).to_have_count(0)
            expect(page.locator("main.container")).to_be_visible()
            expect(form.locator(".tooltip-content:visible")).to_have_count(0)
            expect(page.locator(".qorg-people-nav")).to_have_count(1)
            expect(form.locator(".qorg-people-nav")).to_have_count(0)
            if language == "en":
                control = form.locator(".frappe-control[data-fieldname='preferred_contact_method']")
                trigger = control.locator(".qorg-web-select__trigger")
                expect(trigger).to_be_visible(timeout=60_000)
                trigger.click()
                choices = control.locator(".qorg-web-select__option:not([aria-disabled='true'])")
                expect(choices.first).to_be_visible()
                choices.filter(has_text="Mobile").click()
                expect(trigger).to_have_attribute("aria-expanded", "false")
                assert control.locator("select").input_value() == "Mobile"
                assert page.evaluate("() => frappe.web_form.get_value('preferred_contact_method')") == "Mobile"
            assert form.evaluate("(el) => el.getBoundingClientRect().width") <= min(size["width"], 980) + 1
            assert form.locator(".web-form-footer").evaluate("(el) => getComputedStyle(el).position") == "sticky"
            if language == "ar":
                assert page.evaluate("() => document.documentElement.dir === 'rtl' || getComputedStyle(document.documentElement).direction === 'rtl'")
            # Native Next must not advance while first-page mandatory fields are missing.
            section = page.evaluate("() => frappe.web_form.current_section")
            form.locator(".frappe-control[data-fieldname='first_name'] input").fill("")
            form.locator(".btn-next:visible").click()
            page.wait_for_timeout(300)
            assert page.evaluate("() => frappe.web_form.current_section") == section
            page.screenshot(path=str(output / f"web-profile-{language}.png"), full_page=True)

            if language == "en":
                response = page.goto(origin + "/employment-application", wait_until="domcontentloaded")
                assert response.ok, response.status
                assert "/my-applications" in page.url
                response = page.goto(origin + "/employment-application/new", wait_until="domcontentloaded")
                assert response.ok, response.status
                assert "/opportunities" in page.url

            for route in ("opportunities", "procurement"):
                response = page.goto(origin + "/" + route + "?_lang=" + language, wait_until="domcontentloaded")
                assert response.ok, (route, response.status)
                expect(page.locator(".qorg-portal .qorg-hero")).to_be_visible(timeout=60_000)
                assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 2"), route
                verify_portal_theme_tokens(page)
                page.screenshot(path=str(output / f"web-{route}-{language}.png"), full_page=True)
            print(f"PASS: native Web Form presentation and portal pages ({language}, {size['width']}px)", flush=True)
        except Exception:
            page.screenshot(path=str(output / f"web-presentation-{language}-failure.png"), full_page=True)
            raise
        finally:
            context.close()

    # Standard design remains native; admin is used only to open this form,
    # not as evidence of a supplier's operational permissions.
    page = admin_context.new_page()
    try:
        response = page.goto(origin + "/supplier-registration/new", wait_until="domcontentloaded")
        assert response.ok, response.status
        page.wait_for_function("() => window.frappe?.web_form?.fields_dict?.legal_name", timeout=90_000)
        expect(page.locator(".web-form-container")).to_be_visible()
        assert page.evaluate("() => frappe.web_form_doc.qorg_presentation.enhanced === false")
        expect(page.locator(".web-form-container.qorg-managed-presentation")).to_have_count(0)
        expect(page.locator(".experience-webform-steps")).to_have_count(0)
        page.screenshot(path=str(output / "web-supplier-native.png"), full_page=True)
        print("PASS: Standard Frappe Design leaves native form presentation intact", flush=True)
    except Exception:
        page.screenshot(path=str(output / "web-supplier-native-failure.png"), full_page=True)
        raise
    finally:
        page.close()
