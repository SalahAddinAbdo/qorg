"""Regression coverage for first-paint native login settings."""
import json
import re
import sys
import unittest
from types import ModuleType
from unittest.mock import patch

from qorg.tests.test_qorg143_remediation import load


class LoginBootstrapTests(unittest.TestCase):
    def test_only_login_receives_safe_public_configuration(self):
        api = ModuleType("qorg.qorg.design_system.api")
        service = ModuleType("qorg.qorg.design_system.service")
        config = {"enable_login_experience": 1, "login_footer_text": "</script><script>&\u2028"}
        api.get_login_experience = lambda: config.copy()
        service.get_local_font_faces = lambda: []
        with patch.dict(sys.modules, {api.__name__: api, service.__name__: service}):
            module = load("qorg.qorg.design_system.login_bootstrap", "design_system/login_bootstrap.py")
            other = {"path": "printview", "head_html": "existing"}
            module.update_login_context(other)
            self.assertEqual(other["head_html"], "existing")
            ctx = {"path": "login", "head_html": "existing"}
            module.update_login_context(ctx)
            self.assertTrue(ctx["no_cache"])
            self.assertTrue(ctx["head_html"].startswith("existing"))
            payload = re.search(r'id="qorg-login-bootstrap">(.*?)</script>', ctx["head_html"]).group(1)
            self.assertNotIn("<", payload)
            self.assertEqual(json.loads(payload)["login_footer_text"], config["login_footer_text"])
            self.assertIn("3000", ctx["head_html"])
            config["enable_login_experience"] = 0
            disabled = {"path": "login"}
            module.update_login_context(disabled)
            self.assertIn('"enable_login_experience": 0', disabled["head_html"])

    def test_missing_configuration_leaves_native_page_available(self):
        api = ModuleType("qorg.qorg.design_system.api")
        service = ModuleType("qorg.qorg.design_system.service")
        def unavailable():
            raise RuntimeError("settings unavailable")
        api.get_login_experience = unavailable
        service.get_local_font_faces = lambda: []
        with patch.dict(sys.modules, {api.__name__: api, service.__name__: service}):
            module = load("qorg.qorg.design_system.login_bootstrap", "design_system/login_bootstrap.py")
            ctx = {"path": "login"}
            module.update_login_context(ctx)
            self.assertEqual(ctx, {"path": "login"})
