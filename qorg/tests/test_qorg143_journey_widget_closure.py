"""Behavioral regressions for document-specific journeys and configured widgets."""
import ast
import json
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import fake_frappe, load, Record, EXPERIENCE


class JourneyWidgetTests(unittest.TestCase):
    def setUp(self):
        self.frappe, self.utils = fake_frappe()
        self.frappe.db.exists.return_value = True
        self.frappe.session = SimpleNamespace(user="employee@example.com")
        self.frappe.get_roles = Mock(return_value=["Employee"])
        self.frappe.whitelist = lambda *args, **kwargs: (lambda fn: fn)
        self.frappe.DoesNotExistError = type("DoesNotExistError", (Exception,), {})
        self.frappe.PermissionError = type("PermissionError", (Exception,), {})
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(get_field=lambda name: None))
        self.utils.now_datetime = lambda: None
        self.patches = patch.dict(sys.modules, {"frappe": self.frappe, "frappe.utils": self.utils})
        self.patches.start()
        self.addCleanup(self.patches.stop)

    def experience(self, name):
        return load(EXPERIENCE + "." + name, "experience/" + name + ".py")

    def test_grant_budget_stage_uses_approved_leaf_evidence_not_saved_groups(self):
        self.experience("domain_operational_metrics")
        self.experience("journey_metrics")
        evidence = self.experience("journey_evidence")
        self.frappe.get_meta.return_value = SimpleNamespace(is_submittable=False)
        with patch.object(evidence, "get_document_metrics", return_value={}):
            group = evidence.make_evidence("Budget Line", Record(name="ROOT", status="Approved", is_group=1))
            draft = evidence.make_evidence("Budget Line", Record(name="DRAFT", status="Draft", is_group=0))
            approved = evidence.make_evidence("Budget Line", Record(name="APPROVED", status="Approved", is_group=0))
        self.assertEqual(evidence.summarize_budget_line_evidence([group]), "active")
        self.assertEqual(evidence.summarize_budget_line_evidence([group, draft]), "active")
        self.assertEqual(evidence.summarize_budget_line_evidence([group, approved]), "completed")
        self.assertEqual(evidence.summarize_budget_line_evidence([group, approved, draft]), "partial")
        self.assertEqual(evidence.summarize_budget_line_evidence([approved] * 20), "partial")
        # A customer's explicitly selected Saved Document policy remains valid.
        self.assertEqual(evidence.summarize_evidence([draft], "Saved Document"), "completed")

    def test_builtin_grant_policy_migration_is_targeted_and_idempotent(self):
        provisioning = self.experience("journey_provisioning")
        row = SimpleNamespace(stage_key="budget", document_type="Budget Line", completion_policy="Saved Document")
        unrelated = SimpleNamespace(stage_key="implementation", document_type="Project", completion_policy="Saved Document")
        doc = Record(stages=[row, unrelated], flags=SimpleNamespace(), save=Mock())
        provisioning._reconcile_builtin_completion_policies(doc, "grant_lifecycle")
        self.assertEqual(row.completion_policy, "Workflow or Status")
        self.assertEqual(unrelated.completion_policy, "Saved Document")
        self.assertTrue(doc.flags.qorg_allow_builtin_update)
        provisioning._reconcile_builtin_completion_policies(doc, "grant_lifecycle")
        doc.save.assert_called_once_with(ignore_permissions=True)

    def test_supplier_review_lock_matches_native_workflow_state(self):
        self.frappe._ = lambda value: value
        self.utils.add_days = lambda *_: "2027-01-01"
        self.frappe.get_single = Mock(return_value=Record(qorg_lock_profile_during_review=1,
                qorg_lock_profile_after_approval=0,qorg_lock_bank_information=0,qorg_profile_validity_days=365))
        settings = ModuleType("qorg.qorg.procurement_contracting.settings")
        settings.get_setting = lambda *_: None
        sys.modules[settings.__name__] = settings
        module = load("qorg.qorg.procurement_contracting.supplier_profile", "procurement_contracting/supplier_profile.py")
        class SupplierDoc(Record):
            def __setattr__(self, name, value):
                self[name] = value
        fields = SimpleNamespace(fields=[SimpleNamespace(fieldname=field) for field in
                                         ("registration_status","profile_locked","legal_name")])
        previous = SupplierDoc(registration_status="Submitted", profile_locked=1, legal_name="Supplier")
        self.frappe.get_doc = Mock(return_value=previous)
        self.frappe.throw = Mock(side_effect=ValueError("Locked"))
        doc = SupplierDoc(doctype="Supplier Registration", name="CI", is_new=lambda:False,
                          meta=fields, registration_status="Under Due Diligence",
                          profile_locked=1, legal_name="Supplier")
        module.validate_supplier_registration(doc)
        self.assertEqual(doc.profile_locked, 1)
        doc.legal_name = "Changed without approval"
        with self.assertRaises(ValueError):
            module.validate_supplier_registration(doc)
        doc.legal_name = "Supplier"
        doc.registration_status = "Approved"
        module.validate_supplier_registration(doc)
        self.assertEqual(doc.profile_locked, 0)

    def test_native_metrics_do_not_raise_for_standard_invoice_or_order(self):
        metrics = self.experience("domain_operational_metrics")
        self.assertIsNone(metrics.operational_state("Purchase Invoice", {"outstanding_amount": 100}))
        self.assertIsNone(metrics.operational_state("Purchase Order", {"per_received": 50}))
        self.assertEqual(metrics.operational_state("Vehicle Trip", {"trip_status": "Returned"}), "completed")
        self.assertIsNone(metrics.operational_state("Vehicle Request", {"conflict_status": "Available"}))
        self.assertEqual(metrics.operational_state("Vehicle Request", {"conflict_status": "Conflict"}), "blocked")

    def test_same_request_chain_from_root_and_downstream_and_no_sibling_leak(self):
        module = self.experience("journey_verified_links")
        edges = {(("Material Request", "MR-A"), ("Purchase Order", "PO-A")),
                 (("Material Request", "MR-B"), ("Purchase Order", "PO-B")),
                 (("Purchase Order", "PO-A"), ("Purchase Invoice", "PI-A")),
                 (("Purchase Order", "PO-B"), ("Purchase Invoice", "PI-B")),
                 (("Purchase Invoice", "PI-A"), ("Payment Entry", "PAY-AB")),
                 (("Purchase Invoice", "PI-B"), ("Payment Entry", "PAY-AB")),
                 (("Purchase Order", "PO-B"), ("Purchase Invoice", "PI-B-OTHER"))}
        def neighbors(dt, name, target):
            link = (dt, name)
            return sorted({b[1] for a, b in edges | {(b, a) for a, b in edges} if a == link and b[0] == target})
        module._neighbors = neighbors
        stages = [{"key": str(i), "doctype": dt} for i, dt in enumerate(
            ["Material Request", "Purchase Order", "Purchase Invoice", "Payment Entry"])]
        root = module.resolve_builtin_chain(SimpleNamespace(doctype="Material Request", name="MR-A"), stages, "procure_to_pay")
        downstream = module.resolve_builtin_chain(SimpleNamespace(doctype="Purchase Invoice", name="PI-A"), stages, "procure_to_pay")
        self.assertEqual(root, downstream)
        self.assertEqual(root["Purchase Order"], ["PO-A"])
        self.assertEqual(root["Purchase Invoice"], ["PI-A"])
        merged = module.resolve_builtin_chain(SimpleNamespace(doctype="Payment Entry", name="PAY-AB"), stages, "procure_to_pay")
        self.assertEqual(merged["Purchase Order"], ["PO-A", "PO-B"])
        self.assertEqual(merged["Purchase Invoice"], ["PI-A", "PI-B"])

    def test_direct_and_rfq_and_managed_route_are_not_interchangeable(self):
        graph = self.experience("journey_graph")
        route = self.experience("journey_route_resolver")
        definition = {"label": "Procure to Pay", "stages": [
            {"key": key, "doctype": dt} for key, dt in (("request","Material Request"),
            ("process","Procurement Process"), ("solicitation","Request for Quotation"),
            ("submission","Supplier Quotation"), ("award","Award Decision"),
            ("order","Purchase Order"), ("receipt","Purchase Receipt"), ("payment","Payment Entry"))]}
        root = Record(doctype="Material Request", material_request_type="Purchase",
                      custom_procurement_method="Configured Method", items=[])
        self.frappe.get_doc = Mock(return_value=root)
        for action, expected, missing in (("Create Purchase Order","direct_purchase",{"process","solicitation","award"}),
                                          ("Create RFQ","rfq_purchase",{"process","award"}),
                                          ("Create Procurement Process","extended_procurement",{"solicitation","submission"})):
            root["custom_procurement_next_action"] = action
            current = route.resolve_route(root, "procure_to_pay", definition)
            downstream = route.resolve_route(Record(doctype="Purchase Order"), "procure_to_pay", definition,
                                              connected={"Material Request":["MR-A"]})
            self.assertEqual(current["route_key"], expected)
            self.assertEqual(current["included_stage_keys"], downstream["included_stage_keys"])
            self.assertFalse(missing.intersection(current["included_stage_keys"]))
            projection = route.apply_route_projection(definition, current)
            downstream_projection = route.apply_route_projection(definition, downstream)
            self.assertEqual(projection["stages"], downstream_projection["stages"])
            self.assertEqual(projection["transitions"], downstream_projection["transitions"])
            self.assertEqual({row["key"] for row in projection["stages"]},
                             current["included_stage_keys"].intersection({row["key"] for row in definition["stages"]}))

    def test_generic_fleet_projection_preserves_stages_without_purchase_context(self):
        self.experience("journey_graph")
        route = self.experience("journey_route_resolver")
        definition = {"label":"Fleet", "stages":[{"key":"trip","doctype":"Vehicle Trip"},
                      {"key":"feedback","doctype":"Trip Feedback"}]}
        resolution = route.resolve_route(Record(doctype="Vehicle Trip"), "fleet_lifecycle", definition)
        projected = route.apply_route_projection(definition, resolution)
        self.assertEqual(list(projected["stages"]), definition["stages"])
        self.assertEqual([(edge["from_stage"], edge["to_stage"]) for edge in projected["transitions"]],
                         [("trip","feedback")])
        self.assertNotIn("transitions", definition)

    def test_outside_route_evidence_remains_visible(self):
        self.experience("journey_graph")
        route = self.experience("journey_route_resolver")
        definition = {"label":"Purchase", "stages":[{"key":"request","doctype":"Material Request"},
                      {"key":"solicitation","doctype":"Request for Quotation"},{"key":"order","doctype":"Purchase Order"}]}
        self.frappe.get_doc = Mock(return_value=Record(doctype="Material Request",material_request_type="Purchase",
                     custom_procurement_next_action="Create Purchase Order",items=[]))
        resolution = route.resolve_route(Record(doctype="Request for Quotation"), "procure_to_pay", definition,
                                         connected={"Material Request":["MR-1"]})
        self.assertTrue(resolution["route_discrepancy"])
        self.assertEqual([row["key"] for row in route.apply_route_projection(definition, resolution)["stages"]],
                         ["request","solicitation","order"])


    def test_no_cost_travel_route_is_shared_and_preserves_actual_financial_evidence(self):
        self.experience("journey_graph")
        route = self.experience("journey_route_resolver")
        definition = {"label":"Travel", "stages":[{"key":key,"doctype":dt} for key,dt in
            (("request","Travel Request"),("fund","Travel Fund"),("advance","Employee Advance"),
             ("vehicle_request","Vehicle Request"),("trip","Vehicle Trip"),("report","Travel Report"),
             ("expense","Expense Claim"),("payment","Payment Entry"))]}
        root = Record(doctype="Travel Request", qorg_vehicle_required=0,
                      costings=[Record(qorg_method="No Cost")], qorg_funding=[])
        self.frappe.get_doc = Mock(return_value=root)
        connected = {"Travel Request":["TR"], "Travel Report":["REPORT"]}
        for viewed in (root, Record(doctype="Travel Report")):
            resolved = route.resolve_route(viewed,"travel_and_settlement",definition,connected)
            projected = route.apply_route_projection(definition,resolved)
            self.assertEqual(resolved["route_key"],"no_cost_travel")
            self.assertEqual([s["key"] for s in projected["stages"]],["request","report"])
            self.assertEqual([(e["from_stage"],e["to_stage"]) for e in projected["transitions"]],
                             [("request","report")])
        connected["Expense Claim"] = ["HISTORICAL"]
        self.assertIn("expense", route.resolve_route(root,"travel_and_settlement",definition,connected)["included_stage_keys"])
        root.update(qorg_vehicle_required=1, costings=[Record(qorg_method="Manual Amount")],
                    qorg_funding=[Record(settlement_method="Employee Advance",payment_responsibility="Employee")])
        self.assertEqual(route.resolve_route(root,"travel_and_settlement",definition,connected)["included_stage_keys"],
                         {s["key"] for s in definition["stages"]})
        custom = {**definition,"source":"managed","definition_source":"Customer"}
        root.update(qorg_vehicle_required=0,costings=[Record(qorg_method="No Cost")],qorg_funding=[])
        self.assertEqual(len(route.resolve_route(root,"travel_and_settlement",custom,connected)["included_stage_keys"]),8)

    def test_fleet_optional_events_and_policy_preserve_historical_records(self):
        route = self.experience("journey_route_resolver")
        definition = {"label":"Fleet","stages":[{"key":key,"doctype":dt} for key,dt in
           (("request","Vehicle Request"),("trip","Vehicle Trip"),("inspection","Vehicle Inspection"),
            ("fuel","Trip Fuel"),("incident","Trip Incident"),("feedback","Trip Feedback"),("log","Vehicle Log"))]}
        trip = Record(doctype="Vehicle Trip", fuel_entries=[], incidents=[])
        self.frappe.get_doc = Mock(return_value=trip)
        self.frappe.db.get_single_value.return_value = 0
        connected = {"Vehicle Trip":["TRIP"],"Vehicle Request":["VR"],"Trip Feedback":["HISTORICAL"]}
        keys = {"request","trip","feedback","log"}
        for doc in (trip,Record(doctype="Vehicle Request")):
            self.assertEqual(route.resolve_route(doc,"fleet_lifecycle",definition,connected)["included_stage_keys"],keys)
        trip["incidents"] = [Record(name="INC")]
        self.frappe.db.get_single_value.return_value = 1
        self.assertEqual(route.resolve_route(trip,"fleet_lifecycle",definition,connected)["included_stage_keys"],
                         keys | {"inspection","incident"})

    def test_procurement_historical_evidence_identical_from_root_and_child(self):
        route = self.experience("journey_route_resolver")
        definition = {"label":"Buy","stages":[{"key":"request","doctype":"Material Request"},
            {"key":"solicitation","doctype":"Request for Quotation"},{"key":"order","doctype":"Purchase Order"}]}
        root = Record(doctype="Material Request",material_request_type="Purchase",
                      custom_procurement_next_action="Create Purchase Order",items=[])
        self.frappe.get_doc = Mock(return_value=root)
        connected={"Material Request":["MR"],"Request for Quotation":["RFQ"],"Purchase Order":["PO"]}
        for doc in (root,Record(doctype="Purchase Order")):
            result=route.resolve_route(doc,"procure_to_pay",definition,connected)
            self.assertIn("solicitation",result["included_stage_keys"])
            self.assertTrue(result["route_discrepancy"])

    def test_configured_conditions_use_verified_root_and_never_execute_python(self):
        self.frappe._ = lambda text: text
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(get_field=lambda name: SimpleNamespace(fieldname=name,fieldtype="Check",permlevel=0) if name=="qorg_vehicle_required" else None))
        self.experience("journey_applicability")
        self.experience("journey_graph")
        config = self.experience("journey_configuration")
        root = Record(doctype="Travel Request",qorg_vehicle_required=0,costings=[Record(qorg_method="No Cost")],qorg_funding=[])
        self.frappe.get_doc = Mock(return_value=root)
        child = Record(doctype="Travel Report")
        self.assertIs(config.resolve_root(child,{"root_doctype":"Travel Request"},{"Travel Request":["TR"]}),root)
        self.assertIsNone(config.resolve_root(child,{"root_doctype":"Travel Request"},{"Travel Request":["TR","TR2"]}))
        self.assertTrue(config.evaluate_condition("doc.journey_no_cost and not doc.qorg_vehicle_required",root))
        for expression in ("__import__('os')","doc.__class__","doc.get('bad_field')","doc.qorg_vehicle_required + 1"):
            with self.assertRaises(ValueError):
                config.validate_condition(expression,"Travel Request")
            self.assertIsNone(config.evaluate_condition(expression,root))
        definition={"root_doctype":"Travel Request","stages":[
           {"key":"request","doctype":"Travel Request"},{"key":"vehicle","doctype":"Vehicle Request","condition":"doc.qorg_vehicle_required == 1"},
           {"key":"report","doctype":"Travel Report"}],"transitions":[
           {"from_stage":"request","to_stage":"vehicle","transition_type":"Next"},
           {"from_stage":"vehicle","to_stage":"report","transition_type":"Next"}]}
        projected = config.apply_conditions(definition,root,{"Travel Request":["TR"],"Travel Report":["REPORT"]},"Travel Report")
        self.assertEqual([row["key"] for row in projected["stages"]],["request","report"])
        self.assertEqual([(row["from_stage"],row["to_stage"]) for row in projected["transitions"]],[("request","report")])
        historical = config.apply_conditions(definition,root,{"Vehicle Request":["VR"]},"Travel Request")
        self.assertEqual(historical["stages"][1]["condition_status"],"not_matched")
        strict = config.apply_conditions({**definition,"reconnect_policy":"Strict"},root,{},"Travel Report")
        self.assertFalse(strict["transitions"])
        self.assertEqual(strict["reconnect_policy"],"Strict")

    def test_explicit_condition_and_optional_stage_control_readiness(self):
        self.frappe._ = lambda text: text
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(get_field=lambda name: SimpleNamespace(fieldtype="Check",permlevel=0)))
        self.experience("journey_applicability")
        graph = self.experience("journey_graph")
        progress = self.experience("journey_progress")
        config = self.experience("journey_configuration")
        root = Record(doctype="Travel Request",qorg_vehicle_required=0)
        stages=[{"key":"request","label":"Request","state":"completed"},
                {"key":"optional","label":"Optional","optional":True},
                {"key":"report","label":"Report","state":"completed"}]
        result=progress.evaluate_progress(stages,transitions=[
            {"from_stage":"request","to_stage":"optional","transition_type":"Next"},
            {"from_stage":"optional","to_stage":"report","transition_type":"Next"}])
        self.assertEqual(result["progress_percent"],100)
        self.assertEqual(result["total_stages"],2)
        self.assertEqual(result["stages"][1]["state"],"skipped")
        projected=config.apply_conditions({"stages":[{"key":"request","doctype":"Travel Request"},{"key":"report","doctype":"Travel Report"}],
                "transitions":[{"from_stage":"request","to_stage":"report","transition_type":"Next","condition":"doc.qorg_vehicle_required == 1"}]},
                root,{},"Travel Request")
        self.assertFalse(projected["transitions"])
        self.assertFalse(graph.build_graph(projected["stages"],projected["transitions"],strict=True)["edges"])
        unknown=config.apply_conditions({"stages":projected["stages"],"transitions":[{"from_stage":"request","to_stage":"report","transition_type":"Next","condition":"doc.qorg_vehicle_required == 1"}]},None,{},"Travel Report")
        self.assertFalse(graph.prerequisites_satisfied("report",{"request":"completed"},graph.build_graph(unknown["stages"],unknown["transitions"])))

    def test_grant_closeout_waits_for_existing_unfinished_agreement(self):
        self.experience("journey_graph")
        progress = self.experience("journey_progress")
        stages = [
            {"key":"agreement","optional":True,"state":"active","evidence":[{"name":"FA-DRAFT"}]},
            {"key":"installment","optional":True},
            {"key":"implementation","state":"completed","evidence":[{"name":"PROJ"}]},
            {"key":"budget","optional":True,"state":"completed","evidence":[{"name":"BL"}]},
            {"key":"reporting","optional":True},
            {"key":"closure","doctype":"Project Closure"},
        ]
        result = progress.evaluate_progress(stages, require_prior_evidence_for=("closure",))
        self.assertEqual(result["stages"][-1]["state"], "planned")
        self.assertEqual(result["current_stage"], "agreement")
        # Customer routes preserve their configured predecessor semantics.
        self.assertEqual(progress.evaluate_progress(stages)["stages"][-1]["state"], "ready")
        stages[0]["state"] = "completed"
        self.assertEqual(progress.evaluate_progress(stages, require_prior_evidence_for=("closure",))["stages"][-1]["state"], "ready")
        stages[0]["state"] = "active"
        stages[-1].update(state="active", evidence=[{"name":"CLOSURE-DRAFT"}])
        self.assertEqual(progress.evaluate_progress(stages, require_prior_evidence_for=("closure",))["stages"][-1]["state"], "active")

    def test_optional_stage_does_not_unlock_invoice_before_receipt(self):
        self.experience("journey_graph")
        progress = self.experience("journey_progress")
        stages = [{"key": "receipt", "state": "active"},
                  {"key": "acceptance", "optional": True}, {"key": "invoice"}]
        result = progress.evaluate_progress(stages)
        self.assertEqual([row["state"] for row in result["stages"]], ["active", "planned", "planned"])
        stages[0]["state"] = "completed"
        result = progress.evaluate_progress(stages)
        self.assertEqual([row["state"] for row in result["stages"]], ["completed", "skipped", "ready"])

    def test_selected_procurement_policy_requires_setup_and_required_evaluations(self):
        self.experience("journey_graph")
        route = self.experience("journey_route_resolver")
        definition = {"label": "Purchase", "stages": [
            {"key": key, "doctype": dt, "optional": True}
            for key, dt in (("process", "Procurement Process"), ("notice", "Procurement Notice"),
                            ("technical", "Technical Evaluation"), ("financial", "Financial Evaluation"),
                            ("acceptance", "Procure Acceptance"), ("award", "Award Decision"))]}
        self.frappe.get_doc = Mock(return_value=Record(requires_technical_evaluation=1,
            requires_financial_evaluation=0, requires_public_notice=0, procurement_mode="Open"))
        doc = Record(doctype="Procurement Process", procurement_method="Method", procurement_type="Services")
        result = route.resolve_route(doc, "procure_to_pay", definition)
        projected = route.apply_route_projection(definition, result)
        optional = {row["key"]: row["optional"] for row in projected["stages"]}
        self.assertFalse(optional["process"])
        self.assertFalse(optional["technical"])
        self.assertFalse(optional["acceptance"])
        self.assertFalse(optional["award"])
        self.assertTrue(optional["notice"])
        self.assertNotIn("financial", optional)

    def test_customer_journey_key_is_generated_before_frappe_field_naming(self):
        self.frappe._ = lambda value: value
        model = ModuleType("frappe.model")
        model_document = ModuleType("frappe.model.document")
        model_document.Document = object
        with patch.dict(sys.modules, {"frappe.model": model, "frappe.model.document": model_document}):
            module = load("qorg.qorg.doctype.document_journey.document_journey",
                          "doctype/document_journey/document_journey.py")
        self.frappe.db.exists.side_effect = lambda dt, name: name == "new_travel_route"
        doc = module.DocumentJourney()
        doc.journey_key, doc.label, doc.definition_source, doc.name = None, "New Travel Route", "Customer", None
        doc.before_naming()
        self.assertEqual(doc.journey_key, "new_travel_route_2")

    def test_attention_ignores_inactive_workflows_and_other_users_without_messages(self):
        self.experience("work_scope")
        path = Path(__file__).resolve().parents[1] / "qorg" / "experience" / "attention_providers.py"
        tree = ast.parse(path.read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
                 ("workflow_provider", "_personal", "_query")]
        for node in nodes:
            node.decorator_list = []
        fields = [SimpleNamespace(fieldname=x) for x in ("reference_doctype", "reference_name", "status", "workflow_state")]
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(fields=fields, has_field=lambda field: True))
        self.frappe.get_list = Mock(return_value=[Record(name="stale-action", reference_doctype="Old",
            reference_name="stale", workflow_state="Pending"), Record(name="valid-action",
            reference_doctype="Active", reference_name="valid", workflow_state="Pending"),
            Record(name="other-action", reference_doctype="Active", reference_name="other", workflow_state="Pending"),
            Record(name="submitted-action", reference_doctype="Active", reference_name="submitted", workflow_state="Pending")])
        self.frappe.db.get_value.side_effect = lambda dt, filters, field: (
            "Active Workflow" if filters["document_type"] == "Active" else None)
        workflow = Record(workflow_state_field="workflow_state", states=[
            Record(state="Pending", doc_status=0), Record(state="Approved", doc_status=1)],
            transitions=[Record(state="Pending", next_state="Approved")])
        self.frappe.get_cached_doc = Mock(return_value=workflow)
        self.frappe.get_doc = Mock(side_effect=lambda dt, name: Record(workflow_state="Pending",
            docstatus=1 if name == "submitted" else 0,
            custom_current_responsible_user="other@example.com" if name == "other" else self.frappe.session.user))
        self.frappe._ = lambda value: value
        workflow_module = ModuleType("frappe.model.workflow")
        workflow_module.get_transitions = Mock(return_value=[{"action": "Approve"}])
        workflow_module.has_approval_access = Mock(return_value=True)
        namespace = {"frappe": self.frappe, "document_company_keys": lambda *a, **kw: set(),
                     "candidate_limit": lambda n: n}
        with patch.dict(sys.modules, {"frappe.model.workflow": workflow_module}):
            exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
            rows = namespace["workflow_provider"]({"user": self.frappe.session.user, "limit": 10, "scope":"personal"})
        self.assertEqual([row["key"] for row in rows], ["valid-action"])
        self.frappe.get_cached_doc.assert_called_once_with("Workflow", "Active Workflow")
        self.assertEqual(self.frappe.get_doc.call_count, 3)

    def test_restricted_workflow_field_does_not_hide_other_doctypes(self):
        self.experience("work_scope")
        path = Path(__file__).resolve().parents[1] / "qorg" / "experience" / "attention_providers.py"
        tree = ast.parse(path.read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
                 ("_responsibility_records", "_personal", "_limit")]
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(istable=False, issingle=False,
            is_submittable=True, has_field=lambda f: f == "custom_current_responsible_user"))
        workflow = Record(workflow_state_field="workflow_state", states=[
            Record(state="Pending", doc_status=0), Record(state="Approved", doc_status=1)],
            transitions=[Record(state="Pending", next_state="Approved")])
        self.frappe.db.get_value.return_value = "Active Workflow"
        self.frappe.get_cached_doc = Mock(return_value=workflow)
        self.frappe._ = lambda value: value
        query = Mock(return_value=[Record(name="valid", docstatus=0, workflow_state="Pending",
                        custom_current_responsible_user=self.frappe.session.user)])
        base = {"name", "docstatus", "custom_current_responsible_user"}
        namespace = {"frappe": self.frappe, "_query": query, "candidate_limit": lambda n: n,
                     "readable_fields": lambda dt: base if dt == "Restricted" else base | {"workflow_state"}}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
        rows = namespace["_responsibility_records"]({"user": self.frappe.session.user,
                     "scope": "management", "limit": 10}, ["Restricted", "Visible"])
        self.assertEqual([row["key"] for row in rows], ["Visible:valid"])
        self.assertEqual(query.call_args.args[1], "Visible")

    def test_personal_widget_scope_uses_assignee_and_draft_not_owner(self):
        scope = self.experience("work_scope")
        self.frappe.db.get_value.return_value = None
        def meta(dt):
            fields = {"custom_current_responsible_user"} if dt == "Purchase Invoice" else {"custom_user_id", "status"} if dt == "Task" else set()
            return SimpleNamespace(istable=False, issingle=False, is_submittable=dt == "Purchase Invoice",
                has_field=lambda field: field in fields, get_field=lambda field: (
                    SimpleNamespace(fieldtype="Select", options="Open\nWorking\nCompleted\nCancelled\nOverdue") if field == "status" and field in fields else None))
        self.frappe.get_meta = Mock(side_effect=meta)
        self.assertEqual(scope.personal_filters("Purchase Invoice", {"owner":"creator@example.com"}),
            {"owner":"creator@example.com", "custom_current_responsible_user": self.frappe.session.user, "docstatus":0})
        self.assertIn("name", scope.personal_filters("Purchase Invoice", {"docstatus":1}))
        self.assertIsNone(scope.personal_filters("Account"))
        task = scope.personal_filters("Task", {"status":"Overdue"})
        self.assertEqual(task["custom_user_id"], self.frappe.session.user)
        self.assertEqual(task["status"], "Overdue")
        self.assertIn("name", scope.personal_filters("Task", {"status":"Completed"}))

    def test_complete_work_queue_deduplicates_documents_but_preview_is_bounded(self):
        attention = self.experience("attention")
        @attention.register_provider(key="workflow", label="Approval")
        def approvals(context):
            return [{"key":str(i), "route":["Form","Task",str(i)], "severity":"pending"} for i in range(75)]
        @attention.register_provider(key="responsibility", label="Responsibility")
        def responsibility(context):
            return [{"key":"shared", "route":["Form","Task","0"], "severity":"overdue"}]
        result = attention.collect_attention({"user":self.frappe.session.user,"complete":True},
            [{"key":"workflow","limit":8},{"key":"responsibility","limit":1}], limit=5)
        self.assertEqual(result["total"],75)
        self.assertEqual(len(result["items"]),5)
        self.assertEqual(result["provider_counts"]["workflow"],75)
        self.assertEqual(result["provider_counts"]["responsibility"],1)
        self.assertEqual(result["items"][0]["severity"],"overdue")
        self.assertEqual(set(result["items"][0]["available_action_kinds"]),{"review","open"})

    def test_open_workflow_only_contains_pending_forward_states(self):
        scope = self.experience("work_scope")
        workflow = Record(workflow_state_field="workflow_state", states=[
            Record(state="Draft",doc_status=0), Record(state="Review",doc_status=0),
            Record(state="Approved",doc_status=1), Record(state="Cancelled",doc_status=2)],
            transitions=[Record(state="Draft",next_state="Review"),Record(state="Review",next_state="Approved"),
                         Record(state="Approved",next_state="Cancelled")])
        self.assertEqual(scope.open_workflow_states(workflow), ["Draft","Review"])
        self.assertFalse(scope.is_open_document(Record(docstatus=1,workflow_state="Approved"),workflow))
        self.assertTrue(scope.is_open_document(Record(docstatus=0,workflow_state="Review"),workflow))

    def test_project_workload_assignees_respect_workflow_and_employee_permissions(self):
        path = Path(__file__).resolve().parents[1] / "qorg" / "experience" / "attention_providers.py"
        names = {"_project_assignment_fields", "_project_employee_users", "_project_assignment"}
        nodes = [node for node in ast.parse(path.read_text()).body if isinstance(node, ast.FunctionDef) and node.name in names]
        employees = Mock(return_value=[{"name": "E1", "user_id": "alice"}])
        readable = Mock(return_value={"responsible_employee"})
        self.frappe.get_meta.return_value = SimpleNamespace(has_field=lambda field: True)
        ns = {"frappe": self.frappe, "permission_safe_list": employees, "readable_fields": readable}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), ns)
        fields = ns["_project_assignment_fields"]("Project Workplan Activity")
        self.assertEqual(fields, ["responsible_employee"])
        rows = [{"responsible_employee": "E1"}, {"responsible_employee": "E2"},
                {"responsible_employee": "E3", "custom_current_responsible_user": "bob"}]
        mapping = ns["_project_employee_users"](rows)
        employees.assert_called_once_with("Employee", filters={"name": ["in", ["E1", "E2"]]},
                                          fields=["name", "user_id"], limit_page_length=2)
        resolve = ns["_project_assignment"]
        self.assertEqual(resolve(rows[0], mapping)["assignee"], "alice")
        self.assertFalse(resolve(rows[1], mapping)["assignment_known"])
        self.assertEqual(resolve(rows[2], mapping)["assignee"], "bob")
        self.assertTrue(resolve({"responsible_employee": None}, mapping)["assignment_known"])
        self.assertFalse(resolve({}, mapping)["assignment_known"])

    def test_management_workload_counts_real_assignees_not_operational_alerts(self):
        path = Path(__file__).resolve().parents[1] / "qorg" / "experience" / "executive_brief.py"
        node = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "workload_by_assignee")
        ns = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        result = ns["workload_by_assignee"]([
            {"assignee":"alice", "assignment_known":True, "severity":"overdue"},
            {"assignee":"alice", "assignment_known":True, "severity":"pending"},
            {"assignee":"bob", "assignment_known":True, "severity":"critical"},
            {"assignment_known":True, "severity":"pending"},
            {"assignment_known":False, "severity":"critical"}])
        self.assertEqual(result[0], {"assignee":"alice","open":2,"overdue":1,"critical":0})
        self.assertEqual(sum(row["open"] for row in result),4)
        self.assertTrue(any(row["assignee"] == "__unassigned__" for row in result))

    def test_notification_accepts_comma_string_and_committee_recipient_list(self):
        path = Path(__file__).resolve().parents[1] / "qorg" / "procurement_contracting" / "communications.py"
        node = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "normalize_recipients")
        ns = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        normalize = ns["normalize_recipients"]
        self.assertEqual(normalize(["a@example.invalid","b@example.invalid","a@example.invalid"]),
                         ["a@example.invalid","b@example.invalid"])
        self.assertEqual(normalize(" a@example.invalid; b@example.invalid "),["a@example.invalid","b@example.invalid"])

    def test_procurement_notification_templates_match_event_and_scheduler_reference_types(self):
        source = Path(__file__).resolve().parents[1] / "qorg" / "procurement_contracting"
        tree = ast.parse((source / "communications.py").read_text())
        templates = ast.literal_eval(next(node.value for node in tree.body if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "TEMPLATES" for t in node.targets)))
        events = ast.parse((source / "event_handlers.py").read_text())
        status_map = ast.literal_eval(next(node.value for node in events.body if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "STATUS_MAP" for t in node.targets)))
        for _, template in status_map.values():
            self.assertEqual(templates[template][0], "Procurement Process")
        for template in ("Contract Expiry Reminder", "Guarantee Expiry Reminder", "Contract Milestone Reminder"):
            self.assertEqual(templates[template][0], "Contract")

    def test_custom_graph_discovers_direct_root_links_without_sequential_siblings(self):
        module=self.experience("journey_verified_links")
        pairs={(("Travel Request","A"),("Travel Report","RA")),(("Travel Request","B"),("Travel Report","RB")),
               (("Travel Request","A"),("Vehicle Request","VA"))}
        def neighbors(dt,name,target):
            return [b[1] for a,b in pairs | {(b,a) for a,b in pairs} if a==(dt,name) and b[0]==target]
        module._neighbors=neighbors
        stages=[{"key":"request","doctype":"Travel Request"},{"key":"vehicle","doctype":"Vehicle Request"},{"key":"report","doctype":"Travel Report"}]
        definition={"root_doctype":"Travel Request","stages":stages,"transitions":[
           {"from_stage":"request","to_stage":"vehicle","transition_type":"Branch"},
           {"from_stage":"request","to_stage":"report","transition_type":"Branch"}]}
        root=module.resolve_builtin_chain(Record(doctype="Travel Request",name="A"),stages,"custom",definition=definition)
        child=module.resolve_builtin_chain(Record(doctype="Travel Report",name="RA"),stages,"custom",definition=definition)
        self.assertEqual(root,child)
        self.assertEqual(root,{"Travel Request":["A"],"Travel Report":["RA"],"Vehicle Request":["VA"]})

    def test_hidden_stage_reconnect_and_cancelled_stage_never_unlocks(self):
        graph = self.experience("journey_graph")
        stages = [{"key": "request"}, {"key": "order"}]
        edges = graph.project_transitions(stages, [
            {"from_stage":"request","to_stage":"rfq","transition_type":"Next"},
            {"from_stage":"rfq","to_stage":"order","transition_type":"Next"}])
        self.assertEqual([(e["from_stage"],e["to_stage"]) for e in edges], [("request","order")])
        self.assertFalse(graph.prerequisites_satisfied("order", {"request":"cancelled"}, graph.build_graph(stages, edges)))

    def test_widget_scope_and_same_filter_are_respected(self):
        widget = self.experience("widget_data_sources")
        definition = Record(data_source_type="DocType", metric_source_doctype="ToDo",
                            source_filters=[Record(fieldname="owner", operator="=", value_source="Current User")])
        self.assertEqual(widget.resolve_widget_filters(definition, {"owner":["=",self.frappe.session.user]}),
                         {"owner": self.frappe.session.user})
        with self.assertRaises(ValueError):
            widget.resolve_widget_filters(definition, {"owner":"someone@example.com"})
        registry = self.experience("widget_registry")
        self.assertTrue(registry.definition_visible(Record(enabled=1,allowed_roles="Employee",surfaces="my-work-center"), surface="my-work-center"))
        self.assertFalse(registry.definition_visible(Record(enabled=1,allowed_roles="System Manager",surfaces="my-work-center"), surface="my-work-center"))
        self.assertFalse(registry.definition_visible(Record(enabled=1,surfaces="executive-brief"), surface="my-work-center"))

    def test_domain_exception_widget_definitions_match_source_metadata(self):
        self.experience("widget_source_contract")
        catalog = self.experience("widget_catalog")
        keys = {"catalog_"+key for key in (
            "training_followups_overdue","vehicle_request_conflicts","travel_reports_pending_settlement",
            "travel_reports_recoverable","asset_incidents_pending_decision","shared_cost_allocation_failures",
            "physical_verifications_pending_approval","stock_handovers_discrepancy_review")}
        records = [row for row in catalog.catalog_records() if row["widget_key"] in keys]
        self.assertEqual({row["widget_key"] for row in records},keys)
        base = Path(__file__).resolve().parents[1] / "qorg" / "doctype"
        for record in records:
            name = record["metric_source_doctype"].lower().replace(" ","_").replace("-","_")
            meta = json.loads((base/name/(name+".json")).read_text())
            filters = record["source_filters"]
            field = next(f for f in meta["fields"] if f["fieldname"] == filters[0]["fieldname"])
            self.assertIn(filters[0]["value"],field["options"].splitlines())
            self.assertEqual(filters[1],{"fieldname":"docstatus","operator":"!=",
                                         "value_source":"Fixed Value","value":"2"})
            self.assertEqual(record["surfaces"],"executive-brief")
            self.assertEqual(record["permission_mode"],"Current User")

    def test_attention_limit_applied_after_rank(self):
        attention = self.experience("attention")
        @attention.register_provider(key="fixture", label="Fixture")
        def provider(context):
            return [{"key":"pending","severity":"pending"},{"key":"overdue","severity":"overdue"},
                    {"key":"critical","severity":"critical"}]
        result = attention.collect_attention({"user":self.frappe.session.user}, [{"key":"fixture","limit":2}], limit=10)
        self.assertEqual([row["key"] for row in result["items"]], ["critical","overdue"])
        self.assertEqual(result["provider_counts"]["fixture"], 2)
        self.assertTrue(result["diagnostics"][0]["truncated"])

    def test_native_docstatus_group_has_correct_total(self):
        module = self.experience("widget_data_sources")
        self.frappe.get_list = Mock(return_value=[{"name":"a","docstatus":0},{"name":"b","docstatus":1},{"name":"c","docstatus":1}])
        result = module.get_grouped_data(Record(data_source_type="DocType",widget_type="Table",
                    metric_source_doctype="Stock Reconciliation",data_group_field="docstatus",item_limit=1))
        self.assertEqual(result["rows"], [{"label":"Submitted","value":2}])
        self.assertEqual(result["omitted_count"], 1)
        self.assertEqual(result["total"], 3)


