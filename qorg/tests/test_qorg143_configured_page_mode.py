"""Regression: metric modes are fixed, configured content and action modes are independent."""
import json
import sys
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod
from qorg.tests.test_qorg143_remediation import load, ROOT


class FixedMetricModeTests(Base):
    def setUp(self):
        super().setUp()
        self.workspace = mod("workspace_presentation", _allowed=Mock(return_value=True),
                             build_metric_rows=Mock(return_value=[]), _filters=Mock(return_value={}))
        self.settings = Doc()
        self.f.get_cached_doc = Mock(side_effect=lambda dt: self.settings if dt == "Experience Settings" else Doc())
        self.f.get_roles = Mock(return_value=["System Manager"])
        self.f._dict = lambda obj: Doc(**obj)
        self.modules = patch.dict(sys.modules, {
            "qorg.qorg.experience.workspace_presentation": self.workspace,
            "qorg.qorg.experience.page_access": mod("page_access", validate_company=lambda c,u:c),
            "qorg.qorg.experience.page_configuration": mod("page_configuration", effective_page_settings=lambda p:{
                "enable_my_work":True,"enable_executive_brief":True,"enable_experience_preview":True,"page_card_columns":4}),
            "qorg.qorg.experience.executive_brief": mod("executive_brief", KPI_DEFINITIONS=[], _count=Mock()),
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.p = load("qorg.qorg.experience.page_presentation", "experience/page_presentation.py")

    def test_all_three_pages_empty_never_show_native_metrics(self):
        for page, prefix in self.p.PAGES.items():
            for mode in ("Configured Only", "Hide", "Extend Defaults", "Defaults Only", None):
                with self.subTest(page=page, mode=mode):
                    self.settings[f"{prefix}_page_metrics_mode"] = mode
                    result = self.p.build_page_presentation(page)
                    self.assertEqual(result["page_items"], [])
                    self.assertEqual(result["modes"]["metrics"], "Configured Only")
                    self.assertEqual(result["my_work_cards_managed"], page == "my-work-center")
                    self.assertEqual(self.settings[f"{prefix}_page_metrics_mode"], mode)

    def test_existing_enabled_direct_card_keeps_value_and_route(self):
        row = Doc(name="COUNT", idx=1, label="Test Count", enabled=1, doctype_name="Task",
                  click_action="Open Filtered List", filters={"status": ["=", "Open"]}, value=7)
        self.workspace.build_metric_rows.return_value = [row]
        for page, prefix in self.p.PAGES.items():
            for mode in ("Hide", "Extend Defaults", "Defaults Only", "Configured Only"):
                self.settings[f"{prefix}_page_metrics_mode"] = mode
                self.settings[f"{prefix}_page_metrics"] = [row, Doc(name="OFF", idx=2, enabled=0)]
                result = self.p.build_page_presentation(page)
                self.assertEqual([x["row_id"] for x in result["page_items"]], ["COUNT"])
                card = result["page_items"][0]
                self.assertEqual((card["content_type"], card["value"], card["click_action"]), ("Metric",7,"Open Filtered List"))
                self.assertEqual(card["filters"], {"status":["=","Open"]})

    def test_linked_chart_table_list_and_composite_metric_keep_order_and_placement(self):
        types = ["Chart","Table","List","Metric"]
        widgets = {
            kind: Doc(enabled=1, widget_type=kind, label=kind,
                      data_source_type="Multiple DocTypes" if kind=="Metric" else "DocType",
                      metric_source_doctype=None if kind=="Metric" else "Task",
                      provider_method={"Metric":"qorg.qorg.experience.widget_multi_sources.get_multi_metric",
                          "List":"qorg.qorg.experience.widget_record_list.get_record_list"}.get(kind,"qorg.qorg.experience.widget_data_sources.get_metric"))
            for kind in types
        }
        self.f.get_doc.side_effect = lambda dt, name: widgets[name]
        self.f.get_meta.return_value = Mock(get_field=Mock(return_value=Doc(fieldtype="Select")))
        self.f.db.exists.return_value=True
        rows = [Doc(name=kind, idx=i+1, label=kind, enabled=1, widget_definition=kind,
                    display_placement="Automatic" if kind=="Metric" else "After Main Content",
                    display_width="Full Width", as_dict=lambda:{}) for i,kind in enumerate(types)]
        grouped=Mock(side_effect=lambda widget, filters, **kwargs: {"kind":widget.widget_type.lower(),"rows":[{"label":"Open","value":3}],"total":3,"group_field":"status","filters":{}})
        listing=Mock(return_value={"rows":[{"name":"TASK-1","doctype":"Task"}],"total":3,"doctype":"Task","filters":{},
            "item_limit":1,"display_style":"Compact List","show_empty_state":False,
            "show_item_count":False,"show_item_actions":False})
        multi=Mock(return_value={"value":9,"breakdown":[]})
        with patch.dict(sys.modules,{
            "qorg.qorg.experience.widget_data_sources":mod("data",get_grouped_data=grouped),
            "qorg.qorg.experience.widget_record_list":mod("record",get_record_list=listing),
            "qorg.qorg.experience.widget_multi_sources":mod("multi",get_multi_metric=multi),
        }):
            for page,prefix in self.p.PAGES.items():
                self.settings[f"{prefix}_page_metrics_mode"]="Defaults Only"
                self.settings[f"{prefix}_page_metrics"]=rows
                result=self.p.build_page_presentation(page)
                self.assertEqual([x["content_type"] for x in result["page_items"]],types)
                self.assertEqual(result["page_items"][0]["placement"],"After Main Content")
                self.assertEqual(result["page_items"][0]["display_width"],"Full Width")
                self.assertEqual(result["page_items"][-1]["value"],9)
                record_list = result["page_items"][2]
                self.assertEqual(record_list["item_limit"], 1)
                self.assertEqual(record_list["display_style"], "Compact List")
                self.assertFalse(record_list["show_empty_state"])
                self.assertFalse(record_list["show_item_count"])
                self.assertFalse(record_list["show_item_actions"])
                self.assertIsNone(record_list["list_source"])
                expected_scope = "personal" if page == "my-work-center" else None
                self.assertEqual(grouped.call_args.kwargs["scope"], expected_scope)
                self.assertEqual(listing.call_args.kwargs["scope"], expected_scope)
                self.assertEqual(multi.call_args.kwargs["scope"], expected_scope)

    def test_registered_providers_preserve_routes_without_native_cards(self):
        self.settings.my_work_page_metrics = [Doc(name="WORK", idx=1, label="My tasks", enabled=1, registered_indicator="Assigned Tasks")]
        work=Mock(return_value={"provider_counts":{"todo":6},"settings":{},"total":6})
        with patch.dict(sys.modules,{"qorg.qorg.experience.my_work":mod("work",build_my_work=work)}):
            result=self.p.build_page_presentation("my-work-center")
        self.assertEqual(result["page_items"][0]["value"],6)
        self.assertEqual(result["page_items"][0]["work_filter"],"todo")
        self.assertEqual(result["page_items"][0]["click_action"],"Filter My Work")
        self.settings.executive_page_metrics = [
            Doc(name="KPI",idx=1,label="Projects",enabled=1,registered_indicator="Active Projects"),
            Doc(name="KPI2",idx=2,label="Other display",enabled=1,registered_indicator="Active Projects")]
        definition={"label":"Active Projects","definition":"Projects","doctype":"Project"}
        count=Mock(return_value={"value":4,"filters":{"status":"Open"}})
        with patch.dict(sys.modules,{"qorg.qorg.experience.executive_brief":mod("brief",KPI_DEFINITIONS=[definition],_count=count)}):
            result=self.p.build_page_presentation("executive-brief", company="Example")
        count.assert_called_once_with(definition,"Example",user="alice")
        self.assertEqual(result["page_items"][0]["value"],4)
        self.assertEqual(result["page_items"][0]["click_action"],"Open Filtered List")
        self.assertEqual([item["value"] for item in result["page_items"]], [4,4])

    def test_combined_page_reuses_work_snapshot_without_requery(self):
        self.settings.my_work_page_metrics = [Doc(name="WORK", idx=1, label="My tasks",
            enabled=1, registered_indicator="Assigned Tasks")]
        snapshot = {"company": None, "provider_counts": {"todo": 11}, "settings": {}, "total": 12}
        builder = Mock(side_effect=AssertionError("Work must not be read twice"))
        with patch.dict(sys.modules, {"qorg.qorg.experience.my_work": mod("work", build_my_work=builder)}):
            result = self.p.attach_page_presentation(snapshot, "my-work-center")
        builder.assert_not_called()
        self.assertIs(result, snapshot)
        self.assertEqual(result["presentation"]["page_items"][0]["value"], 11)

    def test_combined_page_failure_keeps_native_data_and_disabled_skips(self):
        snapshot = {"company": None, "total": 5}
        self.f.log_error = Mock()
        self.f.get_traceback = Mock(return_value="widget error")
        with patch.object(self.p, "build_page_presentation", side_effect=RuntimeError("widget")) as build:
            self.assertEqual(self.p.attach_page_presentation(snapshot, "my-work-center"), snapshot)
            self.assertNotIn("presentation", snapshot)
            self.p.attach_page_presentation({"disabled": True}, "my-work-center")
            build.assert_called_once()
        self.f.log_error.assert_called_once()

    def test_action_modes_remain_independent(self):
        action = Doc(enabled=1, label="New task", action_type="New Document", document_type="Task")
        for page,prefix in self.p.PAGES.items():
            self.settings[f"{prefix}_page_actions"]=[action]
            self.settings[f"{prefix}_page_metrics_mode"]="Hide"
            for mode, count in (("Extend Defaults",1),("Defaults Only",0),("Configured Only",1),("Hide",0)):
                self.settings[f"{prefix}_page_actions_mode"]=mode
                result=self.p.build_page_presentation(page)
                self.assertEqual(result["modes"],{"actions":mode,"metrics":"Configured Only"})
                self.assertEqual(len(result["actions"]),count)

    def test_only_legacy_metric_controls_hidden(self):
        fields={f["fieldname"]:f for f in json.loads((ROOT/"qorg/doctype/experience_settings/experience_settings.json").read_text())["fields"]}
        for prefix in self.p.PAGES.values():
            self.assertEqual(fields[f"{prefix}_page_metrics_mode"]["hidden"],1)
            self.assertEqual(fields[f"{prefix}_page_metrics_mode"]["default"],"Configured Only")
            self.assertFalse(fields[f"{prefix}_page_actions_mode"].get("hidden"))
            self.assertFalse(fields[f"{prefix}_page_metrics"].get("hidden"))
            self.assertFalse(fields[f"{prefix}_page_actions"].get("hidden"))


class RecordListConfigurationTests(Base):
    def setUp(self):
        super().setUp()
        self.module = load("qorg.qorg.experience.widget_record_list", "experience/widget_record_list.py")
        self.f.has_permission = Mock(return_value=True)
        fields = {"subject":Doc(fieldtype="Data",label="Subject"),
                  "grand_total":Doc(fieldtype="Currency",label="Grand Total"),
                  "status":Doc(fieldtype="Select",label="Status")}
        self.f.get_meta.return_value = Doc(istable=False,issingle=False,title_field="subject",
                                          get_field=lambda name:fields.get(name))
        self.f.get_list = Mock(side_effect=lambda *args, **kwargs:
            [{"value":9}] if kwargs["fields"] == [{"COUNT":"name","as":"value"}] else
            [{"name":"R1","subject":"Title","grand_total":0}])
        data = mod("data", validate_widget_filters=lambda widget:None,
                   resolve_widget_filters=lambda widget, filters:filters or {})
        patcher = patch.dict(sys.modules,{"qorg.qorg.experience.widget_data_sources":data})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_order_labels_limit_and_hidden_fields(self):
        widget = Doc(data_source_type="DocType",widget_type="List",metric_source_doctype="Task",
            item_limit=2,list_order_by="Created (Oldest First)",display_style="Compact List",
            show_empty_state=0,show_item_count=0,show_item_actions=0,
            list_column_rows=[Doc(fieldname="grand_total",label="Amount",enabled=1),
                Doc(fieldname="title",label="Chosen title",enabled=1),
                Doc(fieldname="status",enabled=0)])
        result = self.module.get_record_list(widget, {"name":"R1"})
        self.assertEqual(result["total"],9)
        self.assertEqual(result["item_limit"],2)
        self.assertEqual(result["display_style"],"Compact List")
        self.assertFalse(result["show_item_count"])
        self.assertFalse(result["show_empty_state"])
        self.assertFalse(result["show_item_actions"])
        row = result["rows"][0]
        self.assertEqual(row["column_order"],["grand_total","subject"])
        self.assertEqual(row["columns"],{"grand_total":0,"subject":"Title"})
        self.assertEqual(row["column_labels"]["subject"],"Chosen title")
        self.assertIsNone(row["route"])
        query = self.f.get_list.call_args.kwargs
        self.assertEqual(query["fields"],["name","subject","grand_total"])
        self.assertEqual(query["order_by"],"creation asc")
        self.assertEqual(query["limit_page_length"],2)
        self.assertEqual(query["filters"],{"name":"R1"})

    def test_all_columns_hidden_and_no_action(self):
        widget = Doc(data_source_type="DocType",widget_type="List",metric_source_doctype="Task",
            record_action_type="No Action",list_column_rows=[Doc(fieldname="status",enabled=0)])
        result = self.module.get_record_list(widget)
        self.assertEqual(result["item_limit"],5)
        self.assertEqual(result["rows"][0]["columns"],{})
        self.assertEqual(result["rows"][0]["column_order"],[])
        self.assertIsNone(result["rows"][0]["route"])
