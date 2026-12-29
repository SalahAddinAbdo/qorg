"""Design configuration contracts exercised with explicit Frappe doubles."""
import sys
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod


class DesignRuntimeTests(Base):
    def setUp(self):
        super().setUp()
        self.service = load("qorg.qorg.design_system.service", "design_system/service.py")
        document = mod("frappe.model.document", Document=object)
        with patch.dict(sys.modules, {"frappe.model.document": document}):
            self.controller = load("qorg.qorg.doctype.design_system_settings.design_system_settings",
                                   "doctype/design_system_settings/design_system_settings.py")
        self.settings = Doc(tuple(self.service.DEFAULTS), **self.service.DEFAULTS)
        self.settings.meta.get_label = lambda field: field
        self.f.get_single = Mock(return_value=self.settings)

    def test_typography_limits_match_runtime(self):
        self.controller.DesignSystemSettings._validate_typography(self.settings)
        tokens = self.service.get_ui_tokens()
        for field in self.service.TYPOGRAPHY_RANGES:
            self.assertEqual(tokens[field], self.settings[field])
        self.settings.font_size_base = 25
        with self.assertRaises(Denied):
            self.controller.DesignSystemSettings._validate_typography(self.settings)
        self.assertEqual(self.service.get_ui_tokens()["font_size_base"], 24)

    def test_font_url_checked_before_public_use(self):
        validate = self.service.validated_font_stylesheet_url
        for bad in ("https://", "https://[", "https://example.test:bad/font.css", "https://user@example.test/font.css", "http://example.test/font.css"):
            self.assertIsNone(validate("Custom Web Font", bad))
        self.assertEqual(validate("Custom Web Font", "https://example.test/font.css"), "https://example.test/font.css")
        self.assertIsNone(validate("Google Fonts", "https://example.test/font.css"))
        self.assertEqual(validate("Google Fonts", "https://fonts.googleapis.com/css2?family=Almarai"), "https://fonts.googleapis.com/css2?family=Almarai")

    def test_zero_workspace_settings_preserved(self):
        m = load("qorg.qorg.experience.workspace_presentation", "experience/workspace_presentation.py")
        self.f.db.get_value.return_value = "PRESENTATION"
        self.f.get_doc.return_value = Record(actions=[], metrics=[], title="Title")
        self.f.get_cached_doc.return_value = Record(workspace_widget_radius=0, workspace_widget_hover_lift=0)
        result = m.get_workspace_presentation(workspace="Workspace")
        self.assertEqual(result["card_radius"], 0)
        self.assertEqual(result["hover_lift"], 0)
        self.f.get_cached_doc.return_value = Record()
        result = m.get_workspace_presentation(workspace="Workspace")
        self.assertEqual(result["hover_lift"], 2)