class LayoutTests(unittest.TestCase):
    def test_all_app_doctype_layouts_have_no_more_than_three_columns(self):
        base = Path(__file__).resolve().parents[1] / "qorg" / "doctype"
        for path in base.glob("*/*.json"):
            data = json.loads(path.read_text())
            fields = {row["fieldname"]:row for row in data.get("fields",[]) if row.get("fieldname")}
            columns = 1
            for key in data.get("field_order") or fields:
                if key not in fields:
                    continue
                kind = fields[key]["fieldtype"]
                if kind in ("Section Break","Tab Break"):
                    columns = 1
                elif kind == "Column Break":
                    columns += 1
                with self.subTest(doctype=data.get("name"), field=key):
                    self.assertLessEqual(columns,3)

    def test_vehicle_identity_and_request_context_are_balanced(self):
        base = Path(__file__).resolve().parents[1] / "qorg" / "doctype"
        def fields(name):
            data = json.loads((base / name / (name + ".json")).read_text())
            return data["field_order"]
        trip, request, funding = map(fields, ("vehicle_trip", "vehicle_request", "funding_agreement"))
        self.assertEqual(trip[:trip.index("route_snapshot")],
                         ["naming_series", "vehicle_request", "travel_request", "trip_identity_column_break",
                          "vehicle", "driver", "company", "project"])
        self.assertEqual(request[request.index("context")+1:request.index("schedule")],
                         ["request_purpose", "travel_request", "request_context_column_break", "project", "task"])
        self.assertEqual(request[request.index("requirements")+1:request.index("allocation")],
                         ["driver_required", "cargo_details", "vehicle_requirements_column_break",
                          "security_requirements", "special_requirements"])
        self.assertNotIn("agreement_status_cb", funding)
        self.assertLess(funding.index("base_amount"), funding.index("exchange_details_column_break"))

    def test_rebalanced_forms_have_no_more_than_three_columns(self):
        base = Path(__file__).resolve().parents[1] / "qorg" / "doctype"
        for name in ("payroll_allocation_result", "employee_time_permission", "supplier_registration",
                     "travel_report", "funding_budget_rule", "budget_period", "workforce_funding_destination",
                     "vehicle_request", "trip_feedback", "payroll_reconciliation_detail", "monthly_effort_certification",
                     "managed_task_share", "budget_line", "vehicle_trip", "shared_cost_allocation_run", "stock_handover"):
            with self.subTest(doctype=name):
                data = json.loads((base / name / (name + ".json")).read_text())
                fields = {row["fieldname"]: row for row in data["fields"]}
                columns = 1
                for key in data["field_order"]:
                    kind = fields[key]["fieldtype"]
                    if kind in ("Section Break","Tab Break"):
                        columns = 1
                    elif kind == "Column Break":
                        columns += 1
                    self.assertLessEqual(columns, 3)

if __name__ == "__main__":
    unittest.main()
