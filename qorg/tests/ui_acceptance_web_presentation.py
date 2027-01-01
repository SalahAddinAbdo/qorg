"""Visual and interaction smoke for native Web Forms in the disposable site."""
from playwright.sync_api import expect
from ui_acceptance_roles import login


def verify_disabled_login(browser, origin):
    """Disabled presentation must leave native authentication usable, including
    after the compatibility adapter has moved native sections into its shell."""
    context = browser.new_context()
    page = context.new_page()
    try:
        # Override only the presentation response, not authentication itself.
        page.route("**/api/method/qorg.qorg.design_system.api.get_login_experience**",
                   lambda route: route.fulfill(json={"message": {"enable_login_experience": 0}}))
        with page.expect_response(lambda response: "get_login_experience" in response.url):
            page.goto(origin + "/login", wait_until="domcontentloaded")
        expect(page.locator(".qorg-login-shell")).to_have_count(0, timeout=30_000)
        expect(page.locator(".for-login")).to_be_visible(timeout=30_000)
        assert page.locator(".for-forgot").count() > 0, "native recovery section was removed"
        assert page.evaluate("() => !document.documentElement.dataset.qorgLoginMounted")
        print("PASS: disabling login presentation restores native authentication", flush=True)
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
            expect(form.locator(".qorg-web-select__trigger")).to_have_count(0)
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
