import re

import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.design_system.service import TYPOGRAPHY_RANGES, validated_font_stylesheet_url

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class DesignSystemSettings(Document):
    def validate(self):
        self._validate_colors()
        self._validate_dimensions()
        self._validate_typography()
        self._validate_font_source()
        self._validate_font_weights()
        self._validate_login_slides()
        self._validate_quick_actions()
        self._validate_desktop_home()

    def on_update(self):
        if any(self.has_value_changed(name) for name in ("primary_font_family", "arabic_font_family", "font_stylesheet_url", "font_source")):
            from qorg.qorg.project_management.print_settings_integration import sync_print_font_options
            sync_print_font_options(design_settings=self)

    def _validate_colors(self):
        for field in self.meta.fields:
            if field.fieldtype != "Color" or not self.get(field.fieldname):
                continue
            if not HEX_RE.fullmatch(str(self.get(field.fieldname)).strip()):
                frappe.throw(_("{0} must use #RRGGBB format.").format(field.label or field.fieldname))

    def _validate_dimensions(self):
        height_fields = {"desk_field_height", "desk_button_height", "web_field_height", "web_button_height", "sidebar_item_height", "menu_item_height"}
        padding_fields = {"sidebar_item_padding", "menu_item_padding"}
        for field in self.meta.fields:
            name = field.fieldname
            if field.fieldtype != "Int" or self.get(name) in (None, ""):
                continue
            value = int(self.get(name) or 0)
            if name in height_fields and not 24 <= value <= 64:
                frappe.throw(_("{0} must be between 24 and 64 pixels.").format(field.label))
            if "radius" in name and not 0 <= value <= 48:
                frappe.throw(_("{0} must be between 0 and 48 pixels.").format(field.label))
            if name in padding_fields and not 0 <= value <= 32:
                frappe.throw(_("{0} must be between 0 and 32 pixels.").format(field.label))
            if name == "workspace_widget_hover_lift" and not 0 <= value <= 8:
                frappe.throw(_("{0} must be between 0 and 8 pixels.").format(field.label))
            native_ranges = {
                "native_content_max_width": (960, 1920, "pixels"),
                "native_page_padding": (8, 64, "pixels"),
                "native_section_spacing": (8, 40, "pixels"),
                "native_surface_shadow": (0, 20, "percent"),
                "native_hover_lift": (0, 4, "pixels"),
                "journey_marker_size": (16, 36, "pixels"),
                "journey_stage_min_width": (120, 280, "pixels"),
            }
            if name in native_ranges:
                minimum, maximum, unit = native_ranges[name]
                if not minimum <= value <= maximum:
                    frappe.throw(_("{0} must be between {1} and {2} {3}.").format(field.label, minimum, maximum, unit))
            desktop_home_ranges = {
                "desktop_home_metric_limit": (1, 6),
                "desktop_home_quick_action_limit": (1, 8),
                "desktop_home_app_columns": (3, 6),
                "desktop_home_tablet_columns": (2, 4),
                "desktop_home_mobile_columns": (1, 3),
            }
            if name in desktop_home_ranges:
                minimum, maximum = desktop_home_ranges[name]
                if not minimum <= value <= maximum:
                    frappe.throw(_("{0} must be between {1} and {2}.").format(field.label, minimum, maximum))

    def _validate_typography(self):
        values = [(name, int(self.get(name) or 0)) for name in TYPOGRAPHY_RANGES if self.meta.has_field(name)]
        for name, value in values:
            minimum, maximum = TYPOGRAPHY_RANGES[name]
            if not minimum <= value <= maximum:
                frappe.throw(_("{0} must be between {1} and {2} pixels.").format(
                    self.meta.get_label(name), minimum, maximum
                ))
        for previous, current in zip(values, values[1:]):
            if current[1] < previous[1]:
                frappe.throw(_("Typography sizes must be ascending. {0} cannot be smaller than {1}.").format(self.meta.get_label(current[0]), self.meta.get_label(previous[0])))
        for name in ("body_line_height", "paragraph_line_height", "heading_line_height"):
            if self.meta.has_field(name) and not 1.0 <= float(self.get(name) or 0) <= 2.0:
                frappe.throw(_("{0} must be between 1.0 and 2.0.").format(self.meta.get_label(name)))

    def _validate_font_weights(self):
        if not self.meta.has_field("font_weights"):
            return
        values = []
        for part in str(self.font_weights or "").split(","):
            part = part.strip()
            if not part:
                continue
            if not part.isdigit() or int(part) < 100 or int(part) > 900 or int(part) % 100:
                frappe.throw(_("Font Weights must be comma-separated values from 100 to 900 in increments of 100."))
            values.append(int(part))
        if not values:
            frappe.throw(_("At least one Font Weight is required."))

    def _validate_font_source(self):
        if not self.meta.has_field("font_source"):
            return
        source = self.font_source or "Frappe Default"
        url = str(self.font_stylesheet_url or "").strip()
        if source in ("Google Fonts", "Custom Web Font"):
            if not url:
                frappe.throw(_("Font Stylesheet URL is required for the selected font source."))
            if not validated_font_stylesheet_url(source, url):
                if source == "Google Fonts":
                    frappe.throw(_("Google Fonts must use the official HTTPS fonts.googleapis.com or fonts.gstatic.com URL."))
                frappe.throw(_("Font Stylesheet URL must be a valid HTTPS URL without credentials."))


    def _validate_login_slides(self):
        if self.meta.has_field("login_slides") and len(self.login_slides or []) > 6:
            frappe.throw(_("A maximum of six login slides is allowed."))
        if self.meta.has_field("login_image_panel_width") and not 35 <= int(self.login_image_panel_width or 48) <= 60:
            frappe.throw(_("Image Panel Width must be between 35% and 60%."))
        if self.meta.has_field("login_slide_interval") and not 3 <= int(self.login_slide_interval or 6) <= 30:
            frappe.throw(_("Slide Interval must be between 3 and 30 seconds."))

    def _validate_quick_actions(self):
        self._validate_unique_quick_create_items()
        self._validate_open_items()

    def _validate_unique_quick_create_items(self):
        seen = set()
        for row in self.quick_create_items or []:
            if not row.reference_doctype:
                continue
            if row.reference_doctype in seen:
                frappe.throw(
                    _("Document Type {0} is duplicated in Quick Create Items.").format(
                        frappe.bold(row.reference_doctype)
                    )
                )
            seen.add(row.reference_doctype)

    def _validate_open_items(self):
        reference_fields = {"Page": "page", "Report": "report", "DocType": "reference_doctype"}
        seen = set()

        for row in self.open_items or []:
            fieldname = reference_fields.get(row.resource_type)
            if not fieldname:
                frappe.throw(_("Open Item row {0} has an invalid Resource Type.").format(row.idx))

            reference = row.get(fieldname)
            if not reference:
                frappe.throw(
                    _("{0} is required in Open Item row {1}.").format(_(row.resource_type), row.idx)
                )

            for other_field in set(reference_fields.values()) - {fieldname}:
                row.set(other_field, None)

            key = (row.resource_type, reference)
            if key in seen:
                frappe.throw(
                    _("{0} {1} is duplicated in Open Items.").format(
                        _(row.resource_type), frappe.bold(reference)
                    )
                )
            seen.add(key)

    def _validate_desktop_home(self):
        self.desktop_home_metric_limit = self._clamp_desktop_value("desktop_home_metric_limit", 4, 1, 12)
        self.desktop_home_quick_action_limit = self._clamp_desktop_value("desktop_home_quick_action_limit", 6, 1, 12)
        self.desktop_home_app_columns = self._clamp_desktop_value("desktop_home_app_columns", 5, 3, 7)
        self.desktop_home_tablet_columns = self._clamp_desktop_value("desktop_home_tablet_columns", 3, 2, 4)
        self.desktop_home_mobile_columns = self._clamp_desktop_value("desktop_home_mobile_columns", 2, 1, 3)
        self._validate_desktop_shortcuts()
        self._validate_desktop_metrics()

    def _clamp_desktop_value(self, fieldname, default, minimum, maximum):
        try:
            value = int(self.get(fieldname) or default)
        except (TypeError, ValueError):
            value = default
        return max(minimum, min(maximum, value))

    def _validate_desktop_shortcuts(self):
        reference_fields = {
            "New Document": "reference_doctype", "Open List": "reference_doctype",
            "Open Page": "page", "Open Report": "report", "Open Workspace": "workspace",
        }
        seen = set()
        for row in self.desktop_home_shortcuts or []:
            action = row.action_type or "New Document"
            fieldname = reference_fields.get(action)
            if not fieldname:
                frappe.throw(_("Invalid action type in Desktop Shortcut row {0}.").format(row.idx))
            reference = row.get(fieldname)
            if not reference:
                frappe.throw(_("A reference is required in Desktop Shortcut row {0}.").format(row.idx))
            for other in set(reference_fields.values()) - {fieldname}:
                row.set(other, None)
            if action in ("New Document", "Open List") and frappe.get_meta(reference).istable:
                frappe.throw(_("Child DocType {0} cannot be used in Desktop Shortcut row {1}.").format(frappe.bold(reference), row.idx))
            key = (action, reference)
            if key in seen:
                frappe.throw(_("Desktop Shortcut {0} is duplicated.").format(frappe.bold(reference)))
            seen.add(key)
            try:
                row.sequence = max(0, min(int(row.sequence or 10), 9999))
            except (TypeError, ValueError):
                row.sequence = 10

    def _validate_desktop_metrics(self):
        rows = self.desktop_home_metrics or []
        if len(rows) > 12:
            frappe.throw(_("Desktop Home can contain at most 12 metric cards."))
        operators = {"Equals", "Not Equals", "Greater Than", "Greater Than or Equal", "Less Than", "Less Than or Equal", "Contains", "Not Contains", "Is Set", "Is Not Set"}
        for row in rows:
            if not row.doctype_name:
                frappe.throw(_("DocType is required in Desktop Metric row {0}.").format(row.idx))
            meta = frappe.get_meta(row.doctype_name)
            if meta.istable:
                frappe.throw(_("Child DocType {0} cannot be used in Desktop Metric row {1}.").format(frappe.bold(row.doctype_name), row.idx))
            valid_fields = {field.fieldname for field in meta.fields} | {"name", "owner", "creation", "modified", "docstatus"}
            for index in (1, 2):
                fieldname = row.get(f"filter_{index}_field")
                operator = row.get(f"filter_{index}_operator")
                value = row.get(f"filter_{index}_value")
                if not fieldname:
                    continue
                if fieldname not in valid_fields:
                    frappe.throw(_("Invalid filter field {0} in Desktop Metric row {1}.").format(fieldname, row.idx))
                if operator not in operators:
                    frappe.throw(_("Invalid filter operator in Desktop Metric row {0}.").format(row.idx))
                if operator not in ("Is Set", "Is Not Set") and value in (None, ""):
                    frappe.throw(_("A filter value is required in Desktop Metric row {0}.").format(row.idx))
            action = row.click_action or "Open Filtered List"
            if action == "Open Report" and not row.report:
                frappe.throw(_("Report is required in Desktop Metric row {0}.").format(row.idx))
            if action == "Open Workspace" and not row.workspace:
                frappe.throw(_("Workspace is required in Desktop Metric row {0}.").format(row.idx))
            if row.color_source == "Custom" and (not HEX_RE.fullmatch(row.primary_color or "") or not HEX_RE.fullmatch(row.secondary_color or "")):
                frappe.throw(_("Two valid custom colors are required in Desktop Metric row {0}.").format(row.idx))



