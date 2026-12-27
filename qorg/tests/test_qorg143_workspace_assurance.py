"""Configured presentation regressions, independent of a running Frappe site."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod
from qorg.tests.test_qorg143_remediation import load, ROOT


class ConfiguredPresentationTests(Base):
    def setUp(self):
        super().setUp()
        self.workspace = mod("workspace_presentation", _allowed=Mock(return_value=True),
                             build_metric_rows=Mock(return_value=[]), _filters=Mock(return_value={}))
        self.settings = Doc(my_work_page_metrics_mode="Configured Only")
        self.f.get_cached_doc = Mock(side_effect=lambda dt: self.settings if dt == "Experience Settings" else Doc())
        self.f.get_roles = Mock(return_value=["System Manager"])
        self.f._dict = lambda obj: Doc(**obj)
        self.modules = patch.dict(sys.modules, {
            "qorg.qorg.experience.workspace_presentation": self.workspace,
            "qorg.qorg.experience.page_access": mod("page_access", validate_company=lambda c,u:c),
            "qorg.qorg.experience.page_configuration": mod("page_configuration", effective_page_settings=lambda p:{"enable_my_work":True, "page_card_columns":4}),
            "qorg.qorg.experience.executive_brief": mod("executive_brief", KPI_DEFINITIONS=[], _count=Mock()),
        })
        self.modules.start(); self.addCleanup(self.modules.stop)
        self.p = load("qorg.qorg.experience.page_presentation", "experience/page_presentation.py")

    def test_empty_page_never_falls_back_to_native_indicators(self):
        for mode in ("Configured Only", "Hide", "Extend Defaults", "Defaults Only"):
            self.settings.my_work_page_metrics_mode = mode
            result = self.p.build_page_presentation("my-work-center")
            self.assertEqual(result["page_items"], [])
            self.assertTrue(result["my_work_cards_managed"])
            self.assertEqual(result["modes"]["metrics"], "Hide" if mode=="Hide" else "Configured Only")

    def test_hide_suppresses_saved_rows(self):
        self.settings.my_work_page_metrics_mode = "Hide"
        self.settings.my_work_page_metrics = [Doc(name="row", idx=1, label="Test", enabled=1, doctype_name="Task")]
        result = self.p.build_page_presentation("my-work-center")
        self.assertEqual(result["page_items"], [])
        self.workspace.build_metric_rows.assert_called_once_with([], limit=0)

    def test_same_widget_can_be_used_twice_and_disabled_row_not_resolved(self):
        widget = Doc(enabled=1, widget_type="Metric", data_source_type="Multiple DocTypes",
                     provider_method="qorg.qorg.experience.widget_multi_sources.get_multi_metric")
        self.f.get_doc.return_value = widget
        self.f.db.exists.return_value = True
        rows = [Doc(name="A", idx=1, label="A", enabled=1, widget_definition="W"),
                Doc(name="B", idx=2, label="B", enabled=1, widget_definition="W"),
                Doc(name="C", idx=3, label="C", enabled=0, widget_definition="W")]
        provider = Mock(return_value={"value":7,"breakdown":[]})
        with patch.dict(sys.modules, {"qorg.qorg.experience.widget_multi_sources":mod("multi", get_multi_metric=provider)}):
            result = self.p.build_configured_items(rows)
        self.assertEqual([r["row_id"] for r in result["page_items"]], ["A","B"])
        self.assertEqual(provider.call_count, 2)

    def test_chart_uses_saved_widget_and_its_group_data(self):
        widget=Doc(enabled=1,widget_type="Chart",data_source_type="DocType",
                   provider_method="qorg.qorg.experience.widget_data_sources.get_metric",metric_source_doctype="Task")
        self.f.get_doc.return_value=widget
        self.f.db.exists.return_value=True
        self.f.get_meta.return_value=Mock(get_field=Mock(return_value=Doc(fieldtype="Select")))
        row=Doc(name="CH",idx=1,label="Tasks",enabled=1,widget_definition="W",as_dict=lambda:{"doctype_name":"Task"})
        provider=Mock(return_value={"kind":"chart","rows":[{"label":"Open","value":4}],"total":4,"group_field":"status","filters":{}})
        with patch.dict(sys.modules,{"qorg.qorg.experience.widget_data_sources":mod("data",get_grouped_data=provider)}):
            result=self.p.build_configured_items([row])
        self.assertEqual(result["page_items"][0]["content_type"],"Chart")
        self.assertEqual(result["page_items"][0]["rows"][0]["value"],4)


    def test_task_value_change_notification_declares_field(self):
        data=json.loads((ROOT/"qorg/task_management/notifications.json").read_text())
        for record in data:
            if record["event"]=="Value Change":
                self.assertTrue(record.get("value_changed"))
