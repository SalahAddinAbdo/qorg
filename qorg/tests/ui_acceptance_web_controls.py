"""Browser-computed Web control coverage for both palettes and directions.

This fixture tests the actual shared styles and native Select enhancement in
isolation, not site permissions, Frappe editor initialization or application data.
The native Web Form site smoke tests complement it.
"""
from pathlib import Path

from playwright.sync_api import expect

PUBLIC = Path(__file__).resolve().parents[1] / "public"
PALETTES = {
    "light": {"page_bg": "#f5f6f7", "surface_bg": "#ffffff", "elevated_bg": "#f9fafb",
              "text": "#213040", "muted_text": "#526575", "control_bg": "#e4eaf0",
              "field_bg": "#dce6ef", "field_text": "#182a3b", "field_border": "#91a5b9",
              "field_focus": "#196c86", "field_placeholder": "#607384", "border": "#bac7d2",
              "button_bg": "#216680", "button_text": "#ffffff", "button_hover": "#194d63",
              "secondary_button_bg": "#d3dde6", "secondary_button_text": "#1a2f42",
              "secondary_button_hover": "#b9c7d4", "link": "#216680", "link_hover": "#184c61",
              "icon": "#455c70"},
    "dark": {"page_bg": "#15202b", "surface_bg": "#1c2b39", "elevated_bg": "#253746",
             "text": "#e6edf3", "muted_text": "#a6bacb", "control_bg": "#304353",
             "field_bg": "#233b4b", "field_text": "#f2f6fa", "field_border": "#59778c",
             "field_focus": "#79bfd4", "field_placeholder": "#a6bacb", "border": "#4f6577",
             "button_bg": "#79bfd4", "button_text": "#142b37", "button_hover": "#9bd5e6",
             "secondary_button_bg": "#344d60", "secondary_button_text": "#e5eef5",
             "secondary_button_hover": "#426178", "link": "#8ecce0", "link_hover": "#b2e3f2",
             "icon": "#abcdde"}
}
MARKUP = """
<!doctype html><html dir="{direction}"><head><meta charset="utf-8"></head>
<body data-doctype="Web Form">
<main class="layout-side-section web-form-container" style="max-width:650px;margin:auto;padding:16px">
 <input id="text" class="form-control" placeholder="Text">
 <input id="readonly" class="form-control" value="Read only" readonly>
 <input id="error" class="form-control" aria-invalid="true">
 <input id="check" type="checkbox" aria-label="Check">
 <input id="file" type="file" aria-label="Attachment">
 <div class="frappe-control" data-fieldtype="Select">
   <label class="control-label">Type</label><div class="control-input">
     <select id="select" class="form-control"><option value="a">Alpha</option><option value="b">Beta</option></select>
   </div>
 </div>
 <div class="input-group"><input id="group" class="form-control"><div class="input-group-append"><button class="btn btn-primary">Action</button></div></div>
 <div class="datepicker"><div class="datepicker--cell -selected-" id="selected-date">15</div></div>
 <div class="multiselect-list"><ul id="multi" class="dropdown-menu"><li class="selectable-item">Item</li></ul></div>
 <div class="ql-toolbar ql-snow" id="toolbar"><button>Bold</button></div>
 <div class="ql-container ql-snow" id="editor"><div class="ql-editor" contenteditable="true">Text</div></div>
 <div class="form-grid" id="grid"><div class="grid-heading-row">Heading</div><div class="grid-row">Row</div></div>
 <div class="attached-file" id="attachment">File</div>
 <div class="modal-content" id="dialog">Dialog
   <div class="modal"><div class="frappe-control form-group" data-fieldtype="Select"><div class="control-input">
     <select id="native" class="form-control"><option>Native</option></select>
     <span class="select-icon xs"></span></div></div></div>
 </div>
 <div class="web-form-actions"><button id="primary" class="btn btn-primary">Save</button><button id="secondary" class="btn btn-secondary">Back</button><button id="disabled" class="btn btn-primary" disabled>Disabled</button><button class="btn btn-primary hide" id="hidden">Hidden</button></div>
</main></body></html>
"""


def rgb(hex_color):
    return "rgb({}, {}, {})".format(*(int(hex_color[i:i + 2], 16) for i in (1, 3, 5)))