@frappe.whitelist()
def list_local_fonts():
    """Read bundled font filenames, not arbitrary user paths. No filesystem write."""
    import re
    from pathlib import Path

    folder = Path(__file__).resolve().parents[3] / "public" / "fonts"
    families = {}
    if folder.is_dir():
        for font in folder.iterdir():
            if not font.is_file() or font.suffix.lower() not in (".woff2", ".woff", ".ttf", ".otf"):
                continue
            match = re.fullmatch(r"([A-Za-z][A-Za-z0-9_-]{1,60})-(100|200|300|400|500|600|700|800|900)(?:-(arabic|latin))?", font.stem)
            if not match:
                continue
            name, weight, subset = match.groups()
            record = families.setdefault(name, {"name": name, "weights": set(), "subsets": set()})
            record["weights"].add(int(weight))
            if subset:
                record["subsets"].add(subset)
    return [{"name": f["name"], "weights": sorted(f["weights"]),
             "language": "ar" if f["subsets"] == {"arabic"} else "en" if f["subsets"] == {"latin"} else "both"}
            for f in sorted(families.values(), key=lambda x: x["name"].lower())]


@frappe.whitelist()
def validate_google_font_family(family):
    """Validate one Google CSS2 family using a fixed HTTPS origin; no arbitrary URLs."""
    import re
    import urllib.request
    import urllib.error
    from urllib.parse import urlencode

    family = str(family or "").strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 -]{1,68}", family):
        frappe.throw(_("Enter a valid Google Fonts family name."))

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise urllib.error.HTTPError(req.full_url, code, "Unexpected Google Fonts redirect", headers, fp)

    opener = urllib.request.build_opener(NoRedirect)
    # First test 400 and 700; not all families offer both. Fall back to default.
    for weights in ("400;700", "400", None):
        query = [("family", family + (":wght@" + weights if weights else "")), ("display", "swap")]
        url = "https://fonts.googleapis.com/css2?" + urlencode(query)
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; QOrgFontValidator/1.0)", "Accept": "text/css"})
        try:
            with opener.open(request, timeout=5) as response:
                if response.status != 200:
                    continue
                css = response.read(180000).decode("utf-8", "replace")
                if "@font-face" not in css or "font-family:" not in css:
                    continue
                declared = re.findall(r"font-family:\s*['\"]?([^;'\"}]+)", css, re.I)
                if not any(name.strip().casefold() == family.casefold() for name in declared):
                    continue
                return {"family": family, "weights": [400, 700] if weights == "400;700" else [400], "url": url}
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    frappe.throw(_("Google Fonts could not verify this font. Check its name and server internet access."))
