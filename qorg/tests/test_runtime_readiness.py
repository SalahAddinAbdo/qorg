"""Real Frappe/MariaDB tests for the disposable CI site only."""
import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, now_datetime, today


class TestRuntimeReadiness(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        if frappe.local.site != "qorg-ci.localhost" or not frappe.conf.get("qorg_isolated_runtime_tests"):
            self.skipTest("Requires the explicitly designated disposable QOrg CI site.")
        frappe.set_user("Administrator")

    def _assert_linked_journey(self, journey_key, *documents):
        """Exercise the same public payload used by Desk from every real linked form."""
        from qorg.qorg.experience.generic_journeys import get_document_journey_payload
        expected = {(doc.doctype, doc.name) for doc in documents}
        for source in documents:
            with self.subTest(journey=journey_key, doctype=source.doctype, name=source.name):
                payload = get_document_journey_payload(source.doctype, source.name)
                matches = [journey for journey in payload["journeys"] if journey["key"] == journey_key]
                self.assertEqual(len(matches), 1, payload.get("doctype"))
                journey = matches[0]
                stages = {row["key"]: row for row in journey["stages"]}
                self.assertIn(journey["viewed_stage"], stages)
                self.assertEqual(stages[journey["viewed_stage"]]["doctype"], source.doctype)
                self.assertTrue(stages[journey["viewed_stage"]]["is_current_document"])
                found = {(item["doctype"], item["name"]) for row in stages.values()
                         for item in row.get("evidence", ())}
                self.assertTrue(expected <= found, f"Missing linked documents: {expected - found}")
                self.assertTrue(all(edge["from_stage"] in stages and edge["to_stage"] in stages
                                    for edge in journey["transitions"]))
                self.assertTrue(journey["guidance_only"])
                self.assertFalse(journey["blocking"])
                for row in stages.values():
                    for item in row.get("evidence", ()):
                        if (item["doctype"], item["name"]) in expected:
                            stored_status = frappe.db.get_value(item["doctype"], item["name"], "docstatus")
                            if stored_status == 2:
                                self.assertEqual(item["state"], "cancelled")

    def test_managed_web_form_request_is_bound_to_account(self):
        from frappe.utils import add_to_date
        from qorg.qorg.people_and_opportunities.web_form_request_security import MANAGED_FORMS
        token = frappe.generate_hash(length=8)
        users = []
        for suffix in ("owner", "other"):
            user = frappe.get_doc({"doctype": "User",
                "email": f"ci-web-{suffix}-{token}@example.com",
                "first_name": suffix, "user_type": "Website User",
                "send_welcome_email": 0}).insert()
            users.append(user.name)
        forms = {}
        for route, doctype in MANAGED_FORMS.items():
            name = frappe.db.get_value("Web Form", {"route": route}, "name")
            self.assertTrue(name, route)
            form = frappe.get_doc("Web Form", name)
            self.assertEqual(form.doc_type, doctype)
            self.assertTrue(form.published and form.login_required)
            forms[route] = form
        participation = forms["participation-application"]
        self.assertTrue(participation.key_required)
        self.assertTrue(any(row.fieldname == "profile_review_confirmed" and row.reqd
                            for row in participation.web_form_fields))
        self.assertTrue(forms["employment-application"].key_required)
        self.assertFalse(forms["tender-submission"].key_required)
        try:
            for route in ("participation-application", "employment-application", "tender-submission"):
                form = forms[route]
                frappe.set_user(users[0])
                request = frappe.get_doc({"doctype": "Web Form Request", "web_form": form.name,
                    "web_form_values": "{}", "doc_values": "{}",
                    "expires_on": add_to_date(now_datetime(), hours=2)}).insert(ignore_permissions=True)
                self.assertEqual(form.get_web_form_request(request.key).name, request.name)
                frappe.set_user(users[1])
                with self.assertRaises(frappe.PermissionError):
                    form.get_web_form_request(request.key)
                frappe.set_user("Guest")
                with self.assertRaises(frappe.PermissionError):
                    form.get_web_form_request(request.key)
        finally:
            frappe.set_user("Administrator")

    def test_native_external_profile_web_form_accept_and_lock(self):
        import json
        from frappe.website.doctype.web_form.web_form import accept
        token = frappe.generate_hash(length=8)
        users = []
        for suffix in ("owner", "other"):
            user = frappe.get_doc({"doctype": "User",
                "email": f"ci-profile-{suffix}-{token}@example.com",
                "first_name": suffix, "user_type": "Website User",
                "send_welcome_email": 0}).insert()
            users.append(user.name)
        form = frappe.db.get_value("Web Form", {"route": "external-profile-form"}, "name")
        self.assertTrue(form)
        payload = {"first_name": "CI", "last_name": "Profile",
                   "primary_email": users[0], "privacy_consent": 1,
                   "education": [], "experience": [], "skills": [], "languages": [],
                   "training": [], "volunteer_experience": [], "references": []}
        old_web_form_flag = frappe.flags.in_web_form
        old_web_form_doc = frappe.flags.web_form_doc
        try:
            frappe.set_user(users[0])
            with self.assertRaises(frappe.ValidationError):
                accept(form, json.dumps(dict(payload, privacy_consent=0)))
            self.assertFalse(frappe.db.exists("External Person", {"user": users[0]}))
            created = accept(form, json.dumps(dict(payload, full_name="Forged name", user=users[1])))
            stored = frappe.get_doc("External Person", created.name)
            self.assertEqual(stored.user, users[0])
            self.assertEqual(stored.primary_email, users[0])
            self.assertEqual(stored.full_name, "CI Profile")
            self.assertEqual(stored.source, "Portal Registration")
            self.assertTrue(stored.privacy_consent_on)
            self.assertEqual(stored.privacy_consent_source, "Portal")
            with self.assertRaises(frappe.ValidationError):
                accept(form, json.dumps(payload))
            updated = accept(form, json.dumps(dict(payload, name=created.name, last_name="Updated")))
            self.assertEqual(updated.full_name, "CI Updated")
            self.assertEqual(frappe.db.get_value("External Person", created.name, "full_name"), "CI Updated")
            frappe.set_user(users[1])
            with self.assertRaises(frappe.PermissionError):
                accept(form, json.dumps(dict(payload, name=created.name, last_name="Other")))
            frappe.set_user("Administrator")
            frappe.db.set_value("External Person", created.name, "allow_portal_editing", 0)
            frappe.set_user(users[0])
            with self.assertRaises(frappe.PermissionError):
                accept(form, json.dumps(dict(payload, name=created.name, last_name="Locked")))
            self.assertEqual(frappe.db.get_value("External Person", created.name, "full_name"), "CI Updated")
        finally:
            frappe.set_user("Administrator")
            frappe.flags.in_web_form = old_web_form_flag
            frappe.flags.web_form_doc = old_web_form_doc

    def _prepare_stock_company(self):
        # A bench install without the ERPNext setup wizard does not create
        # all stock/accounting masters. Seed only the disposable CI fixture.
        for party in ("Supplier", "Employee"):
            if not frappe.db.exists("Party Type", party):
                frappe.get_doc({"doctype": "Party Type", "party_type": party, "account_type": "Payable"}).insert()
        if not frappe.db.exists("Warehouse Type", "Transit"):
            frappe.get_doc({"doctype": "Warehouse Type"}).insert(set_name="Transit")
        if not frappe.db.exists("UOM", "Nos"):
            frappe.get_doc({"doctype": "UOM", "uom_name": "Nos", "must_be_whole_number": 1}).insert()
        if not frappe.db.exists("Stock Entry Type", "Material Receipt"):
            frappe.get_doc({"doctype": "Stock Entry Type", "name": "Material Receipt",
                            "purpose": "Material Receipt", "is_standard": 1}).insert()
        if not frappe.db.exists("Item Group", {"is_group": 0}):
            root = frappe.db.get_value("Item Group", {"is_group": 1, "parent_item_group": ["is", "not set"]}, "name")
            if not root:
                root = frappe.get_doc({"doctype": "Item Group", "item_group_name": "All Item Groups",
                                       "is_group": 1}).insert().name
            frappe.get_doc({"doctype": "Item Group", "item_group_name": "CI Stock Items",
                            "parent_item_group": root, "is_group": 0}).insert()
        if not frappe.db.exists("Fiscal Year", {"year_start_date": ["<=", today()], "year_end_date": [">=", today()]}):
            year = getdate(today()).year
            frappe.get_doc({"doctype": "Fiscal Year", "year": str(year),
                            "year_start_date": f"{year}-01-01", "year_end_date": f"{year}-12-31"}).insert()
        # Use a deterministic shared stock fixture. Never select a company
        # created by a separate budget-period or permissions scenario.
        company = frappe.db.exists("Company", "QOrg CI Company")
        if not company:
            company = frappe.get_doc({
                "doctype":"Company", "company_name":"QOrg CI Company", "abbr":"QCI",
                "default_currency":"USD", "country":"United States",
            }).insert().name
        for workflow in frappe.get_all("Workflow", filters={"document_type":"Physical Verification","is_active":1}, pluck="name"):
            frappe.db.set_value("Workflow", workflow, "is_active", 0)
        frappe.clear_cache(doctype="Physical Verification")
        return company

    def test_acceptance_budget_scope_two_companies_three_projects(self):
        """Native list and document/RPC permissions with a restricted finance role."""
        from qorg.qorg.finance_period_control.budget_position import get_budget_position

        first = self._prepare_stock_company()
        second = frappe.get_doc({
            "doctype": "Company", "company_name": "CI Acceptance Second Company",
            "abbr": "CASC", "default_currency": "USD", "country": "United States",
        }).insert().name
        lines = []
        projects = []
        for label, company in (("Allowed", first), ("Other Project", first), ("Other Company", second)):
            currency = frappe.db.get_value("Company", company, "default_currency")
            project = frappe.get_doc({
                "doctype": "Project", "project_name": "CI Acceptance " + label, "company": company,
                "custom_project_manager": self._active_employee(company),
                "custom_project_currency": currency, "qorg_budget_control_policy": "Disabled",
            }).insert()
            projects.append(project.name)
            root = frappe.db.get_value("Budget Line", {
                "project": project.name, "is_group": 1, "parent_budget_line": ["is", "not set"],
            }, "name")
            if not root:
                root = frappe.get_doc({
                    "doctype": "Budget Line", "project": project.name, "name1": "CI Scope Root",
                    "currency": currency, "is_group": 1, "status": "Draft",
                }).insert().name
            lines.append(root)
        user = frappe.get_doc({
            "doctype": "User", "email": "ci-acceptance-budget-" + frappe.generate_hash(length=8) + "@example.com",
            "first_name": "CI Scoped Accounts Manager", "send_welcome_email": 0,
            "user_type": "System User", "roles": [{"role": "Accounts Manager"}],
        }).insert().name
        for link, value in (("Company", first), ("Project", projects[0])):
            frappe.get_doc({
                "doctype": "User Permission", "user": user, "allow": link, "for_value": value,
                "apply_to_all_doctypes": 1,
            }).insert()
        frappe.clear_cache(user=user)
        try:
            frappe.set_user(user)
            self.assertNotIn("System Manager", frappe.get_roles())
            visible = frappe.get_list("Budget Line", filters={"name": ["in", lines]},
                                      pluck="name", limit_page_length=0)
            self.assertEqual(set(visible), {lines[0]})
            allowed = frappe.get_doc("Budget Line", lines[0])
            allowed.check_permission("read")
            self.assertIn("approved_budget", get_budget_position(allowed.name))
            for name in lines[1:]:
                restricted = frappe.get_doc("Budget Line", name)
                with self.assertRaises(frappe.PermissionError):
                    restricted.check_permission("read")
                with self.assertRaises(frappe.PermissionError):
                    get_budget_position(name)
        finally:
            frappe.set_user("Administrator")

    def test_procurement_dashboard_and_contract_reporting_native_links(self):
        from frappe.desk.notifications import get_open_count
        from qorg.qorg.procurement_contracting import reporting

        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        method = frappe.get_doc({
            "doctype": "Procurement Method", "naming_series": "PRO-.YYYY.-.#####",
            "method_name": "CI dashboard link " + frappe.generate_hash(length=8),
            "procurement_mode": "Direct",
        }).insert().submit()
        process = frappe.get_doc({
            "doctype": "Procurement Process", "naming_series": "PRO-.YYYY.-.#####",
            "title": "CI procurement dashboard links", "company": company,
            "currency": currency, "estimated_value": 100, "procurement_type": "Goods",
            "procurement_method": method.name, "status": "Draft Setup",
        }).insert()
        dashboard = frappe.get_meta("Procurement Process").get_dashboard_data()
        self.assertEqual(dashboard["non_standard_fieldnames"]["Contract"], "qorg_procurement_process")
        for group in dashboard["transactions"]:
            for doctype in group["items"]:
                fieldname = dashboard["non_standard_fieldnames"].get(doctype, dashboard["fieldname"])
                field = frappe.get_meta(doctype).get_field(fieldname)
                self.assertTrue(field, (doctype, fieldname))
                self.assertEqual((field.fieldtype, field.options), ("Link", "Procurement Process"))
        result = get_open_count("Procurement Process", process.name)
        counts = result["count"]["external_links_found"]
        contract_count = next(item for item in counts if item["doctype"] == "Contract")
        self.assertEqual(contract_count["fieldname"], "qorg_procurement_process")
        self.assertEqual(contract_count["count"], 0)
        # Execute the real report queries, including the formerly invalid Contract columns.
        self.assertTrue(reporting.commitments({"procurement_process": process.name})[0])
        self.assertTrue(any(row.name == process.name for row in reporting.leadtime({"status": "Draft Setup"})[1]))

    def test_framework_call_off_ceiling_and_cancellation_roundtrip(self):
        from frappe.utils import add_days

        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        supplier_group = frappe.db.get_value("Supplier Group", {"is_group":0}, "name")
        if not supplier_group:
            root = frappe.db.get_value("Supplier Group", {"is_group":1}, "name")
            if not root:
                root = frappe.get_doc({"doctype":"Supplier Group", "supplier_group_name":"All Supplier Groups",
                                       "is_group":1}).insert().name
            supplier_group = frappe.get_doc({"doctype":"Supplier Group", "supplier_group_name":"CI Framework Suppliers",
                                             "parent_supplier_group":root,"is_group":0}).insert().name
        suppliers = [frappe.get_doc({"doctype":"Supplier","supplier_name":"CI Framework "+label,
                       "supplier_type":"Company","supplier_group":supplier_group}).insert().name
                     for label in ("A","B","Excluded")]
        naming = "PRO-.YYYY.-.#####"
        from frappe.utils import add_to_date
        from unittest.mock import patch

        def committee(kind):
            return frappe.get_doc({"doctype":"Procure Committee","naming_series":naming,
                "mandate_title":"CI Framework "+kind,"committee_type":kind,"mandate_type":"Permanent",
                "company":company,"valid_from":today(),"valid_to":add_days(today(),30),"quorum":1,
                "members":[{"user":"Administrator","committee_role":"Chair","voting_member":1,
                            "active":1,"member_weight":100}]}).insert().submit()

        main = committee("Main")
        financial = committee("Financial Evaluation")
        method = frappe.get_doc({
            "doctype":"Procurement Method","naming_series":naming,"method_name":"CI Framework Method",
            "procurement_mode":"Framework","requires_procurement_process":1,
            "requires_competition":1,"requires_main_committee":1,"requires_financial_evaluation":1,
            "default_minimum_quotations":2,"default_financial_weight":100,"default_technical_weight":0,
        }).insert().submit()
        process = frappe.get_doc({
            "doctype":"Procurement Process","naming_series":naming,"title":"CI Framework Process",
            "company":company,"currency":currency,"estimated_value":100,"procurement_type":"Goods",
            "procurement_method":method.name,"status":"Draft Setup","main_committee":main.name,
            "financial_committee":financial.name,"technical_weight":0,"financial_weight":100,
        }).insert()
        # Stage transitions may not skip the documented native sequence.
        process.status = "Closed"
        with self.assertRaises(frappe.ValidationError):
            process.save()
        process.reload()
        process.status = "Setup Approved"
        process.save()
        self.assertTrue(process.setup_frozen)
        # Approval freezes setup, but must not itself submit the process.
        with self.assertRaises(frappe.ValidationError):
            process.submit()
        process.reload()
        self.assertEqual(int(process.docstatus),0)

        deadline=add_to_date(now_datetime(),hours=1)
        notice=frappe.get_doc({"doctype":"Procurement Notice","naming_series":naming,
            "procurement_process":process.name,"notice_type":"Tender Notice","title":"CI Framework Notice",
            "published":1,"publish_on":now_datetime(),"deadline":deadline}).insert().submit()
        process.status="Published or Invited"
        process.save()

        def private_file(label):
            return frappe.get_doc({"doctype":"File","file_name":"ci-framework-"+label+".txt",
                "content":"Synthetic CI fixture: "+label,"is_private":1}).insert().file_url

        bids=[]
        for index,supplier_name in enumerate(suppliers[:2]):
            legal_name=frappe.db.get_value("Supplier",supplier_name,"supplier_name")
            email=f"ci-framework-{index}@example.com"
            registration=frappe.get_doc({"doctype":"Supplier Registration","naming_series":"SUP-.YYYY.-.#####",
                "legal_name":legal_name,"supplier_type":"Company","supplier":supplier_name,"email":email,
                "phone":"+12025550123","address_line_1":"CI Street","city":"CI City",
                "contact_person":"CI Contact","contact_phone":"+12025550123","contact_email":email,
                "business_sectors":"Synthetic goods","registration_certificate":private_file(f"certificate-{index}"),
                "conflict_of_interest":1,"sanctions_declaration":1,"anti_fraud_declaration":1,
                "data_consent":1,"registration_status":"Draft"}).insert()
            from frappe.model.workflow import apply_workflow
            for action in ("Submit for Review", "Start Due Diligence", "Approve Supplier"):
                registration = apply_workflow(registration.as_dict(), action)
            self.assertEqual(int(registration.docstatus), 1)
            bid=frappe.get_doc({"doctype":"Procurement Submission","naming_series":naming,
                "procurement_process":process.name,"procurement_notice":notice.name,
                "supplier_registration":registration.name,"supplier":supplier_name,
                "profile_current_confirmation":1,"declaration":1,
                "technical_proposal":private_file(f"technical-{index}"),
                "financial_proposal":private_file(f"financial-{index}")}).insert().submit()
            bids.append(bid)

        # Advance the simulated clock, not the persisted notice or bid history.
        process.status="Submission Closed"
        with patch("qorg.qorg.procurement_contracting.stage_controls.now_datetime",
                   return_value=add_to_date(deadline,minutes=1)):
            process.save()
        process.status="Opening Completed"
        process.save()
        for bid in bids:
            frappe.get_doc({"doctype":"Bid Precheck","naming_series":naming,
                "procurement_process":process.name,"submission":bid.name,
                "result":"Responsive"}).insert().submit()
        process.status="Technical Evaluation Approved"
        process.save()
        for bid,price in zip(bids,(100,120)):
            frappe.get_doc({"doctype":"Financial Evaluation","naming_series":naming,
                "procurement_process":process.name,"submission":bid.name,"supplier":bid.supplier,
                "committee":financial.name,"currency":currency,"original_price":price}).insert().submit()
        process.status="Financial Evaluation Approved"
        process.save()
        summary=frappe.get_doc({"doctype":"Evaluation Summary","naming_series":naming,
            "procurement_process":process.name}).insert().submit()
        self.assertEqual(summary.recommended_supplier,suppliers[0])
        self.assertEqual([row.rank for row in summary.rows],[1,2])
        process.status="Combined Evaluation Completed"
        process.save()
        recommendation=frappe.get_doc({"doctype":"Award Recommendation","naming_series":naming,
            "procurement_process":process.name,"evaluation_summary":summary.name,"recommended_supplier":suppliers[0],
            "recommended_amount":100,"recommendation":"Recommend Award","best_value_rationale":"Lowest evaluated price",
            "main_committee":main.name}).insert().submit()
        award=frappe.get_doc({"doctype":"Award Decision","naming_series":naming,
            "procurement_process":process.name,"award_recommendation":recommendation.name,"decision":"Approved",
            "awarded_supplier":suppliers[0],"awarded_amount":100,"decision_rationale":"Approved evaluated ranking"}).insert().submit()
        self.assertEqual(award.decision,"Approved")
        for stage in ("Award Approved","Closed"):
            process.status=stage
            process.save()
        process.submit()
        self.assertEqual(int(process.docstatus),1)
        agreement = frappe.get_doc({
            "doctype":"Framework Agreement","naming_series":"FRA-.YYYY.-.#####",
            "agreement_title":"CI Framework Ceiling","procurement_process":process.name,
            "company":company,"currency":currency,"valid_from":today(),"valid_to":add_days(today(),30),
            "total_ceiling":100,"selection_method":"Ranked Cascade",
            "call_off_rules":"CI synthetic agreement","agreement_document":"/assets/qorg/images/qorg_project_cycle.png",
            "suppliers":[{"supplier":suppliers[0],"rank":1,"active":1,"ceiling_amount":70},
                         {"supplier":suppliers[1],"rank":2,"active":1,"ceiling_amount":60}],
        }).insert().submit()
        self.assertEqual(agreement.status,"Active")

        def call_off(supplier, amount, date=None):
            return frappe.get_doc({
                "doctype":"Framework Call Off","naming_series":"FRA-.YYYY.-.#####",
                "framework_agreement":agreement.name,"supplier":supplier,"company":company,
                "currency":currency,"call_off_date":date or today(),"amount":amount,
                "selection_justification":"CI synthetic selection",
            })

        with self.assertRaises(frappe.ValidationError):
            call_off(suppliers[2],1).insert()
        with self.assertRaises(frappe.ValidationError):
            call_off(suppliers[0],1,add_days(today(),31)).insert()
        first = call_off(suppliers[0],60).insert().submit()
        self.assertEqual(first.status,"Validated")
        self.assertEqual(float(agreement.reload().consumed_amount),60)
        self.assertEqual(float(agreement.suppliers[0].consumed_amount),60)
        # The new mapped draft stays native. The framework cap is reserved once,
        # and a draft or submitted order may not be duplicated or exceed it.
        from qorg.qorg.procurement_contracting.framework_order import make_purchase_order
        settings_name = frappe.db.get_value("Company Feature Settings", {"company":company}, "name")
        settings = frappe.get_doc("Company Feature Settings",settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.update({"company":company,"enabled":1,"enable_procurement_controls":"Disabled"})
        settings.save()
        item = frappe.get_doc({"doctype":"Item","item_code":"CI-FRAMEWORK-ORDER","item_name":"CI Framework Order Item",
            "item_group":frappe.db.get_value("Item Group",{"is_group":0},"name"),
            "stock_uom":"Nos","is_stock_item":0}).insert().name
        order = make_purchase_order(first.name)
        order.transaction_date = today()
        order.schedule_date = today()
        order.append("items", {"item_code":item,"qty":1,"rate":61,"schedule_date":today(),
                              "uom":"Nos","conversion_factor":1})
        with self.assertRaises(frappe.ValidationError):
            order.insert()
        order = make_purchase_order(first.name)
        order.transaction_date = today()
        order.schedule_date = today()
        order.append("items", {"item_code":item,"qty":1,"rate":60,"schedule_date":today(),
                              "uom":"Nos","conversion_factor":1})
        order.insert()
        self.assertEqual(first.reload().purchase_order,order.name)
        self.assertEqual(first.status,"Purchase Order Created")
        with self.assertRaises(frappe.ValidationError):
            make_purchase_order(first.name)
        order.discard()
        self.assertEqual(frappe.db.get_value("Purchase Order",order.name,"docstatus"),2)
        self.assertFalse(first.reload().purchase_order)
        self.assertEqual(first.status,"Validated")
        self.assertEqual(float(agreement.reload().consumed_amount),60)
        order = make_purchase_order(first.name)
        order.transaction_date = today()
        order.schedule_date = today()
        order.append("items", {"item_code":item,"qty":1,"rate":60,"schedule_date":today(),
                              "uom":"Nos","conversion_factor":1})
        order.insert().submit()
        with self.assertRaises(frappe.ValidationError):
            first.cancel()
        order.cancel()
        self.assertFalse(first.reload().purchase_order)
        self.assertEqual(first.status,"Validated")
        self.assertEqual(float(agreement.reload().consumed_amount),60)
        with self.assertRaises(frappe.ValidationError):
            call_off(suppliers[0],11).insert()
        with self.assertRaises(frappe.ValidationError):
            call_off(suppliers[1],41).insert()
        second = call_off(suppliers[1],40).insert().submit()
        self.assertEqual(float(agreement.reload().consumed_amount),100)
        with self.assertRaises(frappe.ValidationError):
            agreement.cancel()
        first.cancel()
        self.assertEqual(float(agreement.reload().consumed_amount),40)
        self.assertEqual(float(agreement.suppliers[0].consumed_amount),0)
        replacement = call_off(suppliers[0],60).insert().submit()
        self.assertEqual(float(agreement.reload().consumed_amount),100)
        replacement.cancel()
        second.cancel()
        self.assertEqual(float(agreement.reload().consumed_amount),0)
        agreement.cancel()
        self.assertEqual(agreement.reload().status,"Cancelled")

    def test_required_schema_after_migrate(self):
        for app in ("frappe", "erpnext", "hrms", "qorg"):
            self.assertIn(app, frappe.get_installed_apps())
        for doctype, field in (
            ("Stock Reconciliation", "custom_qorg_physical_verification"),
            ("Physical Verification", "snapshot_digest"),
            ("Verification Item", "count_confirmed"),
            ("Contract Amendment", "change_contract_value"),
            ("Shared Cost Allocation Rule", "supersession_snapshot"),
            ("Project", "qorg_budget_control_policy"),
            ("Project", "qorg_default_budget_period"),
            ("Material Request", "qorg_route_approval_status"),
            ("Purchase Order", "qorg_procurement_method"),
            ("Purchase Invoice", "qorg_route_source"),
        ):
            self.assertTrue(frappe.get_meta(doctype).has_field(field), (doctype, field))
        self.assertFalse(frappe.get_meta("Physical Verification").get_field("items").reqd)
        for doctype, field in (("Travel Report", "travel_request"), ("Vehicle Trip", "vehicle_request"), ("Funding Agreement", "agreement_reference")):
            self.assertFalse(frappe.get_meta(doctype).get_field(field).unique)
            self.assertFalse(frappe.db.get_column_index("tab" + doctype, field, unique=True))
            self.assertTrue(frappe.db.get_column_index("tab" + doctype, field, unique=False))

    def test_budget_line_dimension_is_ready_before_posting(self):
        from qorg.qorg.accounting_dimensions.provisioning import provision_budget_line_dimension
        from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import get_doctypes_with_dimensions

        name = frappe.db.get_value("Accounting Dimension", {"document_type": "Budget Line"}, "name")
        self.assertTrue(name)
        for doctype in get_doctypes_with_dimensions():
            if not frappe.db.exists("DocType", doctype):
                continue
            meta = frappe.get_meta(doctype, cached=False)
            field = meta.get_field("budget_line")
            self.assertIsNotNone(field, doctype)
            self.assertEqual((field.fieldtype, field.options), ("Link", "Budget Line"))
            if not (meta.issingle or meta.is_virtual or field.is_virtual):
                self.assertTrue(frappe.db.has_column(doctype, "budget_line"), doctype)
        self.assertIn("Budget Line", frappe.get_meta("Budget").get_field("budget_against").options.splitlines())
        self.assertEqual(provision_budget_line_dimension(), name)

    def test_optional_print_break_compatibility_after_migrate(self):
        from qorg.qorg.printing.page_break_provisioning import page_break_compatibility_issue

        for doctype in ("Sales Invoice Item", "Purchase Order Item"):
            field = frappe.get_meta(doctype).get_field("page_break")
            self.assertIsNotNone(field, doctype)
            self.assertEqual(field.fieldtype, "Check")
        doctype = "Bank Transaction Rule Accounts"
        # The test must also be valid if ERPNext removes or repairs the model.
        if not frappe.db.exists("DocType", doctype):
            return
        meta = frappe.get_meta(doctype, cached=False)
        if page_break_compatibility_issue(doctype, meta):
            self.assertEqual(meta.get_field("party_type").options, "Party Type")
            self.assertEqual(meta.get_field("party").options, "party_type")
            self.assertFalse(frappe.db.exists("Custom Field", f"{doctype}-page_break"))
        else:
            self.assertTrue(meta.has_field("page_break"))

    def test_optional_lending_print_compatibility(self):
        from qorg.qorg.printing.page_break_provisioning import page_break_compatibility_issue

        doctype = "Salary Slip Loan"
        if not frappe.db.exists("DocType", doctype):
            self.skipTest("Upstream HRMS does not ship this child table.")
        meta = frappe.get_meta(doctype)
        issue = page_break_compatibility_issue(doctype, meta)
        if issue:
            self.assertEqual(issue["reason"], "optional_lending_doctype_missing")
            self.assertFalse(frappe.db.exists("DocType", issue["target"]))
            self.assertFalse(frappe.db.exists("Custom Field", f"{doctype}-page_break"))
        else:
            self.assertTrue(meta.has_field("page_break"))

    def test_native_display_aliases(self):
        for source, english, arabic in (
            ("Q Org Design System Settings", "Design System Settings", "إعدادات نظام التصميم"),
            ("QOrg Contract Type", "Contract Type", "نوع العقد"),
            ("QOrg Standard", "Extension Standard", "معيار الإضافة"),
        ):
            self.assertEqual(frappe._(source, lang="en"), english)
            self.assertEqual(frappe._(source, lang="ar"), arabic)
        from qorg.qorg.patches.v6_16.rename_professional_models import MODEL_RENAMES
        for old, new in MODEL_RENAMES:
            self.assertFalse(frappe.db.exists("DocType", old), old)
            self.assertTrue(frappe.db.exists("DocType", new), new)
        self.assertEqual(frappe.get_meta("Widget Definition").get_field("report_filter_rows").options,
                         "Managed Report Filter")
        self.assertEqual(frappe.get_meta("Contract").get_field("qorg_contract_type").options, "Contract Type")

    def test_verification_native_draft_and_submit_guard(self):
        # No production data is copied. Only test records in the disposable site.
        company = self._prepare_stock_company()
        doc = frappe.get_doc({
            "doctype":"Physical Verification", "company":company,
            "verification_type":"Stock", "scope":"Full Count",
        }).insert()
        self.assertEqual(doc.docstatus, 0)
        self.assertEqual(doc.approval_status, "Draft")
        self.assertFalse(doc.get("items"))
        with self.assertRaises(frappe.ValidationError):
            doc.submit()
        doc.reload()
        doc.cutoff_datetime = now_datetime()
        doc.snapshot_locked = 1
        doc.snapshot_digest = "forged"
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    def test_native_dynamic_link_metadata(self):
        for doctype, pointer, reference in (
            ("Shared Cost Allocation Entry", "source_voucher_type", "source_voucher"),
            ("Payroll Allocation Result", "evidence_document_type", "evidence_document"),
        ):
            meta = frappe.get_meta(doctype)
            self.assertEqual(meta.get_field(pointer).fieldtype, "Link")
            self.assertEqual(meta.get_field(pointer).options, "DocType")
            self.assertEqual(meta.get_field(reference).fieldtype, "Dynamic Link")
            self.assertEqual(meta.get_field(reference).options, pointer)
        self.assertEqual(frappe.get_meta("Payroll Allocation Result").get_field("evidence_reference").fieldtype, "Data")

    def test_employee_movement_custom_fields_after_migrate(self):
        from qorg.qorg.employee_lifecycle.movement_provisioning import provision_employee_movements

        for doctype in ("Employee Promotion", "Employee Transfer"):
            meta = frappe.get_meta(doctype, cached=False)
            pointer = meta.get_field("qorg_approved_reference_doctype")
            reference = meta.get_field("qorg_approved_reference")
            self.assertEqual((pointer.fieldtype, pointer.options), ("Link", "DocType"))
            self.assertEqual((reference.fieldtype, reference.options),
                             ("Dynamic Link", pointer.fieldname))
            names = [field.fieldname for field in meta.fields]
            self.assertLess(names.index(pointer.fieldname), names.index(reference.fieldname))
        # Reconciliation can be safely repeated on the migrated schema.
        provision_employee_movements()
        for doctype in ("Employee Promotion", "Employee Transfer"):
            meta = frappe.get_meta(doctype, cached=False)
            self.assertEqual(meta.get_field("qorg_approved_reference").options,
                             "qorg_approved_reference_doctype")

    def test_notification_configuration_matches_active_engines(self):
        from qorg.qorg.project_management.notification_provisioning import (
            RULES, audit_project_notification_configuration,
        )
        # Native Material Request approval uses Submit, never Value Change
        # on docstatus (a system property without DocField metadata).
        approved = frappe.get_doc("Notification", "Procurement - Approved Purchase Request")
        self.assertEqual((approved.document_type,approved.event),("Material Request","Submit"))
        self.assertFalse(approved.value_changed)
        self.assertTrue(frappe.safe_eval(approved.condition, None, {"doc":frappe._dict(docstatus=1,material_request_type="Purchase")}))
        self.assertFalse(frappe.safe_eval(approved.condition, None, {"doc":frappe._dict(docstatus=1,material_request_type="Material Transfer")}))
        self.assertFalse(frappe.safe_eval(approved.condition, None, {"doc":frappe._dict(docstatus=0,material_request_type="Purchase")}))
        # Task uses a native Value Change notification.
        name, field = "Supervisor Remark on Employee Task", "custom_supervisor_remarks"
        self.assertTrue(frappe.get_meta("Task").has_field(field))
        self.assertEqual(frappe.db.get_value("Notification", name, "value_changed"), field, name)
        # Projects use configured rules and disabled native records as templates;
        # enabling duplicate Value Change notifications would send twice.
        self.assertTrue(audit_project_notification_configuration())
        settings = frappe.get_single("Projects Settings")
        rows = {row.notification_key: row for row in settings.project_notification_rules}
        for key, (label, doctype, trigger, _, _) in RULES.items():
            row = rows[key]
            self.assertEqual(row.reference_doctype, doctype)
            self.assertEqual(row.trigger_type, trigger)
            self.assertEqual(row.notification_record, "Project - " + label)
            template = frappe.get_doc("Notification", row.notification_record)
            self.assertEqual(template.document_type, doctype)
            self.assertFalse(template.enabled)
            self.assertEqual(template.condition, "False")
            self.assertTrue(template.subject and template.message)

    def test_real_page_modes_and_authorized_read(self):
        from qorg.qorg.experience.page_presentation import PAGES, build_page_presentation
        from qorg.qorg.experience.executive_brief import build_executive_brief
        for page, prefix in PAGES.items():
            enable = {"executive":"enable_executive_brief", "my_work":"enable_my_work", "preview":"enable_experience_preview"}[prefix]
            frappe.db.set_single_value("Experience Settings", enable, 1)
            for mode in ("Defaults Only", "Hide", "Extend Defaults", "Configured Only"):
                frappe.db.set_single_value("Experience Settings", f"{prefix}_page_metrics_mode", mode)
                frappe.clear_cache(doctype="Experience Settings")
                result = build_page_presentation(page)
                self.assertEqual(result["modes"]["metrics"], "Configured Only")
                self.assertEqual(result["my_work_cards_managed"], page == "my-work-center")
                if page == "executive-brief":
                    brief = build_executive_brief()
                    self.assertEqual(brief["metrics"], [])
                    self.assertEqual(brief["analytics"], [])


    def test_native_stock_count_reconciliation_roundtrip(self):
        from qorg.qorg.inventory_asset_custody.verification_service import (
            create_adjustments, get_linked_reconciliation, load_snapshot,
        )
        company = self._prepare_stock_company()
        warehouse = frappe.get_doc({
            "doctype": "Warehouse", "warehouse_name": "QOrg CI Count Warehouse",
            "company": company, "is_group": 0,
            "parent_warehouse": frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name"),
        }).insert().name
        item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name")
        item = frappe.get_doc({
            "doctype": "Item", "item_code": "QORG-CI-COUNT",
            "item_name": "QOrg CI Count Item", "item_group": item_group,
            "stock_uom": "Nos", "is_stock_item": 1,
        }).insert().name
        receipt = frappe.get_doc({
            "doctype": "Stock Entry", "stock_entry_type": "Material Receipt",
            "purpose": "Material Receipt", "company": company,
            "items": [{"item_code": item, "t_warehouse": warehouse,
                       "qty": 5, "basic_rate": 2, "uom": "Nos", "conversion_factor": 1}],
        }).insert()
        receipt.submit()
        filters = {"item_code": item, "warehouse": warehouse}
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 5)
        verification = frappe.get_doc({
            "doctype": "Physical Verification", "company": company,
            "verification_type": "Stock", "scope": "Full Count", "warehouse": warehouse,
        }).insert()
        verification = load_snapshot(verification.name)
        self.assertEqual(len(verification.items), 1)
        self.assertEqual(float(verification.items[0].book_qty), 5)
        verification.items[0].counted_qty = 4
        verification.items[0].count_confirmed = 1
        verification.save()
        self.assertEqual(verification.approval_status, "Pending Approval")
        verification.submit()
        first = create_adjustments(verification.name)
        self.assertEqual(first, create_adjustments(verification.name))
        rec = frappe.get_doc("Stock Reconciliation", first[0]["name"])
        self.assertEqual(rec.custom_qorg_physical_verification, verification.name)
        rec.items[0].qty = 3
        with self.assertRaises(frappe.ValidationError):
            rec.save()
        rec.reload()
        rec.submit()
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 4)
        self.assertEqual(get_linked_reconciliation(verification.name).docstatus, 1)
        self._assert_linked_journey("physical_verification", verification, rec)
        with self.assertRaises(frappe.ValidationError):
            verification.cancel()
        rec.reload()
        rec.cancel()
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 5)
        verification.reload()
        verification.cancel()
        self.assertEqual(verification.approval_status, "Cancelled")
        self._assert_linked_journey("physical_verification", verification, rec)

        # Standard issue and a QOrg-linked partial receipt return, without Workflow.
        if not frappe.db.exists("Stock Entry Type", "Material Issue"):
            frappe.get_doc({"doctype":"Stock Entry Type","name":"Material Issue",
                            "purpose":"Material Issue","is_standard":1}).insert()
        issue = frappe.get_doc({"doctype":"Stock Entry","stock_entry_type":"Material Issue",
            "purpose":"Material Issue","company":company,
            "items":[{"item_code":item,"s_warehouse":warehouse,"qty":2,"uom":"Nos","conversion_factor":1}]}).insert().submit()
        self.assertEqual(float(frappe.db.get_value("Bin",filters,"actual_qty")),3)
        returned = frappe.get_doc({"doctype":"Stock Entry","stock_entry_type":"Material Receipt",
            "purpose":"Material Receipt","company":company,"custom_return_against_stock_entry":issue.name,
            "items":[{"item_code":item,"t_warehouse":warehouse,"qty":1,"uom":"Nos","conversion_factor":1,
                      "basic_rate":2,"custom_return_against_stock_entry_detail":issue.items[0].name}]}).insert().submit()
        self.assertEqual(float(frappe.db.get_value("Bin",filters,"actual_qty")),4)
        with self.assertRaises(frappe.ValidationError):
            issue.cancel()
        returned.cancel()
        issue.reload()
        issue.cancel()
        self.assertEqual(float(frappe.db.get_value("Bin",filters,"actual_qty")),5)

    def test_native_asset_repair_incident_reference_is_provisioned(self):
        from qorg.qorg.inventory_asset_custody.incident_repair import validate_repair, link_repair, release_repair
        field = frappe.get_meta("Asset Repair").get_field("custom_asset_incident")
        self.assertIsNotNone(field)
        self.assertEqual((field.fieldtype, field.options), ("Link", "Asset Incident"))
        # A standard native repair unrelated to an incident must not need
        # any incident settings, links or records.
        repair = frappe.new_doc("Asset Repair")
        validate_repair(repair)
        link_repair(repair)
        release_repair(repair)

    def test_asset_incident_native_decision_cancel_and_amend_roundtrip(self):
        company = self._prepare_stock_company()
        item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name")
        item = frappe.get_doc({"doctype": "Item", "item_code": "QORG-CI-INCIDENT",
            "item_name": "QOrg CI Incident Item", "item_group": item_group,
            "stock_uom": "Nos", "is_stock_item": 1}).insert().name
        # Verify native submit/cancel, independently of an optional Workflow.
        for workflow in frappe.get_all("Workflow", filters={"document_type": "Asset Incident",
                "is_active": 1}, pluck="name"):
            frappe.db.set_value("Workflow", workflow, "is_active", 0)
        frappe.clear_cache(doctype="Asset Incident")
        incident = frappe.get_doc({"doctype": "Asset Incident", "company": company,
            "item_code": item, "quantity": 1, "incident_type": "Damage",
            "incident_date": today(), "incident_description": "Synthetic CI incident",
            "decision": "Pending"}).insert()
        self.assertEqual((incident.docstatus, incident.incident_status), (0, "Draft"))
        with self.assertRaises(frappe.ValidationError):
            incident.submit()
        incident.reload()
        incident.decision = "No Action"
        incident.save()
        incident.submit()
        incident.reload()
        self.assertEqual((incident.docstatus, incident.incident_status), (1, "Resolved"))
        incident.cancel()
        incident.reload()
        self.assertEqual((incident.docstatus, incident.incident_status), (2, "Cancelled"))
        amended = frappe.copy_doc(incident)
        amended.docstatus = 0
        amended.amended_from = incident.name
        amended.insert()
        self.assertEqual((amended.docstatus, amended.incident_status), (0, "Draft"))
        amended.submit()
        amended.reload()
        self.assertEqual((amended.docstatus, amended.incident_status), (1, "Resolved"))
        self.assertEqual(frappe.db.get_value("Asset Incident", incident.name, "docstatus"), 2)

        draft = frappe.get_doc({"doctype": "Asset Incident", "company": company,
            "item_code": item, "quantity": 1, "incident_type": "Damage",
            "incident_date": today(), "incident_description": "Synthetic discarded incident",
            "decision": "No Action"}).insert()
        draft.discard()
        draft.reload()
        self.assertEqual((draft.docstatus, draft.incident_status), (2, "Cancelled"))

    def _existing_ci_asset(self, company, label):
        account = frappe.db.get_value("Account", {"company":company,"is_group":0,"account_type":"Fixed Asset"}, "name")
        if not account:
            parent = frappe.db.get_value("Account", {"company":company,"is_group":1,"account_type":"Fixed Asset"}, "name")
            if not parent:
                parent = frappe.db.get_value("Account", {"company":company,"is_group":1,"root_type":"Asset",
                    "parent_account":["is","not set"]}, "name")
            account = frappe.get_doc({"doctype":"Account","account_name":"CI Fixed Equipment",
                "company":company,"parent_account":parent,"account_type":"Fixed Asset","is_group":0}).insert().name
        category = frappe.get_doc({"doctype":"Asset Category","asset_category_name":"CI "+label+" Category",
            "non_depreciable_category":1,"enable_cwip_accounting":0,
            "accounts":[{"company_name":company,"fixed_asset_account":account}]}).insert().name
        item = frappe.get_doc({"doctype":"Item","item_code":"CI-"+label.upper()+"-ASSET","item_name":"CI "+label+" Asset",
            "item_group":frappe.db.get_value("Item Group",{"is_group":0},"name"), "stock_uom":"Nos",
            "is_fixed_asset":1,"is_stock_item":0,"asset_category":category}).insert().name
        location = frappe.get_doc({"doctype":"Location","location_name":"CI "+label+" Location"}).insert().name
        asset = frappe.get_doc({"doctype":"Asset","asset_name":"CI Existing "+label+" Asset",
            "item_code":item,"asset_category":category,"company":company,"asset_type":"Existing Asset",
            "location":location,"purchase_date":today(),"available_for_use_date":today(),
            "net_purchase_amount":100,"purchase_amount":100,"calculate_depreciation":0,
            "asset_owner":"Company","asset_quantity":1}).insert().submit()
        return asset

    def test_asset_incident_native_repair_link_draft_cancel_roundtrip(self):
        from qorg.qorg.inventory_asset_custody.actions import make_asset_repair
        company = self._prepare_stock_company()
        asset = self._existing_ci_asset(company, "Repair")
        incident = frappe.get_doc({"doctype":"Asset Incident","company":company,"asset":asset.name,
            "incident_type":"Damage","incident_date":today(),"incident_description":"CI repair incident",
            "decision":"Repair","corrective_action":"Repair without capitalized or stock costs"}).insert().submit()
        repair = make_asset_repair(incident.name)
        self.assertEqual(repair.custom_asset_incident,incident.name)
        duplicate = make_asset_repair(incident.name)
        repair.insert()
        self.assertEqual(frappe.db.get_value("Asset Incident",incident.name,"asset_repair"),repair.name)
        self.assertEqual(make_asset_repair(incident.name).name,repair.name)
        with self.assertRaises(frappe.ValidationError):
            duplicate.insert()
        with self.assertRaises(frappe.ValidationError):
            incident.reload().cancel()
        incident.reload()
        self.assertEqual(incident.docstatus,1)
        frappe.delete_doc("Asset Repair",repair.name)
        self.assertFalse(frappe.db.get_value("Asset Incident",incident.name,"asset_repair"))
        discarded = make_asset_repair(incident.name).insert()
        discarded.discard()
        self.assertEqual(frappe.db.get_value("Asset Repair",discarded.name,"docstatus"),2)
        self.assertFalse(frappe.db.get_value("Asset Incident",incident.name,"asset_repair"))
        replacement = make_asset_repair(incident.name)
        replacement.repair_status = "Completed"
        replacement.completion_date = now_datetime()
        replacement.insert().submit()
        self.assertEqual(frappe.db.get_value("Asset Incident",incident.name,"asset_repair"),replacement.name)
        self.assertFalse(frappe.db.exists("GL Entry",{"voucher_type":"Asset Repair","voucher_no":replacement.name}))
        self._assert_linked_journey("asset_lifecycle", asset, incident, replacement)
        replacement.cancel()
        self.assertFalse(frappe.db.get_value("Asset Incident",incident.name,"asset_repair"))
        incident.reload().cancel()
        self.assertEqual(incident.incident_status,"Cancelled")

    def test_native_asset_custody_issue_return_and_reversal(self):
        from qorg.qorg.inventory_asset_custody.actions import make_asset_custody, make_asset_return

        company = self._prepare_stock_company()
        asset = self._existing_ci_asset(company, "Custody")
        employee = self._active_employee(company)
        location = frappe.get_doc({"doctype":"Location","location_name":"CI Custody Return Store"}).insert().name
        for workflow in frappe.get_all("Workflow", filters={"document_type":"Asset Custody","is_active":1}, pluck="name"):
            frappe.db.set_value("Workflow",workflow,"is_active",0)
        frappe.clear_cache(doctype="Asset Custody")
        # Native Asset Movement owns the location and custodian; QOrg owns
        # the custody document and reciprocal references.
        issue = frappe.get_doc({"doctype":"Asset Movement","company":company,"purpose":"Issue",
            "transaction_date":now_datetime(),"assets":[{"asset":asset.name,"to_employee":employee}]}).insert().submit()
        self.assertEqual(asset.reload().custodian,employee)
        custody = make_asset_custody(issue.name)
        self.assertEqual((custody.asset,custody.custodian,custody.company),(asset.name,employee,company))
        custody.condition_at_issue = "Good"
        custody.insert()
        with self.assertRaises(frappe.ValidationError):
            custody.submit()
        custody.reload()
        custody.recipient_declaration = 1
        custody.save().submit()
        self.assertEqual(custody.reload().custody_status,"Active")
        self.assertEqual(asset.reload().custom_current_custody,custody.name)
        self.assertEqual(issue.reload().custom_asset_custody,custody.name)
        with self.assertRaises(frappe.ValidationError):
            issue.cancel()
        issue.reload()
        # Direct native receipt without the matching custody is not allowed.
        ordinary = frappe.get_doc({"doctype":"Asset Movement","company":company,"purpose":"Receipt",
            "transaction_date":now_datetime(),"assets":[{"asset":asset.name,"from_employee":employee,
            "target_location":location}]})
        with self.assertRaises(frappe.ValidationError):
            ordinary.insert()
        returned = make_asset_return(custody.name)
        returned.transaction_date = now_datetime()
        returned.assets[0].target_location = location
        returned.insert().submit()
        self.assertEqual((custody.reload().custody_status,custody.return_movement),("Returned",returned.name))
        self.assertFalse(asset.reload().custodian)
        self.assertEqual(asset.location,location)
        self.assertFalse(asset.custom_current_custody)
        with self.assertRaises(frappe.ValidationError):
            custody.cancel()
        custody.reload()
        returned.cancel()
        self.assertEqual(custody.reload().custody_status,"Active")
        self.assertFalse(custody.return_movement)
        self.assertEqual(asset.reload().custodian,employee)
        self.assertEqual(asset.custom_current_custody,custody.name)
        custody.cancel()
        self.assertEqual(custody.reload().custody_status,"Cancelled")
        self.assertFalse(asset.reload().custom_current_custody)
        self.assertFalse(issue.reload().custom_asset_custody)
        issue.cancel()
        self.assertFalse(asset.reload().custodian)

    def _ci_change_project(self, label, abbr):
        self._prepare_stock_company()
        company = frappe.get_doc({"doctype":"Company","company_name":"CI Budget "+label+" Company",
            "abbr":abbr,"default_currency":"USD","country":"United States"}).insert().name
        currency = frappe.db.get_value("Company",company,"default_currency")
        employee = self._active_employee(company)
        department = frappe.db.get_value("Department", {"company":company,"is_group":0},"name")
        if not department:
            root = frappe.db.get_value("Department", {"is_group":1,"parent_department":["is","not set"]},"name")
            department = frappe.get_doc({"doctype":"Department","company":company,"department_name":"CI "+label+" Department",
                "parent_department":root,"is_group":0}).insert().name
        emp=frappe.get_doc("Employee",employee)
        emp.department=department
        emp.save()
        project=frappe.get_doc({"doctype":"Project","project_name":"CI Controlled Budget "+label,"company":company,
            "custom_project_manager":employee,"custom_project_currency":currency,"qorg_budget_control_policy":"Disabled",
            "custom_project_core_team":[{"employee":employee,"project_role":"Project Manager","active":1}]}).insert()
        fiscal=frappe.db.get_value("Fiscal Year",{"year_start_date":["<=",today()],"year_end_date":[">=",today()]},
            ["name","year_start_date","year_end_date"],as_dict=True)
        period=frappe.get_doc({"doctype":"Budget Period","company":company,"period_code":"CI-"+label.upper()+"-PERIOD",
            "period_name":"CI "+label+" Period","fiscal_year":fiscal.name,"from_date":fiscal.year_start_date,
            "to_date":fiscal.year_end_date,"status":"Open","allow_commitments":1,"allow_actuals":1}).insert()
        root=frappe.db.get_value("Budget Line",{"project":project.name,"is_group":1,"parent_budget_line":["is","not set"]},"name")
        if not root:
            root=frappe.get_doc({"doctype":"Budget Line","project":project.name,"name1":"CI Transfer Root",
                "currency":currency,"is_group":1,"status":"Draft"}).insert().name
        leaves=[]
        for label,amount in (("CI Source",100),("CI Target",150)):
            leaves.append(frappe.get_doc({"doctype":"Budget Line","project":project.name,"name1":label,
                "parent_budget_line":root,"is_group":0,"currency":currency,"status":"Approved",
                "allow_budget_transfer":1,"flexibility_percent":10,
                "period_allocations":[{"budget_period":period.name,"allocated_amount":amount}]}).insert().name)
        return company,project.name,employee,department,period.name,root,leaves

    def test_contract_party_models_and_native_amendment_roundtrip(self):
        from frappe.utils import add_days
        company = self._prepare_stock_company()
        employee = self._active_employee(company)
        currency = frappe.db.get_value("Company", company, "default_currency")
        for dt in ("Contract", "Contract Amendment"):
            for wf in frappe.get_all("Workflow", filters={"document_type": dt, "is_active": 1}, pluck="name"):
                frappe.db.set_value("Workflow", wf, "is_active", 0)
            frappe.clear_cache(doctype=dt)
        no_party_type = frappe.get_doc({"doctype":"Contract Type","type_name":"CI Internal Agreement",
            "category":"Other","party_model":"No Counterparty","is_active":1,"requires_signed_document":0}).insert()
        extended_type = frappe.get_doc({"doctype":"Contract Type","type_name":"CI Extended Agreement",
            "category":"Other","party_model":"Extended Party","is_active":1,"requires_signed_document":0,
            "allowed_parties":[{"party_mode":"Extended","party_doctype":"Company","is_active":1,"is_default":1}]}).insert()
        other_company = frappe.get_doc({"doctype":"Company","company_name":"CI Contract Counterparty",
            "abbr":"CICC","default_currency":currency,"country":"United States"}).insert().name

        def contract(**values):
            return frappe.get_doc({"doctype":"Contract","contract_terms":"<p>CI synthetic agreement.</p>",
                "start_date":add_days(today(),-10),"end_date":add_days(today(),60),
                "qorg_company":company,"qorg_currency":currency,**values})

        native = contract(party_type="Employee",party_name=employee).insert()
        self.assertEqual(native.party_full_name,frappe.db.get_value("Employee",employee,"employee_name"))
        with self.assertRaises(frappe.ValidationError):
            contract(party_type="Customer").insert()
        internal = contract(qorg_contract_type=no_party_type.name,party_type="Customer",
            qorg_contract_value=100).insert()
        self.assertFalse(internal.party_type)
        self.assertFalse(internal.party_full_name)
        extended = contract(qorg_contract_type=extended_type.name,party_type="Customer",
            qorg_counterparty_doctype="Company",qorg_counterparty=other_company).insert().submit()
        self.assertFalse(extended.party_type)
        self.assertEqual(extended.reload().qorg_counterparty,other_company)
        internal.submit()
        self.assertEqual(internal.docstatus,1)
        def amendment(effective_date, **values):
            return frappe.get_doc({"doctype":"Contract Amendment","contract":internal.name,
                "amendment_type":"Duration","effective_date":effective_date,"reason":"CI approved amendment",
                "change_summary":"CI duration change",**values})
        stale = amendment(add_days(today(),-2),new_end_date=add_days(today(),75)).insert()
        future = frappe.get_doc({"doctype":"Contract Amendment","contract":internal.name,
            "amendment_type":"Duration","effective_date":add_days(today(),1),"reason":"CI future amendment",
            "change_summary":"CI future duration","new_end_date":add_days(today(),100)}).insert()
        with self.assertRaises(frappe.ValidationError):
            future.submit()
        applied = amendment(add_days(today(),-1),new_end_date=add_days(today(),90)).insert().submit()
        self.assertEqual(applied.reload().status,"Applied")
        internal.reload()
        self.assertEqual(getdate(internal.end_date),getdate(add_days(today(),90)))
        self.assertEqual(float(internal.qorg_contract_value),100)
        self.assertEqual(internal.qorg_version_number,2)
        with self.assertRaises(frappe.ValidationError):
            stale.submit()
        with self.assertRaises(frappe.ValidationError):
            applied.cancel()
        correction = amendment(today(),new_end_date=add_days(today(),60)).insert().submit()
        self.assertEqual(correction.reload().status,"Applied")
        self.assertEqual(getdate(internal.reload().end_date),getdate(add_days(today(),60)))
        self.assertEqual(internal.qorg_version_number,3)

    def test_budget_transfer_native_roundtrip(self):
        from qorg.qorg.project_management.services.change_control import confirm_manual_implementation
        from qorg.qorg.finance_period_control.budget_position import get_budget_position
        company,project,employee,department,period,root,leaves=self._ci_change_project("Change","CBCH")
        for workflow in frappe.get_all("Workflow", filters={"document_type":"Project Change Request","is_active":1},pluck="name"):
            frappe.db.set_value("Workflow",workflow,"is_active",0)
        frappe.clear_cache(doctype="Project Change Request")

        def request(source,target,amount):
            current = frappe.db.get_value("Budget Line", source, "line_cost")
            return frappe.get_doc({"doctype":"Project Change Request","project":project,
                "change_title":"CI Budget Transfer","requested_by":employee,"change_type":"Budget Change",
                "change_category":"Project Budget","current_situation":"Synthetic original budget",
                "proposed_change":"Transfer between approved lines","change_justification":"CI acceptance",
                "impact_analysis":"No change in approved total","budget_transfer_required":1,
                "affected_items":[{"reference_doctype":"Budget Line","reference_document":source,
                    "current_approved_value":str(current),"proposed_value":str(current-amount),
                    "change_description":"Budget transfer"}],
                "budget_transfer_rows":[{"source_budget_line":source,"target_budget_line":target,
                    "budget_period":period,"transfer_amount":amount}]})

        draft=request(leaves[0],leaves[1],5).insert()
        self.assertEqual((draft.change_request_code,draft.requesting_department),(draft.name,department))
        draft.submit()
        self.assertEqual(draft.reload().status,"Approved")
        self.assertEqual(get_budget_position(leaves[0])["approved_budget"],100)
        draft.cancel()
        self.assertEqual(draft.reload().status,"Cancelled")

        transfer=request(leaves[0],leaves[1],5).insert().submit()
        confirm_manual_implementation(transfer.name,"CI approval evidence")
        transfer.reload()
        self.assertEqual((transfer.status,transfer.change_applied),("Implemented",1))
        audit=frappe.get_doc("Budget Transfer Audit",transfer.budget_transfer_audit)
        self.assertEqual(float(audit.total_transferred),5)
        self.assertEqual((float(audit.rows[0].source_previous_amount),float(audit.rows[0].source_new_amount)),(100,95))
        self.assertEqual((get_budget_position(leaves[0])["approved_budget"],get_budget_position(leaves[1])["approved_budget"]),(95,155))
        self.assertEqual(float(frappe.db.get_value("Budget Line",root,"line_cost")),250)
        confirm_manual_implementation(transfer.name,"Repeat CI call")
        self.assertEqual(frappe.db.count("Budget Transfer Audit",{"project_change_request":transfer.name}),1)
        with self.assertRaises(frappe.ValidationError):
            transfer.cancel()
        transfer.reload()
        correction=request(leaves[1],leaves[0],5).insert().submit()
        confirm_manual_implementation(correction.name,"CI compensating change")
        self.assertEqual((get_budget_position(leaves[0])["approved_budget"],get_budget_position(leaves[1])["approved_budget"]),(100,150))

    def test_shared_cost_rule_version_native_roundtrip(self):
        from frappe.utils import add_days
        from qorg.qorg.shared_cost_allocation.engine import create_changed_rule
        company,project,employee,department,period,root,leaves=self._ci_change_project("Version","CBVR")
        center=frappe.db.get_value("Cost Center",{"company":company,"is_group":0},"name")
        rule=frappe.get_doc({"doctype":"Shared Cost Allocation Rule","rule_name":"CI Versioned Rule",
            "company":company,"allocation_category":"Shared Operating Cost","allocation_method":"Fixed Percentage",
            "source_selection_mode":"Filtered GL Entries","source_cost_center":center,
            "effective_from":add_days(today(),-10),"effective_to":add_days(today(),10),
            "justification":"CI rule revision",
            "targets":[{"project":project,"cost_center":center,"budget_line":leaves[1],
                        "allow_allocation":1,"allocation_percentage":100}]}).insert().submit()
        original_end=getdate(rule.effective_to)
        successor=frappe.get_doc("Shared Cost Allocation Rule",create_changed_rule(rule.name,
            change_effective_date=today(),change_reason="CI prospective version"))
        self.assertEqual((successor.docstatus,successor.rule_version),(0,"1.1"))
        self.assertEqual(rule.reload().status,"Active")
        successor.submit()
        self.assertEqual(rule.reload().status,"Superseded")
        self.assertEqual(getdate(rule.effective_to),getdate(add_days(today(),-1)))
        with self.assertRaises(frappe.ValidationError):
            rule.cancel()
        rule.reload()
        successor.cancel()
        self.assertEqual(rule.reload().status,"Active")
        self.assertEqual(getdate(rule.effective_to),original_end)

    def test_material_request_policy_project_scope(self):
        from decimal import Decimal
        from qorg.qorg.procurement_contracting.material_request import resolve_material_request_project
        from qorg.qorg.procurement_contracting.policy_engine import PolicyContext, PolicyRule, resolve_policy

        general = PolicyRule("general", "CI", "USD", "Services", 0, None, "Direct")
        scoped = PolicyRule("scoped", "CI", "USD", "Services", 0, None, "RFQ", project="P-1")
        cases = (
            ({"custom_project": "P-1"}, [{"project": "P-1"}, {}], "P-1", "scoped"),
            ({"project": "P-1"}, [{"project": "P-1"}], "P-1", "scoped"),
            ({}, [{"project": "P-1"}, {"project": "P-1"}], "P-1", "scoped"),
            ({}, [{"project": "P-1"}, {}], None, "general"),
            ({}, [{"project": "P-1"}, {"project": "P-2"}], None, "general"),
            ({"custom_project": "P-1"}, [{"project": "P-2"}], None, "general"),
            ({"project": "P-2", "custom_project": "P-1"}, [], None, "general"),
            ({}, [{}], None, "general"),
        )
        for header, rows, expected_project, expected_rule in cases:
            with self.subTest(header=header, rows=rows):
                doc = frappe._dict(header, items=[frappe._dict(row) for row in rows])
                project = resolve_material_request_project(doc)
                self.assertEqual(project, expected_project)
                context = PolicyContext("CI", "USD", "Services", Decimal("150"), getdate(today()), project=project)
                self.assertEqual(resolve_policy(context, [general, scoped])["rule"], expected_rule)

    def test_material_request_policy_risk_scope(self):
        from unittest.mock import patch
        from qorg.qorg.procurement_contracting import material_request as procurement

        rule_field = frappe.get_meta("Procurement Policy Rule").get_field("risk_level")
        request_field = frappe.get_meta("Material Request").get_field("custom_procurement_risk_level")
        self.assertEqual(rule_field.options.split("\n"), ["", "Low", "Medium", "High", "Critical"])
        self.assertEqual(request_field.options.split("\n"), rule_field.options.split("\n"))
        request = frappe.get_doc({
            "doctype": "Material Request", "material_request_type": "Purchase",
            "company": "CI", "transaction_date": today(), "custom_procurement_type": "Services",
            "items": [{"qty": 1, "custom_estimated_unit_cost": 150}],
        })
        general = frappe._dict(name="General",company="CI",currency="USD",procurement_type="Services",
            minimum_amount=0,maximum_amount=1000,procurement_method="Direct",priority=0, emergency_only=0)
        high = frappe._dict(general)
        high.update({"name": "High risk", "risk_level": "High", "procurement_method": "RFQ"})
        method = frappe._dict(docstatus=1, disabled=0, requires_procurement_process=0, uses_standard_rfq=0)
        with (
             patch.object(procurement, "is_extended_procurement_enabled", return_value=True),
             patch.object(procurement.frappe, "get_cached_value", return_value="USD"),
             patch.object(procurement.frappe, "get_all", return_value=[general, high]),
             patch.object(procurement.frappe, "get_doc", return_value=method),
             patch.object(procurement, "get_setting", side_effect=lambda key, default=None: default),
        ):
            for risk, expected in (("", "General"), ("Low", "General"), ("High", "High risk")):
                request.custom_procurement_risk_level = risk
                self.assertTrue(procurement.apply_procurement_policy(request))
                self.assertEqual(request.custom_procurement_policy_rule, expected)
            for status, disabled in ((0, 0), (2, 0), (1, 1)):
                method.docstatus, method.disabled = status, disabled
                with self.assertRaises(frappe.ValidationError):
                    procurement.apply_procurement_policy(request)

    def test_active_procurement_policy_requires_submitted_enabled_method(self):
        from unittest.mock import patch
        from qorg.qorg.procurement_contracting import doctype_validators as validators
        rule = frappe._dict(name="Probe", company="CI", currency="USD", procurement_type="Services",
            minimum_amount=0, maximum_amount=1000, procurement_method="Direct", priority=0,
            docstatus=1, disabled=0)
        for method in (None, frappe._dict(docstatus=0, disabled=0),
                       frappe._dict(docstatus=2, disabled=0), frappe._dict(docstatus=1, disabled=1)):
            with patch.object(validators.frappe.db, "get_value", return_value=method):
                with self.assertRaises(frappe.ValidationError):
                    validators.validate_policy_rule(rule)
        with (
            patch.object(validators.frappe.db, "get_value", return_value=frappe._dict(docstatus=1, disabled=0)),
            patch.object(validators.frappe, "get_all", return_value=[]),
        ):
            validators.validate_policy_rule(rule)

    def test_project_closure_has_unassessed_gate_without_project(self):
        from qorg.qorg.finance_budget_grants.closeout import refresh_project_closeout
        field = frappe.get_meta("Project Closure").get_field("financial_closeout_status")
        self.assertEqual(field.default, "Not Assessed")
        self.assertIn("Not Assessed", field.options.split("\n"))
        doc = frappe.new_doc("Project Closure")
        doc.project = None
        doc.financial_closeout_status = "Passed"
        doc.open_commitments_amount = 5
        doc.unsettled_advances_amount = 10
        self.assertIsNone(refresh_project_closeout(doc))
        self.assertEqual(doc.financial_closeout_status, "Not Assessed")
        self.assertEqual(doc.open_commitments_amount, 0)
        self.assertEqual(doc.unsettled_advances_amount, 0)

    def test_policy_overlap_excludes_cancelled_rules(self):
        from unittest.mock import patch
        from qorg.qorg.procurement_contracting import doctype_validators as validators
        rule = frappe._dict(name="Probe", company="CI", currency="USD", procurement_type="Services",
            minimum_amount=0, maximum_amount=1000, procurement_method="Direct", priority=0)
        with patch.object(validators.frappe, "get_all", return_value=[]) as query:
            validators.validate_policy_rule(rule)
        self.assertEqual(query.call_args.kwargs["filters"]["docstatus"], ["<", 2])

    def test_widget_preview_uses_saved_filters_and_limit(self):
        from qorg.qorg.experience.widget_record_list import get_record_list
        from qorg.qorg.experience.widget_runtime import preview_widget
        user = frappe.session.user
        open_todo = frappe.get_doc({"doctype":"ToDo", "description":"CI scoped open widget record",
                                   "allocated_to":user, "status":"Open", "date":today()}).insert()
        frappe.get_doc({"doctype":"ToDo", "description":"CI scoped closed widget record",
                        "allocated_to":user, "status":"Closed", "date":today()}).insert()
        key = "ci_scoped_open_todo"
        widget = frappe.get_doc({"doctype":"Widget Definition", "widget_key":key, "label":"CI Open Work",
            "enabled":1,"widget_type":"List","data_source_type":"DocType","metric_source_doctype":"ToDo",
            "provider_method":"qorg.qorg.experience.widget_record_list.get_record_list","placement":"My Work Center",
            "permission_mode":"Current User","interaction":"Route","refresh_policy":"On Load","stale_after_seconds":900,
            "item_limit":1,"surfaces":"my-work-center","source_filters":[
                {"fieldname":"allocated_to","operator":"=","value_source":"Current User"},
                {"fieldname":"status","operator":"=","value_source":"Fixed Value","value":"Open"},
                {"fieldname":"name","operator":"=","value_source":"Fixed Value","value":open_todo.name}]}).insert()
        result = get_record_list(widget, {"allocated_to":["=",user]})
        self.assertEqual(len(result["rows"]),1)
        self.assertEqual(result["rows"][0]["name"],open_todo.name)
        self.assertEqual(preview_widget(key)["count"],1)
        with self.assertRaises(ValueError):
            get_record_list(widget, {"status":"Closed"})

    def test_project_budget_tree_independent_of_native_budget(self):
        from qorg.qorg.finance_period_control.budget_sync import sync
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        fiscal = frappe.db.get_value("Fiscal Year", {
            "year_start_date": ["<=", today()], "year_end_date": [">=", today()],
        }, ["name", "year_start_date", "year_end_date"], as_dict=True)
        manager = self._active_employee(company)
        project = frappe.get_doc({
            "doctype": "Project", "project_name": "CI Project Budget Tree", "company": company,
            "custom_project_manager": manager, "custom_project_currency": currency,
            "qorg_budget_control_policy": "Disabled",
        }).insert()
        period = frappe.get_doc({
            "doctype": "Budget Period", "period_code": "CI-PROJECT-BUDGET-PERIOD",
            "period_name": "CI Project Budget Period", "company": company,
            "fiscal_year": fiscal.name, "from_date": fiscal.year_start_date,
            "to_date": fiscal.year_end_date, "status": "Draft",
        }).insert()
        root_name = frappe.db.get_value("Budget Line", {
            "project": project.name, "is_group": 1, "parent_budget_line": ["is", "not set"],
        }, "name")
        if not root_name:
            root_name = frappe.get_doc({
                "doctype": "Budget Line", "project": project.name, "name1": "Budget Root",
                "currency": currency, "is_group": 1, "status": "Draft",
            }).insert().name
        leaves=[]
        for title, amount in (("Supplies", 100), ("Services", 150)):
            line = frappe.get_doc({
                "doctype": "Budget Line", "project": project.name, "name1": title,
                "parent_budget_line": root_name, "is_group": 0, "currency": currency,
                "status": "Approved",
                "recognition_basis": "Expense and Asset Acquisition" if title == "Supplies" else "Expense Only",
                "period_allocations": [{"budget_period": period.name, "allocated_amount": amount}],
            }).insert()
            self.assertEqual(float(line.line_cost), amount)
            self.assertFalse(line.erpnext_budget)
            leaves.append(line.name)
        self.assertEqual(float(frappe.db.get_value("Budget Line", root_name, "line_cost")), 250)
        root = frappe.get_doc("Budget Line", root_name)
        for name in leaves:
            line = frappe.get_doc("Budget Line", name)
            self.assertTrue(root.lft < line.lft < line.rgt < root.rgt)
            self.assertIn(root_name, line.get_ancestors())
        # Reproduce pre-fix zero indexes only in the disposable database.
        from qorg.qorg.patches.v6_16.repair_budget_line_nested_set import execute
        for name in [root_name, *leaves]:
            frappe.db.set_value("Budget Line", name, {"lft":0,"rgt":0}, update_modified=False)
        execute()
        root.reload()
        self.assertEqual(float(root.line_cost), 250)
        for name in leaves:
            line=frappe.get_doc("Budget Line", name)
            self.assertTrue(root.lft < line.lft < line.rgt < root.rgt)
        self.assertFalse(frappe.db.exists("Budget", {"project": project.name}))
        from qorg.qorg.finance_period_control.budget_position import get_budget_position
        position = get_budget_position(root_name)
        self.assertEqual(position["approved_budget"], 250)
        self.assertEqual(position["posted_actual"], 0)
        self.assertEqual(position["expected_additional"], 0)
        self.assertEqual(position["available_after_expected"], 250)
        self.assertFalse(position["partial"])
        from qorg.qorg.project_management.insights_api import get_project_finance_summary
        summary = get_project_finance_summary(project.name)
        self.assertEqual(summary["kpis"]["available_balance"], 250)
        self.assertEqual(summary["kpis"]["expected_additional"], 0)
        expense = frappe.db.get_value("Account", {"company":company, "root_type":"Expense",
            "is_group":0, "account_currency":currency, "account_type":["not in", ["Tax", "Depreciation", "Round Off"]]}, "name")
        bank = frappe.db.get_value("Account", {"company":company, "is_group":0, "account_type":"Cash", "account_currency":currency}, "name")
        center = frappe.db.get_value("Cost Center", {"company":company, "is_group":0}, "name")
        self.assertTrue(expense and bank and center)
        journal = frappe.get_doc({"doctype":"Journal Entry", "company":company, "posting_date":today(),
            "voucher_type":"Journal Entry", "accounts":[
                {"account":expense,"debit_in_account_currency":25,"project":project.name,
                 "budget_line":leaves[0],"cost_center":center},
                {"account":bank,"credit_in_account_currency":25,"cost_center":center},
            ]}).insert()
        self.assertEqual(get_budget_position(leaves[0])["posted_actual"], 0)
        journal.submit()
        # The hook collector receives this line even if its form has never
        # been opened. IntegrationTestCase keeps the outer transaction open,
        # so execute the worker explicitly here instead of committing fixtures.
        from qorg.qorg.finance_period_control.budget_refresh import refresh_line, _PENDING_KEY
        self.assertIn(leaves[0], getattr(frappe.local, _PENDING_KEY))
        refresh_line(leaves[0], force=True)
        stored = frappe.db.get_value("Budget Line", leaves[0],
            ["position_posted_actual","position_available_expected","position_refresh_status"], as_dict=True)
        self.assertEqual(float(stored.position_posted_actual),25)
        self.assertEqual(float(stored.position_available_expected),75)
        self.assertEqual(stored.position_refresh_status,"Current")
        self.assertEqual(get_budget_position(leaves[0])["posted_actual"], 25)
        self.assertEqual(get_budget_position(root_name)["available_after_expected"], 225)
        journal.cancel()
        refresh_line(leaves[0], force=True)
        self.assertEqual(float(frappe.db.get_value("Budget Line", leaves[0], "position_posted_actual")),0)
        self.assertEqual(float(frappe.db.get_value("Budget Line", leaves[0], "position_available_expected")),100)
        self.assertEqual(get_budget_position(root_name)["posted_actual"], 0)
        self.assertEqual(get_budget_position(root_name)["available_after_expected"], 250)
        # Native stock procurement, partial receipt, partial invoice and cancellation
        # on the disposable site. No GL rows or commitment events are fabricated.
        # Explicitly exercise the native procurement path without requiring an
        # extended procurement policy. Turn period control on for this phase.
        settings_name=frappe.db.get_value("Company Feature Settings", {"company":company}, "name")
        settings=frappe.get_doc("Company Feature Settings",settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.update({"company":company,"enabled":1,"enable_procurement_controls":"Disabled"})
        settings.save()
        period.status="Open"
        period.allow_commitments=1
        period.allow_actuals=1
        period.save()
        period.status="Closed"
        with self.assertRaises(frappe.ValidationError):
            period.save()
        period.reload()
        project.qorg_budget_control_policy="Stop"
        project.qorg_default_budget_period=period.name
        project.save()
        from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
        from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice
        warehouse=frappe.get_doc({"doctype":"Warehouse","warehouse_name":"CI Budget Receipt Warehouse",
            "company":company,"is_group":0,
            "parent_warehouse":frappe.db.get_value("Warehouse",{"company":company,"is_group":1},"name")}).insert().name
        item=frappe.get_doc({"doctype":"Item","item_code":"CI-BUDGET-RECEIPT","item_name":"CI Budget Receipt Item",
            "item_group":frappe.db.get_value("Item Group",{"is_group":0},"name"),
            "stock_uom":"Nos","is_stock_item":1}).insert().name
        supplier_group=frappe.db.get_value("Supplier Group",{"is_group":0},"name")
        if not supplier_group:
            supplier_root=frappe.db.get_value("Supplier Group",{"is_group":1},"name")
            if not supplier_root:
                supplier_root=frappe.get_doc({"doctype":"Supplier Group","supplier_group_name":"All Supplier Groups","is_group":1}).insert().name
            supplier_group=frappe.get_doc({"doctype":"Supplier Group","supplier_group_name":"CI Budget Suppliers",
                "parent_supplier_group":supplier_root,"is_group":0}).insert().name
        supplier=frappe.get_doc({"doctype":"Supplier","supplier_name":"CI Budget Supplier",
            "supplier_type":"Company","supplier_group":supplier_group}).insert().name
        po=frappe.get_doc({"doctype":"Purchase Order","company":company,"supplier":supplier,
            "transaction_date":today(),"schedule_date":today(),"currency":currency,
            "items":[{"item_code":item,"warehouse":warehouse,"qty":10,"rate":5,"schedule_date":today(),
                      "uom":"Nos","conversion_factor":1,"project":project.name,"budget_line":leaves[0],
                      "cost_center":center}]}).insert()
        po.submit()
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],50)
        pr=make_purchase_receipt(po.name)
        pr.items[0].qty=4
        pr.items[0].received_qty=4
        pr.items[0].budget_line=leaves[0]
        pr.items[0].project=project.name
        pr.insert().submit()
        receipt_events=frappe.get_all("Commitment Entry", filters={
            "reference_doctype":"Purchase Receipt", "reference_name":pr.name,
            "stage":"Received", "source_row":pr.items[0].name},
            fields=["source_parent_doctype","source_parent_name","source_parent_row"])
        self.assertEqual(len(receipt_events),1)
        self.assertEqual((receipt_events[0].source_parent_doctype,receipt_events[0].source_parent_name,
                          receipt_events[0].source_parent_row),("Purchase Order",po.name,po.items[0].name))
        receipt_gl=frappe.get_all("GL Entry",filters={"voucher_type":"Purchase Receipt",
            "voucher_no":pr.name,"budget_line":leaves[0],"docstatus":1,"is_cancelled":0},
            fields=["voucher_detail_no","account","debit","credit"])
        self.assertTrue(any(r.voucher_detail_no==pr.items[0].name and r.debit>0 for r in receipt_gl),receipt_gl)
        pos=get_budget_position(leaves[0])
        self.assertEqual(pos["posted_actual"],20)
        self.assertEqual(pos["receipt_gl_coverage"],20)
        self.assertEqual(pos["open_commitment"],30)
        pi=make_purchase_invoice(pr.name)
        pi.items[0].qty=2
        pi.items[0].budget_line=leaves[0]
        pi.items[0].project=project.name
        pi.due_date=today()
        pi.insert().submit()
        # Real submitted native invoice: source validation/cap against actual DB,
        # without creating a second expense or fabricating GL entries.
        from qorg.qorg.employee_mobility.fleet_finance import validate_fuel_references
        evidence=frappe._dict(payment_method="Purchase Invoice",purchase_invoice=pi.name,
            supplier=pi.supplier,currency=pi.currency,exchange_rate=pi.conversion_rate,
            base_amount=pi.base_grand_total)
        probe=frappe._dict(name="CI-FLEET-INVOICE-PROBE",company=company,fuel_entries=[evidence])
        validate_fuel_references(probe,currency)
        evidence.base_amount=pi.base_grand_total+1
        with self.assertRaises(frappe.ValidationError):
            validate_fuel_references(probe,currency)
        pos=get_budget_position(leaves[0])
        self.assertEqual(pos["posted_actual"],20)
        self.assertEqual(pos["open_commitment"],30)
        # Settlement of the supplier's posted invoice must not consume the
        # budget a second time. Pay half, then reverse the native Payment Entry.
        from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
        payment = get_payment_entry("Purchase Invoice", pi.name, bank_account=bank)
        payment.paid_amount = 5
        payment.received_amount = 5
        payment.references[0].allocated_amount = 5
        payment.insert().submit()
        self.assertEqual(float(pi.reload().outstanding_amount), 5)
        paid_position = get_budget_position(leaves[0])
        self.assertEqual(paid_position["posted_actual"], 20)
        self.assertEqual(paid_position["open_commitment"], 30)
        payment.cancel()
        self.assertEqual(float(pi.reload().outstanding_amount), 10)
        self.assertEqual(get_budget_position(leaves[0])["posted_actual"], 20)
        pi.cancel()
        history = frappe.get_all("Commitment Entry", filters={"reference_doctype":"Purchase Invoice",
            "reference_name":pi.name}, fields=["parent", "event_key", "reverses_event_key", "adjustment_type"])
        original = {r.event_key for r in history if r.adjustment_type != "Cancellation"}
        reversed_keys = [r.reverses_event_key for r in history if r.adjustment_type == "Cancellation"]
        self.assertTrue(original)
        self.assertTrue(original.issubset(reversed_keys))
        self.assertEqual(len(reversed_keys), len(set(reversed_keys)))
        ledger = frappe.get_doc("Commitment Ledger", history[0].parent)
        ledger.save()
        ledger.append("entries", {"reference_doctype":"Purchase Invoice", "reference_name":pi.name,
            "amount":1, "direction":"Increase", "stage":"Invoiced", "posting_date":today(), "event_key":"CI-INVALID"})
        with self.assertRaises(frappe.CancelledLinkError):
            ledger.save()
        pr.reload()
        pr.cancel()
        pos=get_budget_position(leaves[0])
        self.assertEqual(pos["posted_actual"],0)
        self.assertEqual(pos["receipt_gl_coverage"],0)
        self.assertEqual(pos["open_commitment"],50)
        po.reload()
        po.cancel()
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],0)
        # Separate standard purchase request -> partial order, and reverse.
        # 12 x 5 = 60 reserved; ordering only ten units may replace 50 of
        # that reservation, never add another 50.
        mr = frappe.get_doc({
            "doctype":"Material Request", "company":company,
            "material_request_type":"Purchase", "transaction_date":today(),
            "schedule_date":today(),
            "items":[{"item_code":item,"warehouse":warehouse,"qty":12,
                      "schedule_date":today(),"uom":"Nos","stock_uom":"Nos",
                      "conversion_factor":1,"project":project.name,"budget_line":leaves[0],
                      "custom_estimated_unit_cost":5,"custom_estimated_amount":60,"rate":5}]
        }).insert().submit()
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],60)
        from_mr = frappe.get_doc({
            "doctype":"Purchase Order","company":company,"supplier":supplier,
            "transaction_date":today(),"schedule_date":today(),"currency":currency,
            "items":[{"item_code":item,"warehouse":warehouse,"qty":10,"rate":5,
                      "schedule_date":today(),"uom":"Nos","conversion_factor":1,
                      "material_request":mr.name,"material_request_item":mr.items[0].name,
                      "project":project.name,"budget_line":leaves[0],"cost_center":center}]
        }).insert().submit()
        pos = get_budget_position(leaves[0])
        self.assertEqual(pos["open_commitment"],60)
        self.assertEqual(pos["posted_actual"],0)
        self.assertEqual(pos["available_after_expected"],40)
        # The prior order has the same project and budget line but no link to
        # this request. Its receipt/invoice must not appear in this journey.
        from qorg.qorg.experience.generic_journeys import get_document_journey_payload
        def purchasing_journey(doctype, name):
            payload = get_document_journey_payload(doctype, name)
            return next(j for j in payload["journeys"] if j["key"] == "procure_to_pay")
        request_journey = purchasing_journey("Material Request", mr.name)
        order_journey = purchasing_journey("Purchase Order", from_mr.name)
        self.assertEqual(request_journey["route"]["route_key"], order_journey["route"]["route_key"])
        self.assertEqual(request_journey["viewed_stage"], "request")
        self.assertEqual(order_journey["viewed_stage"], "order")
        for journey in (request_journey, order_journey):
            self.assertEqual({r["name"] for stage in journey["stages"] if stage["key"] == "order"
                              for r in stage["evidence"]}, {from_mr.name})
            self.assertFalse(any(r["name"] in {po.name, pr.name, pi.name} for stage in journey["stages"] for r in stage["evidence"]))
        from_mr.cancel()
        cancelled = purchasing_journey("Material Request", mr.name)
        self.assertEqual(next(stage["state"] for stage in cancelled["stages"] if stage["key"] == "order"), "cancelled")
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],60)
        mr.reload().cancel()
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],0)
        # Mixed-currency request: 6 x 2.5 foreign at 2:1, plus 6 x 5 local.
        # The request must reserve 60 in company currency, not nominal 45.
        foreign = "EUR" if currency != "EUR" else "USD"
        self._ensure_ci_exchange_rates(currency, foreign)
        foreign_item=frappe.get_doc({"doctype":"Item","item_code":"CI-BUDGET-FX-RECEIPT",
            "item_name":"CI Budget Foreign Estimate Item","item_group":frappe.db.get_value("Item",item,"item_group"),
            "stock_uom":"Nos","is_stock_item":1}).insert().name
        mixed_rows = [
            {"item_code":item_code,"warehouse":warehouse,"qty":6,"schedule_date":today(),
             "uom":"Nos","stock_uom":"Nos","conversion_factor":1,"project":project.name,
             "budget_line":leaves[0],"custom_estimate_currency":source,
             "custom_estimated_unit_cost":cost,"rate":5}
            for item_code,source,cost in ((foreign_item,foreign,2.5),(item,currency,5))
        ]
        mixed = frappe.get_doc({"doctype":"Material Request","company":company,
            "material_request_type":"Purchase","transaction_date":today(),
            "schedule_date":today(),"items":mixed_rows}).insert().submit()
        mixed.reload()
        self.assertEqual(float(mixed.custom_estimated_procurement_value),60)
        self.assertEqual([float(row.custom_estimated_amount) for row in mixed.items],[15,30])
        self.assertEqual([float(row.custom_estimate_exchange_rate) for row in mixed.items],[2,1])
        self.assertEqual([float(row.custom_estimated_base_amount) for row in mixed.items],[30,30])
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],60)
        entries = frappe.get_all("Commitment Entry", filters={"reference_doctype":"Material Request",
            "reference_name":mixed.name,"direction":"Increase"},
            fields=["transaction_currency","transaction_amount","base_amount","conversion_rate","company_currency"])
        self.assertEqual(sorted((entry.transaction_currency,float(entry.transaction_amount),
            float(entry.base_amount),float(entry.conversion_rate),entry.company_currency) for entry in entries),
            sorted([(foreign,15,30,2,currency),(currency,30,30,1,currency)]))
        mixed.cancel()
        self.assertEqual(get_budget_position(leaves[0])["open_commitment"],0)
        # A real approved allocation must reserve the same budget exactly once,
        # then disappear from forecast when the generated native journal posts.
        settings.enable_shared_cost_allocation=1
        settings.save()
        source=frappe.get_doc({"doctype":"Journal Entry","company":company,"posting_date":today(),
            "voucher_type":"Journal Entry","accounts":[
                {"account":expense,"debit_in_account_currency":12,"cost_center":center},
                {"account":bank,"credit_in_account_currency":12,"cost_center":center}]}).insert().submit()
        rule=frappe.get_doc({"doctype":"Shared Cost Allocation Rule","rule_name":"CI Shared Cost",
            "company":company,"effective_from":today(),"allocation_category":"Shared Operating Cost",
            "allocation_method":"Fixed Percentage","source_cost_center":center,"require_unassigned_project":0,
            "source_selection_mode":"Selected Vouchers Only","justification":"CI forecast and actual roundtrip",
            "selected_vouchers":[{"voucher_type":"Journal Entry","voucher_no":source.name,"include":1}],
            "targets":[{"project":project.name,"cost_center":center,"budget_line":leaves[1],
                        "allocation_percentage":100,"allow_allocation":1}]}).insert().submit()
        run=frappe.get_doc({"doctype":"Shared Cost Allocation Run","allocation_rule":rule.name,
            "company":company,"period_start":today(),"period_end":today(),"posting_date":today(),
            "run_type":"Regular"}).insert().submit()
        self.assertEqual(run.run_status, "Journal Draft Created")
        from qorg.qorg.finance_period_control.policy_v2 import evaluate
        from qorg.qorg.payroll_workforce_allocation.eligibility import available_budget
        from qorg.qorg.finance_period_control.cross_period import close_period
        pos=get_budget_position(leaves[1])
        self.assertEqual(pos["pending_shared_costs"],12)
        self.assertEqual(pos["available_after_expected"],138)
        self.assertEqual(available_budget(leaves[1],posting_date=today())["available"],138)
        with self.assertRaises(frappe.ValidationError):
            evaluate(company,project.name,leaves[1],today(),139,"Purchase Order")
        with self.assertRaises(frappe.ValidationError):
            close_period(period.name)
        run.reload()
        frappe.get_doc("Journal Entry",run.journal_entry).submit()
        pos=get_budget_position(leaves[1])
        self.assertEqual(pos["pending_shared_costs"],0)
        self.assertEqual(pos["posted_actual"],12)
        self.assertEqual(pos["available_after_expected"],138)
        # Exercise the actual standard report module against posted GL, not
        # just its empty result or the internal budget position calculator.
        budget_report=frappe.get_doc("Report","Project Budget")
        report_filters={"company":[company],"project":[project.name],"view_mode":"Budget Tree",
                        "from_date":today(),"to_date":today()}
        rows=budget_report.execute_module(report_filters)[1]
        self.assertAlmostEqual(next(row["line_actual"] for row in rows if row["budget_line"]==leaves[1]),12)
        from qorg.qorg.shared_cost_allocation.engine import create_draft_reversal_entry
        frappe.get_doc("Journal Entry",create_draft_reversal_entry(run.name,posting_date=today(),reason="CI reversal")).submit()
        pos=get_budget_position(leaves[1])
        self.assertEqual(pos["posted_actual"],0)
        self.assertEqual(pos["pending_shared_costs"],0)
        self.assertEqual(pos["available_after_expected"],150)
        rows=budget_report.execute_module(report_filters)[1]
        self.assertAlmostEqual(next(row["line_actual"] for row in rows if row["budget_line"]==leaves[1]),0)
        # Optional workflow: native state and actual posting status are independent.
        from frappe.model.workflow import apply_workflow
        from qorg.qorg.shared_cost_allocation.engine import delete_draft_allocation_journal
        workflow = frappe.get_doc("Workflow", "Shared Cost Run Approval")
        self.assertEqual(workflow.workflow_state_field, "workflow_state")
        self.assertFalse(workflow.is_active)
        workflow.is_active = 1
        workflow.save()
        frappe.clear_cache(doctype="Shared Cost Allocation Run")
        second = frappe.get_doc({"doctype":"Shared Cost Allocation Run", "allocation_rule":rule.name,
            "company":company, "period_start":today(), "period_end":today(), "posting_date":today(),
            "run_type":"Regular"}).insert()
        self.assertEqual((second.workflow_state,second.run_status),("Draft","Previewed"))
        second = apply_workflow(second.as_dict(), "Preview")
        self.assertEqual((second.workflow_state,second.run_status),("Previewed","Previewed"))
        second = apply_workflow(second.as_dict(), "Submit")
        self.assertEqual((second.docstatus,second.workflow_state,second.run_status),(1,"Approved","Journal Draft Created"))
        delete_draft_allocation_journal(second.name)
        second.reload()
        self.assertEqual((second.workflow_state,second.run_status),("Approved","Approved"))
        second = apply_workflow(second.as_dict(),"Cancel")
        self.assertEqual((second.docstatus,second.workflow_state,second.run_status),(2,"Cancelled","Reversed"))
        workflow.reload()
        workflow.is_active = 0
        workflow.save()
        frappe.clear_cache(doctype="Shared Cost Allocation Run")
        with self.assertRaises(frappe.ValidationError):
            sync(project.name, fiscal.name)
        self.assertFalse(frappe.db.exists("Budget", {"project": project.name}))
        meta = frappe.get_meta("Budget Line")
        for fieldname in ("erpnext_budget", "erpnext_account", "erpnext_sync_status"):
            self.assertTrue(meta.get_field(fieldname).hidden)
        for fieldname in ("recognition_basis", "commitment_amount_basis", "charge_allocation_basis"):
            self.assertFalse(meta.get_field(fieldname).hidden)

    def _ensure_ci_exchange_rates(self, currency, foreign):
        for from_currency, to_currency, rate in ((foreign, currency, 2), (currency, foreign, 0.5)):
            filters = {"date":today(),"from_currency":from_currency,"to_currency":to_currency,
                "for_buying":1,"for_selling":1}
            existing = frappe.db.get_value("Currency Exchange", filters, "name")
            if existing:
                self.assertEqual(frappe.db.get_value("Currency Exchange",existing,"exchange_rate"),rate)
            else:
                frappe.get_doc({"doctype":"Currency Exchange",**filters,"exchange_rate":rate}).insert()

    def test_foreign_employee_advance_payment_return_and_claim_roundtrip(self):
        from hrms.overrides.employee_payment_entry import get_payment_entry_for_employee
        from hrms.hr.doctype.employee_advance.employee_advance import make_return_entry
        from qorg.qorg.employee_mobility.travel_finance import _payment_rows, validate_payment_allocations, payment_capacity
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company",company,"default_currency")
        foreign = "EUR" if currency != "EUR" else "USD"
        self._ensure_ci_exchange_rates(currency,foreign)
        employee = self._active_employee(company)
        center = frappe.db.get_value("Cost Center",{"company":company,"is_group":0},"name")
        def foreign_account(label, account_type=None, root_type=None):
            filters={"company":company,"is_group":0,"account_currency":currency}
            if account_type: filters["account_type"]=account_type
            if root_type: filters["root_type"]=root_type
            parent=frappe.db.get_value("Account",filters,"parent_account")
            self.assertTrue(parent)
            values={"doctype":"Account","account_name":label,"company":company,
                "parent_account":parent,"account_currency":foreign,"is_group":0}
            if account_type: values["account_type"]=account_type
            return frappe.get_doc(values).insert().name
        advance_account=foreign_account("CI Foreign Employee Advance","Receivable")
        foreign_cash=foreign_account("CI Foreign Advance Cash","Cash")
        expense=foreign_account("CI Foreign Advance Expense",root_type="Expense")
        payable=foreign_account("CI Foreign Advance Payable","Payable")
        typ=frappe.get_doc({"doctype":"Expense Claim Type","expense_type":"CI Advance Settlement",
            "accounts":[{"company":company,"default_account":expense}]}).insert().name
        previous={field:frappe.db.get_single_value("HR Settings",field) for field in
                  ("enable_multi_currency_expense_claim","expense_approver_mandatory_in_expense_claim")}
        def restore():
            for field,value in previous.items(): frappe.db.set_single_value("HR Settings",field,value)
            frappe.clear_cache(doctype="HR Settings")
        self.addCleanup(restore)
        frappe.db.set_single_value("HR Settings","enable_multi_currency_expense_claim",1)
        frappe.db.set_single_value("HR Settings","expense_approver_mandatory_in_expense_claim",0)
        frappe.clear_cache(doctype="HR Settings")
        advance=frappe.get_doc({"doctype":"Employee Advance","employee":employee,"company":company,
            "purpose":"CI foreign advance","posting_date":today(),"currency":foreign,
            "advance_account":advance_account,"advance_amount":12}).insert().submit()
        self.assertEqual(payment_capacity(advance),(12,12))
        def pay(amount):
            payment=get_payment_entry_for_employee("Employee Advance",advance.name,bank_account=foreign_cash)
            payment.paid_amount=payment.received_amount=amount
            payment.references[0].allocated_amount=amount
            payment.source_exchange_rate=payment.target_exchange_rate=2
            payment.set_amounts()
            return payment.insert().submit()
        first=pay(7)
        advance.reload()
        self.assertEqual((advance.paid_amount,advance.base_paid_amount,advance.status),(7,14,"Partially Paid"))
        self.assertEqual(payment_capacity(advance),(12,5))
        second=pay(5)
        advance.reload()
        self.assertEqual((advance.paid_amount,advance.base_paid_amount,advance.status),(12,24,"Paid"))
        returned=frappe.get_doc(make_return_entry(employee,company,advance.name,2,advance_account,foreign,
            bank_account=foreign_cash))
        for row in returned.accounts: row.exchange_rate=2
        returned.insert().submit()
        advance.reload()
        self.assertEqual(advance.return_amount,2)
        claim=frappe.get_doc({"doctype":"Expense Claim","company":company,"employee":employee,
            "currency":foreign,"exchange_rate":2,"payable_account":payable,"posting_date":today(),
            "approval_status":"Approved","cost_center":center,
            "expenses":[{"expense_date":today(),"expense_type":typ,"default_account":expense,
                "amount":10,"sanctioned_amount":10,"cost_center":center}]})
        rows=_payment_rows(claim,advance.name)
        self.assertEqual(len(rows),2)
        self.assertEqual(sum(row.return_amount for row in rows),2)
        for row in rows:
            amount=row.unclaimed_amount-row.return_amount
            if amount>0:
                values=row.as_dict()
                values.pop("name",None)
                values["allocated_amount"]=amount
                claim.append("advances",values)
        validate_payment_allocations(claim)
        claim.insert().submit()
        advance.reload()
        self.assertEqual((advance.claimed_amount,advance.return_amount,advance.status),(10,2,"Partly Claimed and Returned"))
        self.assertEqual((claim.grand_total,claim.status),(0,"Paid"))
        claim.cancel()
        advance.reload()
        self.assertEqual(advance.claimed_amount,0)
        returned.cancel()
        advance.reload()
        self.assertEqual(advance.return_amount,0)
        second.cancel()
        first.reload().cancel()
        advance.reload()
        self.assertEqual((advance.paid_amount,advance.base_paid_amount,advance.status),(0,0,"Unpaid"))
        advance.cancel()

    def test_foreign_employee_claim_budget_partial_settlement_roundtrip(self):
        from qorg.qorg.finance_period_control.budget_position import get_budget_position
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company",company,"default_currency")
        manager = self._active_employee(company)
        fiscal = frappe.db.get_value("Fiscal Year",{"year_start_date":["<=",today()],
            "year_end_date":[">=",today()]},["name","year_start_date","year_end_date"],as_dict=True)
        project = frappe.get_doc({"doctype":"Project","project_name":"CI Foreign Claim Budget",
            "company":company,"custom_project_manager":manager,"custom_project_currency":currency,
            "qorg_budget_control_policy":"Disabled"}).insert()
        period = frappe.get_doc({"doctype":"Budget Period","period_code":"CI-CLAIM-BUDGET-PERIOD",
            "period_name":"CI Claim Budget Period","company":company,"fiscal_year":fiscal.name,
            "from_date":fiscal.year_start_date,"to_date":fiscal.year_end_date,"status":"Draft"}).insert()
        root = frappe.db.get_value("Budget Line",{"project":project.name,"is_group":1,
            "parent_budget_line":["is","not set"]},"name")
        if not root:
            root=frappe.get_doc({"doctype":"Budget Line","project":project.name,"name1":"Claim Root",
                "currency":currency,"is_group":1,"status":"Draft"}).insert().name
        line=frappe.get_doc({"doctype":"Budget Line","project":project.name,"name1":"Claim Expense",
            "parent_budget_line":root,"is_group":0,"currency":currency,"status":"Approved",
            "recognition_basis":"Expense Only","period_allocations":[{"budget_period":period.name,
            "allocated_amount":100}]}).insert()
        expense=frappe.db.get_value("Account",{"company":company,"is_group":0,"root_type":"Expense",
            "account_currency":currency,"account_type":["not in",["Tax","Depreciation","Round Off"]]},"name")
        bank=frappe.db.get_value("Account",{"company":company,"is_group":0,"account_type":"Cash","account_currency":currency},"name")
        center=frappe.db.get_value("Cost Center",{"company":company,"is_group":0},"name")
        self.assertTrue(expense and bank and center)
        # Foreign-currency native HRMS claim; actual GL replaces the draft
        # estimate and settlement does not consume the budget a second time.
        foreign = "EUR" if currency != "EUR" else "USD"
        setting_fields = ("enable_multi_currency_expense_claim", "expense_approver_mandatory_in_expense_claim")
        previous_settings = {field: frappe.db.get_single_value("HR Settings", field) for field in setting_fields}
        def restore_hr_settings():
            for field, value in previous_settings.items():
                frappe.db.set_single_value("HR Settings", field, value)
            frappe.clear_cache(doctype="HR Settings")
        self.addCleanup(restore_hr_settings)
        frappe.db.set_single_value("HR Settings","enable_multi_currency_expense_claim",1)
        frappe.db.set_single_value("HR Settings","expense_approver_mandatory_in_expense_claim",0)
        frappe.clear_cache(doctype="HR Settings")
        payable_base = frappe.db.get_value("Account",{"company":company,"is_group":0,"account_type":"Payable"},
            "parent_account")
        expense_parent = frappe.db.get_value("Account",expense,"parent_account")
        claim_expense = frappe.get_doc({"doctype":"Account","account_name":"CI Foreign Claim Expense",
            "company":company,"parent_account":expense_parent,"account_currency":foreign,"is_group":0}).insert().name
        claim_payable = frappe.get_doc({"doctype":"Account","account_name":"CI Foreign Claim Payable",
            "company":company,"parent_account":payable_base,"account_currency":foreign,
            "account_type":"Payable","is_group":0}).insert().name
        expense_type = frappe.get_doc({"doctype":"Expense Claim Type","expense_type":"CI Foreign Claim",
            "accounts":[{"company":company,"default_account":claim_expense}]}).insert().name
        claim = frappe.get_doc({"doctype":"Expense Claim","company":company,"employee":manager,
            "currency":foreign,"exchange_rate":2,"payable_account":claim_payable,"posting_date":today(),
            "approval_status":"Draft","project":project.name,"cost_center":center,
            "expenses":[{"expense_date":today(),"expense_type":expense_type,"default_account":claim_expense,
                "amount":10,"sanctioned_amount":8,"project":project.name,"budget_line":line.name,
                "cost_center":center}]}).insert()
        pos=get_budget_position(line.name)
        self.assertEqual((pos["pending_expense_claims"],pos["posted_actual"]),(20,0))
        from frappe.utils import add_days
        from qorg.qorg.finance_period_control.budget_position import pending_document_estimates
        self.assertEqual(pending_document_estimates(company,{line.name},currency,today(),today()),20)
        yesterday=add_days(today(),-1)
        self.assertEqual(pending_document_estimates(company,{line.name},currency,yesterday,yesterday),0)
        claim.approval_status="Approved"
        claim.save()
        self.assertEqual(get_budget_position(line.name)["pending_expense_claims"],16)
        claim.submit()
        pos=get_budget_position(line.name)
        self.assertEqual((pos["pending_expense_claims"],pos["posted_actual"]),(0,16))
        # Use the native HRMS Payment Entry flow (the native JV validator
        # currently compares base debit to foreign outstanding, see CI evidence).
        # Supply dated exchange rates, without relying on an external rate service.
        from hrms.overrides.employee_payment_entry import get_payment_entry_for_employee
        from hrms.hr.doctype.expense_claim.expense_claim import get_outstanding_amount_for_claim
        self._ensure_ci_exchange_rates(currency,foreign)
        def settle(amount):
            outstanding = get_outstanding_amount_for_claim(claim.name)
            payment = get_payment_entry_for_employee("Expense Claim", claim.name,
                bank_account=bank, bank_amount=outstanding*2)
            self.assertEqual(payment.references[0].outstanding_amount, outstanding)
            # As in Desk, reduce the proposed payment and allocation together.
            payment.paid_amount = amount*2
            payment.received_amount = amount
            payment.source_exchange_rate = 1
            payment.target_exchange_rate = 2
            payment.references[0].allocated_amount = amount
            payment.set_amounts()
            return payment.insert().submit()
        first_payment=settle(3)
        claim.reload()
        self.assertEqual((claim.total_amount_reimbursed,claim.status),(3,"Partially Paid"))
        self.assertEqual(get_budget_position(line.name)["posted_actual"],16)
        self.assertEqual(get_outstanding_amount_for_claim(claim.name),5)
        from qorg.qorg.employee_mobility.travel_finance import payment_capacity, validate_payment_amount
        self.assertEqual(payment_capacity(claim),(8,5))
        with self.assertRaises(frappe.ValidationError):
            validate_payment_amount(6,5,2)
        last_payment=settle(5)
        claim.reload()
        self.assertEqual((claim.total_amount_reimbursed,claim.status),(8,"Paid"))
        self.assertEqual(get_outstanding_amount_for_claim(claim.name),0)
        self.assertEqual(get_budget_position(line.name)["posted_actual"],16)
        last_payment.cancel()
        first_payment.reload().cancel()
        claim.reload()
        self.assertEqual((claim.total_amount_reimbursed,claim.status),(0,"Unpaid"))
        claim.cancel()
        pos=get_budget_position(line.name)
        self.assertEqual((pos["posted_actual"],pos["pending_expense_claims"],pos["available_after_expected"]),(0,0,100))

    def _active_employee(self, company):
        manager = frappe.db.get_value("Employee", {"company": company, "status": "Active"}, "name")
        if not manager:
            gender = frappe.db.get_value("Gender", {}, "name")
            if not gender:
                gender = frappe.get_doc({"doctype": "Gender", "gender": "Not Specified"}).insert().name
            manager = frappe.get_doc({
                "doctype": "Employee", "first_name": "CI Budget Manager", "company": company,
                "gender": gender, "date_of_birth": "1985-01-01",
                "date_of_joining": "2020-01-01", "status": "Active",
            }).insert().name
        return manager

    def test_travel_settlement_native_queries(self):
        from qorg.qorg.employee_mobility.travel_finance import settlement_values
        request = frappe._dict(name="CI-NO-TRAVEL-" + frappe.generate_hash(length=10),
            company=self._prepare_stock_company(), employee="CI-NOBODY", qorg_returned=1,
            costings=[], qorg_funding=[])
        self.assertEqual(settlement_values(request)["qorg_settlement_status"], "Settled")

    def test_travel_report_native_draft_cancel_amend_and_replacement(self):
        from frappe.utils import add_to_date
        from qorg.qorg.employee_mobility import travel_api
        import time
        company = self._prepare_stock_company()
        employee = self._active_employee(company)
        currency = frappe.db.get_value("Company", company, "default_currency")
        settings_name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
        settings = frappe.get_doc("Company Feature Settings", settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.update({"company": company, "enabled": 1, "enable_travel_management": 1})
        settings.save()
        for dt in ("Travel Request", "Travel Report"):
            for wf in frappe.get_all("Workflow", filters={"document_type": dt, "is_active": 1}, pluck="name"):
                frappe.db.set_value("Workflow", wf, "is_active", 0)
            frappe.clear_cache(doctype=dt)
        purpose = frappe.get_doc({"doctype":"Purpose of Travel", "purpose_of_travel":"CI Report Lifecycle"}).insert().name
        expense = frappe.get_doc({"doctype":"Expense Claim Type","expense_type":"CI No Cost Travel"}).insert().name
        request = frappe.get_doc({"doctype":"Travel Request","company":company,"employee":employee,
            "travel_type":"Domestic","purpose_of_travel":purpose,
            "itinerary":[{"travel_from":"CI A","travel_to":"CI B",
                "departure_date":add_to_date(now_datetime(),minutes=-5,as_datetime=True),
                "arrival_date":add_to_date(now_datetime(),hours=1,as_datetime=True)}],
            "costings":[{"expense_type":expense,"qorg_method":"No Cost","qorg_currency":currency,
                "qorg_exchange_rate":1,"qorg_zero_reason":"Synthetic no-cost travel"}]}).insert().submit()
        travel_api.mark_departed(request.name)
        time.sleep(1.1)
        travel_api.mark_returned(request.name)
        self.assertEqual(frappe.db.get_value("Travel Request",request.name,"qorg_settlement_status"),"Settled")
        report = frappe.get_doc("Travel Report", travel_api.make_report(request.name))
        self.assertEqual(report.docstatus, 0)
        self.assertEqual(travel_api.make_report(request.name), report.name)
        self.assertEqual(frappe.db.get_value("Travel Request",request.name,"qorg_travel_report"),report.name)
        self._assert_linked_journey("travel_and_settlement", request, report)
        from qorg.qorg.experience.generic_journeys import get_document_journey_payload
        for source in (request,report):
            journey = next(j for j in get_document_journey_payload(source.doctype,source.name)["journeys"]
                           if j["key"]=="travel_and_settlement")
            self.assertEqual(journey["route"]["route_key"],"no_cost_travel")
            self.assertEqual([stage["key"] for stage in journey["stages"]],["request","report"])
        # An independently configured route must use its saved root condition,
        # optional stage, and graph rather than the shipped travel-stage policy.
        custom = frappe.get_doc({"doctype":"Document Journey","label":"CI Configured Travel Route",
            "reference_document_type":"Travel Request","journey_type":"Custom","company":company,
            "enabled":1,"is_default":0,"definition_source":"Customer","auto_build_transitions":0,
            "reconnect_policy":"Nearest Available","applicability_mode":"All",
            "applicability_rules":[{"source_field":"qorg_vehicle_required","operator":"Equals","expected_value":"0"}],
            "stages":[{"stage_key":"begin","document_type":"Travel Request","label":"Begin","enabled":1,"required_stage":1},
                      {"stage_key":"transport","document_type":"Vehicle Request","label":"Transport","enabled":1,
                       "required_stage":0,"condition":"doc.qorg_vehicle_required == 1"},
                      {"stage_key":"finish","document_type":"Travel Report","label":"Finish","enabled":1,"required_stage":1}],
            "transitions":[{"from_stage":"begin","to_stage":"transport","transition_type":"Next","enabled":1},
                           {"from_stage":"transport","to_stage":"finish","transition_type":"Next","enabled":1}]}).insert()
        for source in (request,report):
            journey = next(j for j in get_document_journey_payload(source.doctype,source.name)["journeys"] if j["key"]==custom.journey_key)
            self.assertEqual(journey["definition_name"],custom.name)
            self.assertEqual(journey["applicability_status"],"applicable")
            self.assertEqual([stage["key"] for stage in journey["stages"]],["begin","finish"])
            self.assertEqual([(edge["from_stage"],edge["to_stage"]) for edge in journey["transitions"]],[("begin","finish")])
        self._assert_linked_journey(custom.journey_key,request,report)
        custom.enabled=0
        custom.save()
        for source in (request,report):
            self.assertNotIn(custom.journey_key,[j["key"] for j in get_document_journey_payload(source.doctype,source.name)["journeys"]])

        with self.assertRaises(frappe.ValidationError):
            frappe.copy_doc(report).insert()
        with self.assertRaises(frappe.ValidationError):
            report.submit()
        report.reload()
        report.executive_summary="<p>Completed synthetic field visit.</p>"
        report.save().submit()
        report.cancel()
        self.assertFalse(frappe.db.get_value("Travel Request",request.name,"qorg_travel_report"))
        amended = frappe.copy_doc(report)
        amended.docstatus=0
        amended.amended_from=report.name
        amended.insert().submit()
        self.assertEqual(frappe.db.get_value("Travel Request",request.name,"qorg_travel_report"),amended.name)
        amended.cancel()
        discarded=frappe.get_doc("Travel Report",travel_api.make_report(request.name))
        discarded.discard()
        self.assertFalse(frappe.db.get_value("Travel Request",request.name,"qorg_travel_report"))
        draft=frappe.get_doc("Travel Report",travel_api.make_report(request.name))
        frappe.delete_doc("Travel Report",draft.name)
        self.assertFalse(frappe.db.get_value("Travel Request",request.name,"qorg_travel_report"))
        self.assertEqual(frappe.db.get_value("Travel Report",report.name,"docstatus"),2)

    def test_native_employee_promotion_history_and_reverse_order(self):
        import json
        from frappe.utils import add_days

        company=self._prepare_stock_company()
        gender=frappe.db.get_value("Gender",{},"name")
        if not gender:
            gender=frappe.get_doc({"doctype":"Gender","gender":"Not Specified"}).insert().name
        designations=[frappe.get_doc({"doctype":"Designation","designation_name":"CI Movement "+label}).insert().name
                      for label in ("Original","First","Second")]
        employee=frappe.get_doc({"doctype":"Employee","first_name":"CI Movement Employee","company":company,
            "gender":gender,"date_of_birth":"1985-01-01","date_of_joining":"2020-01-01",
            "status":"Active","designation":designations[0]}).insert()

        def promotion(date,current,new,label="Designation"):
            return frappe.get_doc({"doctype":"Employee Promotion","employee":employee.name,"company":company,
                "promotion_date":date,"qorg_movement_reason":"CI approved promotion",
                "promotion_details":[{"property":label,"fieldname":"designation",
                    "current":current,"new":new}]})

        first=promotion(add_days(today(),-2),designations[0],designations[1]).insert().submit()
        self.assertEqual(employee.reload().designation,designations[1])
        self.assertEqual(json.loads(first.reload().qorg_previous_values)["designation"],designations[0])
        self.assertEqual(json.loads(first.qorg_new_values),{"designation":designations[1]})
        with self.assertRaises(frappe.ValidationError):
            promotion(add_days(today(),-2),designations[1],designations[2],"Translated label").insert()
        second=promotion(add_days(today(),-1),designations[1],designations[2]).insert().submit()
        self.assertEqual(employee.reload().designation,designations[2])
        with self.assertRaises(frappe.ValidationError):
            first.cancel()
        first.reload()
        second.cancel()
        self.assertEqual(employee.reload().designation,designations[1])
        first.cancel()
        self.assertEqual(employee.reload().designation,designations[0])

    def test_training_result_follow_up_roundtrip(self):
        from qorg.qorg.employee_lifecycle.training import generate_follow_ups
        employee = self._active_employee(self._prepare_stock_company())
        event = frappe.get_doc({
            "doctype": "Training Event", "event_name": "CI Workshop", "type": "Workshop",
            "location": "CI", "introduction": "CI training", "event_status": "Scheduled",
            "start_time": today()+" 09:00:00", "end_time": today()+" 11:00:00",
            "qorg_follow_up_required": 1, "qorg_follow_up_days": 7, "qorg_follow_up_user": "Administrator",
            "employees": [{"employee": employee, "attendance": "Present", "status": "Open"}],
        }).insert().submit()
        with self.assertRaises(frappe.ValidationError):
            generate_follow_ups(event.name)
        result = frappe.get_doc({"doctype": "Training Result", "training_event": event.name,
            "employees": [{"employee": employee}]}).insert().submit()
        first = generate_follow_ups(event.name)
        names = first["created"] + first["existing"]
        self.assertEqual(len(names), 1)
        self.assertEqual(generate_follow_ups(event.name), {"created": [], "existing": names})
        follow = frappe.get_doc("Training Follow-up", names[0])
        self.assertEqual((follow.training_result, follow.employee), (result.name, employee))
        self._assert_linked_journey("training_lifecycle", event, result, follow)


    def test_foreign_service_allowance_journal_roundtrip(self):
        from qorg.qorg.doctype.service_allowance_accrual.service_allowance_accrual import create_draft_journal_entry
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        foreign = "EUR" if currency != "EUR" else "USD"
        expense = frappe.db.get_value("Account", {"company": company, "root_type": "Expense",
            "is_group": 0, "account_currency": currency, "account_type": ["not in", ["Tax", "Depreciation", "Round Off"]]}, "name")
        liability = frappe.db.get_value("Account", {"company": company, "root_type": "Liability",
            "is_group": 0, "account_currency": currency, "account_type": ["not in", ["Payable", "Receivable", "Tax"]]}, "name")
        center = frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
        self.assertTrue(expense and liability and center)
        person = frappe.get_doc({"doctype": "External Person", "full_name": "CI Service Payee",
            "primary_email": "ci-service@example.invalid", "privacy_consent": 1}).insert()
        typ = frappe.get_doc({"doctype": "Service and Allowance Type", "type_name": "CI Service Accrual",
            "require_project": 0, "allow_shared_pool": 1}).insert()
        accrual = frappe.get_doc({"doctype": "Service Allowance Accrual", "company": company,
            "accrual_type": typ.name, "posting_date": today(), "period_start": today(), "period_end": today(),
            "currency": foreign, "exchange_rate": 2,
            "lines": [{"beneficiary_type": "External Person", "external_person": person.name,
                "quantity": 2, "rate": 50, "deduction": 10, "expense_account": expense,
                "payable_account": liability, "cost_center": center, "allocation_treatment": "Shared Pool", "include": 1}]}).insert().submit()
        self.assertEqual(accrual.total_net_payable, 90)
        self.assertEqual(accrual.lines[0].base_amount, 180)
        journal_name = create_draft_journal_entry(accrual.name)
        self.assertEqual(create_draft_journal_entry(accrual.name), journal_name)
        journal = frappe.get_doc("Journal Entry", journal_name)
        journal.submit()
        self.assertEqual(frappe.db.get_value("Service Allowance Accrual", accrual.name, "operational_status"), "Posted")
        gl = frappe.get_all("GL Entry", filters={"voucher_type": "Journal Entry", "voucher_no": journal.name,
            "account": expense, "is_cancelled": 0}, pluck="debit")
        self.assertEqual(sum(gl), 180)
        accrual.reload()
        with self.assertRaises(frappe.ValidationError):
            accrual.cancel()
        journal.reload()
        journal.cancel()
        accrual.reload()
        self.assertEqual(accrual.operational_status, "Approved")
        self.assertFalse(accrual.journal_entry)
        accrual.cancel()
        self.assertEqual(accrual.operational_status, "Reversed")

    def test_native_exit_interview_decision_roundtrip(self):
        from qorg.qorg.employee_lifecycle.separation_clearance.services import _linked_pending
        company = self._prepare_stock_company()
        employee = self._active_employee(company)
        frappe.db.set_value("Employee", employee, "relieving_date", today())
        interview=frappe.get_doc({"doctype":"Exit Interview","employee":employee,"company":company,
            "relieving_date":today(),"date":today(),"status":"Completed","employee_status":"Employee Retained"}).insert().submit()
        args=("Exit Interview",employee,interview.name,True,{"Completed"},True,today())
        self.assertEqual(_linked_pending(*args),(interview.name,True))
        interview.cancel()
        self.assertEqual(_linked_pending(*args),(interview.name,True))
        final=frappe.get_doc({"doctype":"Exit Interview","employee":employee,"company":company,
            "relieving_date":today(),"date":today(),"status":"Completed","employee_status":"Exit Confirmed"}).insert().submit()
        self.assertEqual(_linked_pending("Exit Interview",employee,final.name,True,{"Completed"},True,today()),(None,False))

    def test_shared_cost_workflow_templates_are_optional(self):
        for name, doctype in (("Shared Cost Rule Approval", "Shared Cost Allocation Rule"),
                              ("Shared Cost Run Approval", "Shared Cost Allocation Run")):
            workflow = frappe.get_doc("Workflow", name)
            self.assertEqual(workflow.workflow_state_field, "workflow_state")
            self.assertFalse(workflow.is_active)
            self.assertTrue(frappe.get_meta(doctype).has_field("workflow_state"))


    def test_funding_workflow_intake_repair_preserves_approval(self):
        from frappe.model.workflow import has_approval_access
        from qorg.qorg.patches.v6_16.repair_workflow_intake_transitions import repair_funding_agreement
        name = "Funding Agreement Approval"
        template = frappe.get_doc("Workflow", name)
        initial_active = template.is_active
        review = next(row for row in template.transitions if row.action == "Submit for Review")
        approve = next(row for row in template.transitions if row.action == "Activate")
        self.assertEqual(int(review.allow_self_approval), 1)
        self.assertEqual(int(approve.allow_self_approval), 0)
        # Reproduce the old provisioned value, then test the real migration.
        review.allow_self_approval = 0
        template.save()
        self.assertTrue(repair_funding_agreement())
        template.reload()
        review = next(row for row in template.transitions if row.action == "Submit for Review")
        approve = next(row for row in template.transitions if row.action == "Activate")
        owner = "ci-workflow-owner@example.com"
        doc = frappe._dict(owner=owner)
        self.assertTrue(has_approval_access(owner, doc, review))
        self.assertFalse(has_approval_access(owner, doc, approve))
        self.assertTrue(has_approval_access("ci-other-approver@example.com", doc, approve))
        self.assertEqual(template.is_active, initial_active)
        self.assertEqual(review.allowed, "Projects Manager")
        self.assertEqual(approve.allowed, "Accounts Manager")
        self.assertFalse(repair_funding_agreement())

    def test_funding_agreement_native_lifecycle_roundtrip(self):
        from qorg.qorg.finance_budget_grants.workflows import provision_workflow
        from qorg.qorg.doctype.funding_agreement.funding_agreement import transition_status
        from qorg.qorg.project_management.grant_settings import validate_funding_agreement
        from frappe.utils import add_days
        name = "Funding Agreement Approval"
        template = frappe.get_doc("Workflow", name)
        self.assertFalse(template.is_active)
        self.assertFalse(frappe.db.exists("Workflow", {"name":"Cancelled","document_type":"Funding Agreement"}))
        before = template.as_dict()
        provision_workflow()
        self.assertEqual(frappe.get_doc("Workflow", name).as_dict(), before)
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        project = frappe.get_doc({
            "doctype": "Project", "project_name": "CI Funding Native Lifecycle", "company": company,
            "custom_project_manager": self._active_employee(company), "custom_project_currency": currency,
            "qorg_budget_control_policy": "Disabled",
        }).insert()
        donor_type = frappe.db.get_value("Donor Type", {}, "name")
        if not donor_type:
            donor_type = frappe.get_doc({"doctype":"Donor Type", "donor_type":"CI Donor Type"}).insert().name
        donor = frappe.get_doc({"doctype": "Donor", "donor_name": "CI Funding Native Donor",
                                "donor_type": donor_type, "email":"ci-grant@example.com"}).insert()
        values = {
            "doctype":"Funding Agreement", "agreement_title":"CI Grant", "company":company,
            "project":project.name, "donor":donor.name, "agreement_reference":"CI-GRANT-REFERENCE",
            "agreement_currency":currency, "agreement_amount":100, "start_date":today(),
            "end_date":add_days(today(),30), "eligibility_start_date":add_days(today(),2),
            "eligibility_end_date":add_days(today(),20),
        }
        agreement = frappe.get_doc(values).insert()
        self.assertEqual(agreement.status, "Draft")
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc(values).insert()
        agreement.submit()
        self.assertEqual(agreement.status, "Active")
        self._assert_linked_journey("grant_lifecycle", agreement, project)
        eligible_date=add_days(today(),3)
        self.assertEqual(validate_funding_agreement(agreement.name,company,project.name,eligible_date,
            new_commitment=True,enforce_eligibility=True).name,agreement.name)
        with self.assertRaises(frappe.ValidationError):
            validate_funding_agreement(agreement.name,company,project.name,today(),
                new_commitment=True,enforce_eligibility=True)
        self.assertEqual(transition_status(agreement.name, "Suspended"), "Suspended")
        with self.assertRaises(frappe.ValidationError):
            validate_funding_agreement(agreement.name,company,project.name,eligible_date,new_commitment=True)
        self.assertEqual(transition_status(agreement.name, "Active"), "Active")
        with self.assertRaises(frappe.ValidationError):
            transition_status(agreement.name, "Closed")
        self.assertEqual(transition_status(agreement.name, "Closing"), "Closing")
        self.assertEqual(transition_status(agreement.name, "Active"), "Active")
        agreement.reload().cancel()
        self.assertEqual(agreement.reload().status, "Cancelled")
        amended = frappe.copy_doc(agreement)
        amended.docstatus = 0
        amended.amended_from = agreement.name
        # Native Amend can copy no_copy child rows. Exercise that path
        # explicitly, and verify the original audit is not mutated.
        old_audit = [row.name for row in agreement.exchange_rate_audit]
        self.assertTrue(old_audit)
        amended.insert()
        self.assertTrue(amended.exchange_rate_audit)
        self.assertTrue(all(row.reference_name == amended.name for row in amended.exchange_rate_audit))
        self.assertEqual([row.name for row in agreement.reload().exchange_rate_audit], old_audit)
        self.assertEqual(amended.status, "Draft")
        self.assertFalse(amended.exchange_rate_locked)
        self.assertEqual(amended.agreement_reference, agreement.agreement_reference)
        amended.submit()
        transition_status(amended.name, "Closing")
        transition_status(amended.name, "Closed")
        self.assertEqual(amended.reload().status, "Closed")
        self.assertTrue(amended.closeout_completed)
        self.assertEqual(agreement.reload().docstatus, 2)


    def test_project_funding_reporting_currency_sync(self):
        from frappe.utils import add_days
        company=self._prepare_stock_company()
        base=frappe.db.get_value("Company",company,"default_currency")
        foreign="EUR" if base!="EUR" else "USD"
        self._ensure_ci_exchange_rates(base,foreign)
        donor_type=frappe.db.get_value("Donor Type",{},"name")
        if not donor_type:
            donor_type=frappe.get_doc({"doctype":"Donor Type","donor_type":"CI Reporting Donor Type"}).insert().name
        donor=frappe.get_doc({"doctype":"Donor","donor_name":"CI Reporting Donor","donor_type":donor_type,
                              "email":"ci-reporting@example.com"}).insert().name
        project=frappe.get_doc({"doctype":"Project","project_name":"CI Grant Reporting Currency",
            "company":company,"custom_project_manager":self._active_employee(company),
            "custom_project_currency":foreign,"qorg_budget_control_policy":"Disabled",
            "custom_funding_sources":[{"donor":donor,"funding_status":"Potential",
                "donor_currency":base,"exchange_rate":1}]}).insert()
        agreement=frappe.get_doc({"doctype":"Funding Agreement","agreement_title":"CI Reporting Grant",
            "company":company,"project":project.name,"donor":donor,
            "agreement_reference":"CI-GRANT-REPORTING-CURRENCY","agreement_currency":base,
            "agreement_amount":100,"start_date":today(),"end_date":add_days(today(),30),
            "eligibility_start_date":today(),"eligibility_end_date":add_days(today(),30)}).insert().submit()
        project.reload()
        row=project.custom_funding_sources[0]
        self.assertEqual(row.funding_agreement,agreement.name)
        self.assertEqual((row.project_currency,row.exchange_rate,row.approved_amount_project_currency),(foreign,0.5,50))
        self.assertEqual(project.custom_approved_funding_amount,0)
        row.funding_status="Approved"
        project.save().reload()
        self.assertEqual((project.custom_approved_funding_amount,project.custom_funding_sources[0].contribution_percentage),(50,100))
        from qorg.qorg.finance_budget_grants.services import get_budget_line_finance_defaults
        name=frappe.db.get_value("Company Feature Settings",{"company":company},"name")
        settings=frappe.get_doc("Company Feature Settings",name) if name else frappe.new_doc("Company Feature Settings")
        settings.update({"company":company,"enabled":1,"enable_grants_controls":1,
                         "default_funding_agreement_behavior":"Explicit Only"})
        settings.save()
        frappe.clear_document_cache(settings.doctype,settings.name)
        self.assertEqual(get_budget_line_finance_defaults(project.name,on_date=today()),{})
        self.assertEqual(get_budget_line_finance_defaults(project.name,agreement.name)["funding_agreement"],agreement.name)
        settings.default_funding_agreement_behavior="Use Sole Eligible Agreement"
        settings.save()
        frappe.clear_document_cache(settings.doctype,settings.name)
        self.assertEqual(get_budget_line_finance_defaults(project.name,on_date=today())["funding_agreement"],agreement.name)
        self.assertEqual(get_budget_line_finance_defaults(project.name,allow_automatic=0,on_date=today()),{})

    def test_native_holiday_assignment_readiness_roundtrip(self):
        from qorg.qorg.employee_lifecycle.activation import _holiday_list
        company = self._prepare_stock_company()
        employee = frappe.get_doc("Employee", self._active_employee(company))
        previous = _holiday_list(employee, today())
        holidays = frappe.get_doc({
            "doctype": "Holiday List", "holiday_list_name": "CI HLA " + frappe.generate_hash(length=8),
            "from_date": today(), "to_date": today(),
            "holidays": [{"holiday_date": today(), "description": "CI holiday"}],
        }).insert()
        assignment = frappe.get_doc({
            "doctype": "Holiday List Assignment", "applicable_for": "Employee",
            "assigned_to": employee.name, "holiday_list": holidays.name, "from_date": today(),
        }).insert().submit()
        self.assertEqual(_holiday_list(employee, today()), holidays.name)
        assignment.cancel()
        self.assertEqual(_holiday_list(employee, today()), previous)

    def test_fleet_native_log_and_confirmed_passenger_roundtrip(self):
        from frappe.utils import add_to_date, add_days
        from qorg.qorg.employee_mobility import fleet_api
        company = self._prepare_stock_company()
        token = frappe.generate_hash(length=8)
        driver = self._active_employee(company)
        settings_name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
        settings = frappe.get_doc("Company Feature Settings", settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.update({"company": company, "enabled": 1, "enable_fleet_management": 1})
        settings.save()
        fleet = frappe.get_single("Fleet Settings")
        fleet.update({"inspection_required": 0, "require_valid_training": 0, "require_valid_fitness": 0,
                      "require_driver_profile": 1, "request_feedback": 1, "allocation_buffer": 5,
                      "return_grace_minutes": 30, "default_fuel_uom": "Nos"})
        fleet.save()
        for dt in ("Vehicle Request", "Vehicle Trip", "Trip Feedback"):
            for wf in frappe.get_all("Workflow", filters={"document_type": dt, "is_active": 1}, pluck="name"):
                frappe.db.set_value("Workflow", wf, "is_active", 0)
            frappe.clear_cache(doctype=dt)
        plate = "CI-" + token
        vehicle = frappe.get_doc({"doctype": "Vehicle", "license_plate": plate, "make": "CI",
            "model": "CI", "company": company, "last_odometer": 100, "fuel_type": "Diesel", "uom": "Nos",
            "qorg_capacity": 2, "qorg_vehicle_type": plate, "qorg_operational_status": "Available"}).insert()
        frappe.get_doc({"doctype": "Driver Profile", "employee": driver, "company": company,
            "license_number": plate, "license_expiry": add_days(today(), 30), "active": 1}).insert()
        frappe.get_doc({"doctype": "Feedback Template", "template_name": plate, "vehicle_type": plate,
            "active": 1, "items": [{"category": "Driver", "criterion": "Safe service", "weight": 100}]}).insert()
        people = []
        for role in ("actual", "absent"):
            email = f"ci-fleet-{role}-{token}@example.com"
            frappe.get_doc({"doctype": "User", "email": email, "first_name": role,
                "send_welcome_email": 0, "roles": [{"role": "Employee"}]}).insert()
            employee = frappe.get_doc({"doctype": "Employee", "first_name": role, "company": company,
                "gender": frappe.db.get_value("Employee", driver, "gender"),
                "date_of_birth": "1985-01-01", "date_of_joining": "2020-01-01", "status": "Active",
                "user_id": email, "create_user_permission": 1}).insert()
            people.append((employee.name, email, employee.employee_name))
        req = frappe.get_doc({"doctype": "Vehicle Request", "requester": driver, "company": company,
            "request_date": today(), "request_purpose": "CI fleet roundtrip", "origin": "CI A", "destination": "CI B",
            "required_from": add_to_date(now_datetime(), minutes=-1, as_datetime=True),
            "required_until": add_to_date(now_datetime(), hours=1, as_datetime=True),
            "capacity_required": 2, "vehicle": vehicle.name, "driver": driver,
            "passengers": [{"passenger_type": "Employee", "employee": e, "full_name": n} for e, _, n in people]}).insert().submit()
        original = frappe.get_doc("Vehicle Trip", fleet_api.make_trip(req.name))
        original.submit().cancel()
        self.assertEqual((original.docstatus,original.trip_status),(2,"Cancelled"))
        trip = frappe.copy_doc(original)
        trip.docstatus=0
        trip.amended_from=original.name
        trip.insert()
        self.assertEqual(trip.trip_status,"Prepared")
        self.assertEqual(fleet_api.make_trip(req.name),trip.name)
        with self.assertRaises(frappe.ValidationError):
            frappe.copy_doc(trip).insert()
        supplier_group=frappe.db.get_value("Supplier Group",{"is_group":0},"name")
        if not supplier_group:
            root=frappe.db.get_value("Supplier Group",{"is_group":1},"name")
            if not root:
                root=frappe.get_doc({"doctype":"Supplier Group","supplier_group_name":"All Supplier Groups","is_group":1}).insert().name
            supplier_group=frappe.get_doc({"doctype":"Supplier Group","supplier_group_name":"CI Fleet Suppliers "+token,
                "parent_supplier_group":root,"is_group":0}).insert().name
        supplier=frappe.get_doc({"doctype":"Supplier","supplier_name":"CI Fleet Supplier "+token,
            "supplier_type":"Company","supplier_group":supplier_group}).insert().name
        currency=frappe.db.get_value("Company",company,"default_currency")
        foreign="EUR" if currency!="EUR" else "USD"
        for qty, rate, exchange, curr, invoice in ((2,10,1,currency,"CI1"),(3,5,2,foreign,"CI2")):
            trip.append("fuel_entries",{"posting_datetime":now_datetime(),"quantity":qty,"unit_price":rate,
                "uom":"Nos","currency":curr,"exchange_rate":exchange,"supplier":supplier,
                "invoice":invoice,"payment_method":"Employee Paid"})
        trip.submit()
        self.assertEqual(trip.trip_status, "Ready")
        fleet_api.start_trip(trip.name)
        # Native HRMS should not update the odometer through an unrelated log during the trip.
        invalid = frappe.get_doc({"doctype": "Vehicle Log", "license_plate": vehicle.name, "employee": driver,
                                  "date": today(), "last_odometer": 100, "odometer": 110}).insert()
        with self.assertRaises(frappe.ValidationError):
            invalid.submit()
        self.assertEqual(frappe.db.get_value("Vehicle", vehicle.name, "last_odometer"), 100)
        invalid.reload()
        invalid.delete()
        fleet_api.return_trip(trip.name, 120, 0)
        log = frappe.get_doc("Vehicle Log", fleet_api.make_log(trip.name))
        log.submit()
        self.assertEqual((log.fuel_qty,log.price),(5,10))
        from qorg.qorg.employee_mobility.fleet_finance import make_vehicle_expense_claim
        claim=make_vehicle_expense_claim(log.name)
        self.assertEqual(claim["expenses"][0]["amount"],50)
        self.assertEqual((claim["company"],claim["currency"],claim["exchange_rate"]),(company,currency,1))
        self.assertEqual(frappe.db.get_value("Vehicle", vehicle.name, "last_odometer"), 120)
        self.assertEqual(frappe.db.get_value("Vehicle Trip", trip.name, "vehicle_log"), log.name)
        fleet_api.close_trip(trip.name)
        trip.reload()
        self.assertEqual(trip.trip_status, "Closed")
        actual_row = next(row for row in trip.passengers if row.employee == people[0][0])
        fleet_api.confirm_passengers(trip.name, [actual_row.name])
        self.assertEqual(fleet_api.request_feedback(trip.name)["created"], 1)
        self.assertEqual(fleet_api.request_feedback(trip.name)["existing"], 1)
        feedback_name = frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": people[0][0]}, "name")
        self.assertTrue(feedback_name)
        self.assertFalse(frappe.db.exists("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": people[1][0]}))
        self._assert_linked_journey("fleet_lifecycle", req, trip, log, frappe.get_doc("Trip Feedback", feedback_name))
        try:
            frappe.set_user(people[1][1])
            with self.assertRaises(frappe.PermissionError):
                frappe.get_doc({"doctype": "Trip Feedback", "vehicle_trip": trip.name, "reviewer": people[1][0]}).insert(ignore_permissions=True)
            frappe.set_user(people[0][1])
            review = frappe.get_doc("Trip Feedback", feedback_name)
            self.assertTrue(frappe.db.exists("User Permission", {"user":people[0][1],"allow":"Employee","for_value":people[0][0]}))
            self.assertTrue(frappe.has_permission("Trip Feedback","write",doc=review))
            # The Desk savedocs endpoint reconstructs a document from JSON.
            # Date values then arrive as strings, unlike a direct server-side
            # get_doc followed by submit. Test that path before submission.
            review = frappe.get_doc(frappe.parse_json(frappe.as_json(review.as_dict())))
            for row in review.items:
                row.rating = 1.0
            review.save()
            self.assertEqual(review.reload().driver_rating, 5)
            review = frappe.get_doc(frappe.parse_json(frappe.as_json(review.as_dict())))
            review.submit()
            self.assertEqual(review.reload().driver_rating, 5)
        finally:
            frappe.set_user("Administrator")
        # A closed trip cannot lose its submitted mileage evidence.
        log.reload()
        with self.assertRaises(frappe.ValidationError):
            log.cancel()
        self.assertEqual(frappe.db.get_value("Vehicle", vehicle.name, "last_odometer"), 120)

    def test_fleet_settings_native_overdue_notification_timing(self):
        from qorg.qorg.employee_mobility.fleet_notify import provision
        notification=frappe.get_doc("Notification","Trip Overdue")
        before=(notification.enabled,notification.condition,[(r.receiver_by_role,r.receiver_by_document_field) for r in notification.recipients])
        fleet=frappe.get_single("Fleet Settings")
        fleet.return_grace_minutes=45
        fleet.save()
        notification.reload()
        self.assertEqual(notification.minutes_offset,45)
        self.assertEqual((notification.enabled,notification.condition,[(r.receiver_by_role,r.receiver_by_document_field) for r in notification.recipients]),before)
        provision()
        self.assertEqual(frappe.db.get_value("Notification","Trip Overdue","minutes_offset"),45)

    def test_native_permission_hook_argument_and_task_feature_switch(self):
        from frappe.permissions import has_controller_permissions
        user = frappe.get_doc({"doctype":"User","email":"ci-ptype-"+frappe.generate_hash(length=8)+"@example.com",
            "first_name":"CI Permission", "send_welcome_email":0, "roles":[{"role":"System Manager"}]}).insert().name
        state = frappe.new_doc("Managed Configuration State")
        self.assertTrue(has_controller_permissions(state, "read", user=user))
        self.assertFalse(has_controller_permissions(state, "write", user=user))
        settings = frappe.get_single("Task Management Settings")
        previous_enabled = settings.enabled
        previous_role = settings.administrative_role
        try:
            frappe.db.set_single_value("Task Management Settings", "enabled", 0)
            frappe.clear_document_cache("Task Management Settings", "Task Management Settings")
            task = frappe.get_doc({"doctype":"Task","subject":"CI Permission "+frappe.generate_hash(length=8)}).insert()
            self.assertTrue(has_controller_permissions(task, "write", user=user))
            frappe.db.set_single_value("Task Management Settings", "enabled", 1)
            frappe.db.set_single_value("Task Management Settings", "administrative_role", "Task Management Administrator")
            frappe.clear_document_cache("Task Management Settings", "Task Management Settings")
            task.owner = user
            task.custom_user_id = user
            self.assertFalse(has_controller_permissions(task, "write", user=user))
        finally:
            frappe.db.set_single_value("Task Management Settings", "enabled", previous_enabled)
            frappe.db.set_single_value("Task Management Settings", "administrative_role", previous_role)
            frappe.clear_document_cache("Task Management Settings", "Task Management Settings")

    def test_company_settings_audit_and_validation_share_account_scope(self):
        from qorg.qorg.enterprise_foundation.company_settings_links import invalid_company_links
        company = self._prepare_stock_company()
        settings_name = frappe.db.get_value("Company Feature Settings", {"company":company}, "name")
        settings = frappe.get_doc("Company Feature Settings", settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.company = company
        account = frappe.db.get_value("Account", {"company":company,"is_group":1}, "name")
        self.assertTrue(account)
        settings.payroll_allocation_clearing_account = account
        issues = invalid_company_links(settings)
        self.assertIn("Non-group Required", [i["reason"] for i in issues if i["fieldname"]=="payroll_allocation_clearing_account"])
        with self.assertRaises(frappe.ValidationError):
            settings._validate_company_scoped_defaults()

    def test_related_report_permission_and_empty_columns(self):
        from qorg.qorg.enterprise_foundation.report_security import optional_readable_rows
        from qorg.qorg.project_management.report_link_titles import finalize_report_result
        user=frappe.get_doc({"doctype":"User","email":"ci-report-"+frappe.generate_hash(length=8)+"@example.com",
            "first_name":"CI Report","send_welcome_email":0,"roles":[{"role":"Employee"}]}).insert().name
        try:
            frappe.set_user(user)
            self.assertFalse(frappe.has_permission("Managed Configuration State","read"))
            self.assertEqual(optional_readable_rows("Managed Configuration State",fields=["name"]),[])
        finally:
            frappe.set_user("Administrator")
        columns=[{"fieldname":"name","fieldtype":"Data"}]
        self.assertEqual(len(finalize_report_result(columns,[],None,None,[],1)[0]),1)

    def test_native_project_reports_without_server_scripts(self):
        from frappe.utils.safe_exec import is_safe_exec_enabled
        self.assertFalse(is_safe_exec_enabled(), "CI should not enable Server Scripts to run standard reports")
        missing="CI-NONEXISTENT-"+frappe.generate_hash(length=12)
        for name in ("Beneficiary Reach","Change Control","Closure Readiness","Compliance Assurance",
                     "Indicator Performance","Project Budget","Project Data Quality",
                     "Project Portfolio Overview","Project Progress","Project Risks and Issues"):
            with self.subTest(report=name):
                report=frappe.get_doc("Report",name)
                self.assertEqual(report.is_standard,"Yes")
                result=report.execute_module({"project":[missing],"projects":[missing]})
                self.assertEqual(len(result),6)
                self.assertTrue(result[0])
                self.assertEqual(result[1],[])

    def test_feature_configuration_validation_uses_native_child_rows(self):
        from qorg.qorg.enterprise_foundation.features import validate_feature_rows
        parent = frappe.new_doc("Company Feature Settings")
        row = parent.append("features", {"feature_key":"design_system", "feature_state":"Inherit",
            "effective_from":"2026-12-31", "effective_to":"2026-12-30"})
        with self.assertRaises(frappe.ValidationError):
            validate_feature_rows(parent.features)
        row.effective_to = "2026-12-31"
        row.configuration = '{"enabled":1}'
        validate_feature_rows(parent.features)
        row.configuration = '["invalid"]'
        with self.assertRaises(frappe.ValidationError):
            validate_feature_rows(parent.features)

    def test_print_numbering_preserves_explicit_zero_and_signature_format_scope(self):
        from qorg.printing.browser_page_numbering import get_effective_settings
        from qorg.qorg.signatures.provisioning import validate_configuration
        settings=frappe.get_single("Print Settings")
        fields=("qorg_default_safe_edge_margin","qorg_default_footer_reserve_height",
                "qorg_default_page_number_footer_gap")
        previous={field:settings.get(field) for field in fields}
        try:
            for field in fields:
                frappe.db.set_single_value("Print Settings",field,0)
            frappe.clear_document_cache("Print Settings","Print Settings")
            result=get_effective_settings("__CI_NO_PRINT_RULE__")
            self.assertEqual((result["safe_edge_margin"],result["footer_reserve_height"],result["footer_gap"]),(0,0,0))
        finally:
            for field,value in previous.items():
                frappe.db.set_single_value("Print Settings",field,value)
            frappe.clear_document_cache("Print Settings","Print Settings")
        other=frappe.db.get_value("Print Format",{"doc_type":["!=","Task"]},"name")
        self.assertTrue(other)
        config=frappe.new_doc("Employee Signature Configuration")
        config.document_type="Task"
        config.print_format=other
        with self.assertRaises(frappe.ValidationError):
            validate_configuration(config)

    def test_native_chrome_page_number_policy_and_standard_counter_replacement(self):
        from bs4 import BeautifulSoup
        from qorg.printing.browser_page_numbering import get_effective_settings
        from qorg.printing.native_pdf_numbering import apply_native_pdf_numbering, strip_frappe_standard_numbering
        html = ('<div id="footer-html"><div>CI letterhead</div>'
                '<p class="text-center small page-number visible-pdf">'
                'Page <span class="page"></span> of <span class="topage"></span></p></div>')
        config = get_effective_settings("Task", "Standard")
        config.update(enabled=True, position="Bottom Right", anchor="Above Footer",
                      format="Page Number of Total", language="Arabic", font_size=18,
                      show_first_page=False, footer_reserve_height=13)
        stripped = strip_frappe_standard_numbering(html)
        self.assertNotIn('page-number visible-pdf', stripped)
        rendered = BeautifulSoup(apply_native_pdf_numbering(html, config), "html.parser")
        self.assertEqual(len(rendered.select(".page")), 1)
        self.assertEqual(len(rendered.select(".topage")), 1)
        self.assertIn("CI letterhead", rendered.get_text())
        self.assertIn("الصفحة", rendered.get_text())
        self.assertIn("18px!important", rendered.select_one(".qorg-native-pdf-number")["style"])
        self.assertTrue(rendered.select_one(".qorg-native-pdf-hide-first"))
        self.assertIn("13mm", str(rendered))
        disabled = BeautifulSoup(apply_native_pdf_numbering(html, {**config, "enabled":False}), "html.parser")
        self.assertEqual(len(disabled.select(".qorg-native-pdf-number")), 0)
        self.assertTrue(disabled.select_one("p.page-number.visible-pdf .page"))  # Native PDF policy is independent.
        custom = '<div id="footer-html"><div class="custom"><span class="page"></span></div></div>'
        self.assertEqual(apply_native_pdf_numbering(custom, config), custom)
        custom_geometry = {**config, "page_size":"Custom", "custom_page_width":260,
                           "printable_page_height":200, "page_top_margin":20, "page_bottom_margin":30,
                           "offset_unit":"%", "horizontal_offset":-10, "vertical_offset":-10,
                           "safe_edge_margin":3, "footer_gap":0}
        custom_number = BeautifulSoup(apply_native_pdf_numbering(html, custom_geometry), "html.parser")
        self.assertIn("29mm", custom_number.select_one(".qorg-native-pdf-number")["style"])
        self.assertIn("25mm", custom_number.select_one(".qorg-native-pdf-number")["style"])


    def test_workspace_action_reference_matches_native_child_row(self):
        from qorg.qorg.experience.workspace_presentation import _action, _allowed, get_workspace_presentation
        parent = frappe.new_doc("Workspace Presentation")
        row = parent.append("actions", {"action_type": "Open Page", "document_type": "Task",
            "report": "Old Report", "page": "my-work-center", "enabled": 1})
        self.assertEqual(_action(row)["reference"], "my-work-center")
        row.action_type = "Open Report"
        self.assertEqual(_action(row)["reference"], "Old Report")
        row.action_type = "Open List"
        self.assertEqual(_action(row)["reference"], "Task")
        row.document_type = "__CI_MISSING_DOCTYPE__"
        self.assertFalse(_allowed(row))
        self.assertIsNone(get_workspace_presentation(workspace="__CI_MISSING_WORKSPACE__"))

    def test_design_configuration_zero_and_typography_limits(self):
        from qorg.qorg.design_system.service import get_theme_configuration, get_ui_tokens
        from qorg.qorg.experience.workspace_presentation import get_workspace_presentation
        settings = frappe.get_single("Design System Settings")
        previous = settings.get("workspace_widget_hover_lift")
        try:
            frappe.db.set_single_value("Design System Settings", "workspace_widget_hover_lift", 0)
            frappe.clear_document_cache("Design System Settings", "Design System Settings")
            self.assertEqual(get_theme_configuration()["sizes"]["workspace_widget_hover_lift"], 0)
            workspace = frappe.db.get_value("Workspace Presentation", {"enabled": 1}, "workspace")
            if workspace:
                presentation = get_workspace_presentation(workspace=workspace)
                self.assertIsNotNone(presentation)
                self.assertEqual(presentation["hover_lift"], 0)
        finally:
            frappe.db.set_single_value("Design System Settings", "workspace_widget_hover_lift", previous)
            frappe.clear_document_cache("Design System Settings", "Design System Settings")
        settings.font_size_base = 25
        with self.assertRaises(frappe.ValidationError):
            settings._validate_typography()
        self.assertLessEqual(get_ui_tokens()["font_size_base"], 24)

    def test_shared_cost_allocation_company_scope_matches_native_controller(self):
        from frappe.permissions import has_controller_permissions
        from qorg.qorg.shared_cost_allocation.permissions import rule_query, allocation_query, require_rule_company
        company = self._prepare_stock_company()
        user = frappe.get_doc({"doctype": "User", "email": "ci-alloc-" + frappe.generate_hash(length=8) + "@example.com",
            "first_name": "CI Allocation", "send_welcome_email": 0, "roles": [{"role":"Accounts User"}]}).insert().name
        frappe.get_doc({"doctype":"User Permission", "user": user, "allow":"Company", "for_value":company,
            "apply_to_all_doctypes":0, "applicable_for":"Shared Cost Allocation Rule"}).insert()
        rule = frappe.new_doc("Shared Cost Allocation Rule")
        rule.company = company
        run = frappe.new_doc("Shared Cost Allocation Run")
        run.company = company
        self.assertIn(frappe.db.escape(company), rule_query(user))
        self.assertEqual(allocation_query(user), "1=0")
        self.assertTrue(has_controller_permissions(rule, "read", user=user))
        self.assertFalse(has_controller_permissions(run, "read", user=user))
        rule.company = "CI-Not-Permitted"
        self.assertFalse(has_controller_permissions(rule, "read", user=user))
        try:
            frappe.set_user(user)
            with self.assertRaises(frappe.PermissionError):
                require_rule_company("CI-Not-Permitted")
        finally:
            frappe.set_user("Administrator")

    def test_native_payroll_company_scope_is_doctype_specific(self):
        from frappe.permissions import has_controller_permissions
        from qorg.qorg.enterprise_foundation.user_scope import allowed_link_values
        from qorg.qorg.payroll_workforce_allocation.permissions import policy_query
        company = self._prepare_stock_company()
        user = frappe.get_doc({"doctype": "User", "email": "ci-pay-scope-" + frappe.generate_hash(length=8) + "@example.com",
            "first_name": "CI Payroll Scope", "send_welcome_email": 0, "roles": [{"role":"Payroll Manager"}]}).insert().name
        frappe.get_doc({"doctype":"User Permission", "user": user, "allow":"Company", "for_value":company,
            "apply_to_all_doctypes":0, "applicable_for":"Payroll Cost Policy"}).insert()
        self.assertIn(company, allowed_link_values(user, "Company", "Payroll Cost Policy"))
        self.assertFalse(allowed_link_values(user, "Company", "Payroll Allocation Run"))
        self.assertIn(frappe.db.escape(company), policy_query(user))
        policy = frappe.new_doc("Payroll Cost Policy")
        policy.company = company
        self.assertTrue(has_controller_permissions(policy, "read", user=user))
        policy.company = "CI-Not-Permitted"
        self.assertFalse(has_controller_permissions(policy, "read", user=user))

    def test_time_permission_reservation_predicate_uses_native_workflow_configuration(self):
        from qorg.qorg.employee_mobility.time_scope import non_rejected_draft_condition
        from qorg.qorg.document_cycles.status import normalize_status
        workflow = frappe.db.get_value("Workflow", {"document_type":"Employee Time Permission",
            "workflow_state_field":"workflow_state"}, "name")
        self.assertTrue(workflow)
        previous = frappe.db.get_value("Workflow", workflow, "is_active")
        try:
            frappe.db.set_value("Workflow", workflow, "is_active", 1)
            predicate = non_rejected_draft_condition("p")
            self.assertIn("workflow_state", predicate)
            for docstatus, state, expected in ((0, "Rejected", 0), (1, "Rejected", 1), (0, "Draft", 1)):
                result = frappe.db.sql(
                    f"select ({predicate}) from (select %s as docstatus, %s as workflow_state) p",
                    (docstatus, state), pluck=True)
                self.assertEqual(int(result[0]), expected)
            frappe.db.set_value("Workflow", workflow, "is_active", 0)
            self.assertEqual(non_rejected_draft_condition("p"), "1=1")
        finally:
            frappe.db.set_value("Workflow", workflow, "is_active", previous)
            frappe.clear_cache(doctype="Employee Time Permission")
        self.assertEqual(normalize_status({"docstatus":1,"status":"Unpaid","workflow_state":"Approved"}), "In Progress")
        self.assertEqual(normalize_status({"docstatus":0,"status":"Completed"},
            submittable=bool(frappe.get_meta("Task").is_submittable)), "Completed")

    def test_time_permission_operational_close_without_workflow(self):
        from qorg.qorg.employee_mobility import api, workflows
        from qorg.qorg.patches.v6_16 import backfill_time_permission_status

        doctype = "Employee Time Permission"
        field = frappe.get_meta(doctype).get_field("permission_status")
        self.assertTrue(field.read_only and field.allow_on_submit)
        self.assertIn("Closed", field.options.splitlines())
        active = frappe.get_all("Workflow", filters={"document_type":doctype, "is_active":1}, pluck="name")
        company = self._prepare_stock_company()
        employee = self._active_employee(company)
        name = "CI-TIME-CLOSE-" + frappe.generate_hash(length=8)
        try:
            for workflow in active:
                frappe.db.set_value("Workflow", workflow, "is_active", 0)
            frappe.clear_cache(doctype=doctype)
            workflows.provision()
            self.assertFalse(frappe.db.exists("Workflow", {"document_type":doctype,"is_active":1}))
            # Seed a reconciled permission at the boundary of the closure API;
            # this deliberately does not simulate attendance reconciliation.
            doc = frappe.get_doc({"doctype":doctype, "name":name, "docstatus":1,
                "employee":employee, "company":company, "permission_date":today(),
                "permission_type":frappe.db.get_value("Time Permission Type", {"active":1}, "name"),
                "timing":"Late Arrival", "workflow_state":"Approved",
                "reconciliation_status":"Matched", "processing_status":"Not Required",
                "permission_status":"Ready to Close",
                "owner":"Administrator", "creation":now_datetime(), "modified":now_datetime(),
                "modified_by":"Administrator"})
            doc.db_insert()
            self.assertTrue(api.get_lifecycle_actions(name)["can_close"])
            self.assertEqual(api.close_permission(name), name)
            self.assertEqual(frappe.db.get_value(doctype,name,"permission_status"),"Closed")
            self.assertEqual(frappe.db.get_value(doctype,name,"workflow_state"),"Approved")
            self.assertFalse(api.get_lifecycle_actions(name)["can_close"])
            self.assertEqual(api.close_permission(name), name)
            frappe.db.set_value(doctype,name,{"permission_status":None,"workflow_state":"Closed"})
            backfill_time_permission_status.execute()
            self.assertEqual(frappe.db.get_value(doctype,name,"permission_status"),"Closed")
            api.reopen_reconciliation(name,"CI correction")
            self.assertEqual(frappe.db.get_value(doctype,name,"permission_status"),"HR Review")
            self.assertEqual(frappe.db.get_value(doctype,name,"workflow_state"),"Closed")
            self.assertFalse(api.get_lifecycle_actions(name)["can_close"])

            from unittest.mock import patch
            from frappe.email.doctype.notification.notification import Notification
            notification = frappe.get_doc("Notification", "Time Action")
            self.assertEqual(notification.value_changed, "permission_status")
            self.assertEqual(notification.condition, "doc.docstatus == 1 and doc.permission_status == 'Action Pending'")
            frappe.db.set_value(doctype, name, {
                "shift_end": "2020-01-01 17:00:00", "approved_minutes": 30,
                "policy_snapshot": '{"excess_treatment":"Payroll Deduction"}',
            })
            # Exercise the actual API and native Notification evaluator. Stub
            # the attendance calculation, ledger and outbound channel only.
            with patch.object(api, "compute", return_value={"reconciliation_status":"Exceeded",
                    "chargeable_minutes":30,"excess_minutes":10}), patch.object(
                    api,"post_reconciled_usage",return_value=None), patch.object(
                    Notification,"send",autospec=True) as send:
                api.reconcile(name)
                api.reconcile(name)
            matches = [call for call in send.call_args_list if call.args[0].name == "Time Action"]
            self.assertEqual(len(matches), 1)
            self.assertEqual(frappe.db.get_value(doctype, name, "permission_status"), "Action Pending")
        finally:
            for workflow in active:
                frappe.db.set_value("Workflow", workflow, "is_active", 1)
            frappe.clear_cache(doctype=doctype)

    def test_mobility_notification_trigger_repair_preserves_configuration(self):
        from qorg.qorg.employee_mobility.notifications import NOTIFICATIONS, LEGACY_TRIGGERS
        from qorg.qorg.employee_mobility.notify_setup import repair_default_trigger
        name = "Time Action"
        spec = next(s for s in NOTIFICATIONS if s["name"] == name)
        previous = LEGACY_TRIGGERS[name]
        original = frappe.get_doc("Notification", name)
        recipient_values = [(r.receiver_by_role, r.receiver_by_document_field) for r in original.recipients]
        try:
            frappe.db.set_value("Notification", name, dict(previous, enabled=0))
            self.assertEqual(repair_default_trigger(spec, previous), "updated")
            actual = frappe.get_doc("Notification", name)
            self.assertEqual(actual.value_changed, "permission_status")
            self.assertEqual(actual.enabled, 0)
            self.assertEqual(actual.channel, original.channel)
            self.assertEqual(actual.message, original.message)
            self.assertEqual([(r.receiver_by_role, r.receiver_by_document_field) for r in actual.recipients], recipient_values)
            self.assertEqual(repair_default_trigger(spec, previous), "unchanged")
            frappe.db.set_value("Notification", name, "condition", "doc.docstatus == 1")
            self.assertEqual(repair_default_trigger(spec, previous), "customized")
            self.assertEqual(frappe.db.get_value("Notification", name, "condition"), "doc.docstatus == 1")
        finally:
            frappe.db.set_value("Notification", name, {
                "enabled":original.enabled, "event":original.event,
                "value_changed":original.value_changed, "condition":original.condition})
            frappe.clear_document_cache("Notification", name)
            frappe.client_cache.delete_keys("notifications::")

    def test_vehicle_assignment_notification_repairs_only_legacy_trigger(self):
        from qorg.qorg.employee_mobility.fleet_notify import NOTICES, LEGACY_TRIGGERS
        from qorg.qorg.employee_mobility.notify_setup import repair_default_trigger
        name = "Vehicle Assignment"
        spec = next(s for s in NOTICES if s["name"] == name)
        original = frappe.get_doc("Notification", name)
        try:
            frappe.db.set_value("Notification", name, dict(LEGACY_TRIGGERS[name], enabled=0))
            self.assertEqual(repair_default_trigger(spec, LEGACY_TRIGGERS[name]), "updated")
            actual = frappe.get_doc("Notification", name)
            self.assertEqual(actual.event, "Submit")
            self.assertFalse(actual.value_changed)
            self.assertEqual(actual.condition, spec["condition"])
            self.assertFalse(actual.enabled)
            self.assertEqual(original.message, actual.message)
            self.assertEqual(repair_default_trigger(spec, LEGACY_TRIGGERS[name]), "unchanged")
        finally:
            frappe.db.set_value("Notification", name, {
                key: original.get(key) for key in ("enabled", "event", "condition", "value_changed")})
            frappe.clear_document_cache("Notification", name)
            frappe.client_cache.delete_keys("notifications::")

    def test_mobility_notification_events_and_scoped_controller(self):
        from qorg.qorg.employee_mobility.notification_dispatch import (
            MobilityNotificationMixin, report_due_date, permitted_email_recipients)
        from qorg.qorg.employee_mobility.import_audit import audit_notifications
        from unittest.mock import patch

        expected = {
            "Time Submitted":"Submit", "Time Result":"Value Change",
            "Travel Ready":"Submit", "Settlement Due":"Custom",
            "Missing Travel Report":"Custom", "Vehicle Assignment":"Submit",
            "Unsafe Vehicle":"Submit", "Low Rating":"Submit",
        }
        for name, event in expected.items():
            notification = frappe.get_doc("Notification", name)
            self.assertIsInstance(notification, MobilityNotificationMixin)
            self.assertEqual(notification.event, event, name)
        self.assertEqual(frappe.db.get_value("Notification","Time Result","condition"),
                         "doc.docstatus == 0 and doc.workflow_state == 'Rejected'")
        self.assertTrue(frappe.get_meta("Travel Request").has_field("qorg_missing_report_reminder_on"))
        self.assertEqual(getdate(report_due_date(today(), 0)), getdate(today()))
        self.assertTrue(audit_notifications()["passed"])

        # Exercise permission filtering through the actual Frappe User table.
        email = "ci-mobility-" + frappe.generate_hash(length=8) + "@example.com"
        user = frappe.get_doc({"doctype":"User", "email":email, "first_name":"CI Mobility",
            "send_welcome_email":0, "roles":[{"role":"HR User"}]}).insert().name
        doc = frappe.new_doc("Employee Time Permission")
        with patch("frappe.has_permission", return_value=True), patch(
                "frappe.permissions.has_user_permission", return_value=False):
            self.assertEqual(permitted_email_recipients(doc, [email]), [])
        with patch("frappe.has_permission", return_value=True), patch(
                "frappe.permissions.has_user_permission", return_value=True):
            self.assertEqual(permitted_email_recipients(doc, [email, "external@example.com"]), [email])

    def test_material_request_procurement_is_scoped_to_purchase(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from qorg.qorg.procurement_contracting.material_request import apply_procurement_policy

        meta = frappe.get_meta("Material Request")
        for fieldname in (
                "qorg_procurement_section", "qorg_procurement_requirements_section",
                "qorg_procurement_exception_section"):
            self.assertEqual(meta.get_field(fieldname).depends_on,
                             'eval:doc.material_request_type == "Purchase"', fieldname)
        with patch("qorg.qorg.procurement_contracting.material_request.is_extended_procurement_enabled") as enabled:
            for purpose in ("Material Transfer", "Material Issue", "Manufacture",
                            "Subcontracting", "Customer Provided"):
                self.assertFalse(apply_procurement_policy(SimpleNamespace(material_request_type=purpose)))
            enabled.assert_not_called()

    def test_budget_line_tree_project_filter_and_stale_root(self):
        from qorg.qorg.doctype.budget_line.budget_line import get_budget_line_tree_children
        company = self._prepare_stock_company()
        currency = frappe.db.get_value("Company", company, "default_currency")
        manager = self._active_employee(company)
        suffix = frappe.generate_hash(length=8)
        projects = []
        for label in ("A", "B"):
            project = frappe.get_doc({
                "doctype": "Project", "project_name": f"CI Tree Scope {label} {suffix}",
                "company": company, "custom_project_manager": manager,
                "custom_project_currency": currency, "qorg_budget_control_policy": "Disabled",
            }).insert()
            projects.append(project.name)
        a, b = projects
        for project in projects:
            if not frappe.db.exists("Budget Line", project):
                frappe.get_doc({"doctype": "Budget Line", "project": project,
                    "name1": "CI Root", "currency": currency, "is_group": 1, "status": "Draft"}).insert()
        leaf = frappe.get_doc({"doctype": "Budget Line", "project": a,
            "parent_budget_line": a, "name1": "CI Leaf", "currency": currency,
            "is_group": 0, "status": "Draft"}).insert()
        def values(**kwargs):
            return {row.value for row in get_budget_line_tree_children(**kwargs)}
        self.assertEqual(values(project=a, parent=b, is_root=True), {leaf.name})
        self.assertEqual(values(project=b, parent=a, is_root=True), set())
        self.assertEqual(values(project=b, parent=a, is_root=False), set())
        self.assertEqual(values(project=a, parent=a, is_root=False), {leaf.name})
        self.assertTrue({a, b}.issubset(values(is_root=True, parent=a)))
        with self.assertRaises(frappe.ValidationError):
            get_budget_line_tree_children(doctype="Project")