def verify_web_control_matrix(browser, output):
    colors = {f"web_{mode}_{name}": value for mode, palette in PALETTES.items()
              for name, value in palette.items()}
    configuration = {"user_theme_mode": "Automatic", "theme": {
        "primary_color": "#216680", "secondary_color": "#baaa74", "colors": colors,
        "sizes": {"web_field_height": 46, "web_field_radius": 9,
                  "web_button_height": 42, "web_button_radius": 11, "web_card_radius": 14}
    }}
    for mode, palette in PALETTES.items():
        for direction in ("ltr", "rtl"):
            page = browser.new_page(color_scheme=mode, viewport={"width": 640, "height": 900})
            try:
                page.set_content(MARKUP.format(direction=direction))
                for filename in ("qorg_ui_tokens.css", "qorg_theme_runtime.css", "qorg_portal.css",
                                 "web_experience_v2.css", "qorg_field_controls.css"):
                    page.add_style_tag(path=str(PUBLIC / "css" / filename))
                page.evaluate("(config) => { window.qorgUIConfiguration = {initial: config}; }", configuration)
                page.add_script_tag(path=str(PUBLIC / "js/qorg_theme_runtime.js"))
                page.add_script_tag(path=str(PUBLIC / "js/qorg_web_select.js"))
                assert page.locator("html").get_attribute("data-qorg-scope") == "web"
                assert page.locator("html").get_attribute("data-qorg-theme-mode") == mode
                assert page.locator("html").evaluate("(e) => getComputedStyle(e).colorScheme") == mode
                def style(selector, name):
                    return page.locator(selector).evaluate("(e, name) => getComputedStyle(e)[name]", name)
                for selector, token in (
                    ("#text", "field_bg"), ("#readonly", "control_bg"),
                    (".qorg-web-select__trigger", "field_bg"), (".datepicker", "elevated_bg"),
                    ("#selected-date", "button_bg"), ("#multi", "elevated_bg"),
                    ("#toolbar", "control_bg"), ("#editor", "field_bg"),
                    ("#attachment", "control_bg"), ("#grid", "surface_bg"), ("#dialog", "elevated_bg"),
                    ("#primary", "button_bg"), ("#secondary", "secondary_button_bg"),
                ):
                    assert style(selector, "backgroundColor") == rgb(palette[token]), (mode, direction, selector, style(selector, "backgroundColor"))
                assert style("#text", "color") == rgb(palette["field_text"])
                assert style("#native", "paddingInlineEnd") == "38px"
                assert style("#native", "paddingInlineStart") == "12px"
                assert style("#check", "accentColor") == rgb("#216680")
                assert page.locator("#file").evaluate("(e) => getComputedStyle(e, '::file-selector-button').backgroundColor") == rgb(palette["secondary_button_bg"])
                assert style("#text", "minHeight") == "46px"
                assert style("#text", "borderTopLeftRadius") == "9px"
                assert style("#primary", "minHeight") == "42px"
                assert style("#primary", "borderTopLeftRadius") == "11px"
                assert style("#error", "borderTopColor") != rgb(palette["field_border"])
                assert style("#group", "borderStartEndRadius") == "0px"
                assert style("#hidden", "display") == "none"
                assert page.locator("#disabled").is_disabled()
                trigger = page.locator(".qorg-web-select__trigger")
                expect(trigger).to_be_visible()
                trigger.click()
                expect(page.locator(".qorg-web-select__list")).to_be_visible()
                assert style(".qorg-web-select__list", "backgroundColor") == rgb(palette["elevated_bg"])
                page.locator(".qorg-web-select__option").filter(has_text="Beta").click()
                assert page.locator("#select").input_value() == "b"
                value = page.locator(".qorg-web-select__value").bounding_box()
                arrow = page.locator(".qorg-web-select__arrow").bounding_box()
                assert (value["x"] < arrow["x"]) == (direction == "ltr")
                page.locator("#select").evaluate("(el) => {el.closest('.frappe-control').classList.add('has-error')}")
                expect(trigger).to_have_attribute("aria-invalid", "true")
                page.locator("#select").evaluate("(el) => {el.disabled = true}")
                expect(trigger).to_be_disabled()
                page.locator("#primary").hover()
                assert style("#primary", "backgroundColor") == rgb(palette["button_hover"])
                page.screenshot(path=str(output / f"web-controls-{mode}-{direction}.png"), full_page=True)
                print(f"PASS: shared website control palette ({mode}, {direction})", flush=True)
            finally:
                page.close()


if __name__ == "__main__":
    import os
    from playwright.sync_api import sync_playwright
    output = Path(os.environ.get("QORG_UI_EVIDENCE_DIR", "web-controls-evidence"))
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            verify_web_control_matrix(browser, output)
        finally:
            browser.close()
