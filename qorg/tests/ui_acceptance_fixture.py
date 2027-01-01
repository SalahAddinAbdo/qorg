"""Synthetic browser acceptance data; never run against any other site."""
import os
import frappe

SUBJECT = "CI Browser Acceptance Task"
OTHER_SUBJECT = "CI Browser Excluded Task"
METRIC_LABEL = "CI Filtered Task Count"
ACTION_LABEL = "CI Open Tasks"
SCOPE_METRIC_LABEL = "CI Personal Scope Count"



def check_native_review_queue():
    """Exercise real v16 shares, mentions and replies using a non-admin recipient."""
    from frappe.share import add_docshare
    from qorg.qorg.experience.review_queue import review_items

    from qorg.qorg.experience.widget_audit import audit_widget_definitions
    audit = audit_widget_definitions()
    assert not audit["missing_expected_definitions"], audit["missing_expected_definitions"]
    for provider in ("shared_review", "mentioned_review"):
        assert frappe.db.exists("Widget Definition", {
            "widget_key": "work_" + provider, "work_provider_key": provider})
    email = "ci-review-" + frappe.generate_hash(length=8) + "@example.com"
    user = frappe.get_doc({"doctype": "User", "email": email, "first_name": "CI Review",
                           "enabled": 1, "user_type": "System User", "send_welcome_email": 0,
                           "roles": [{"role": "Projects User"}] if frappe.db.exists("Role", "Projects User") else []}).insert()
    shared = frappe.get_doc({"doctype": "Task", "subject": "CI Native Share " + email}).insert()
    mentioned = frappe.get_doc({"doctype": "Task", "subject": "CI Native Mention " + email}).insert()
    for task in (shared, mentioned):
        add_docshare("Task", task.name, user=user.name, read=1, write=1, notify=0)
    managed = frappe.get_doc({"doctype": "Task", "subject": "CI Managed Visibility " + email}).insert()
    add_docshare("Task", managed.name, user=user.name, read=1, write=0, notify=0)
    share = frappe.db.get_value("DocShare", {"share_doctype": "Task", "share_name": managed.name,
                                             "user": user.name}, "name")
    assert share
    frappe.get_doc({"doctype": "Managed Task Share", "task": managed.name, "user": user.name,
                    "reason": "Supervisor Chain", "docshare": share, "active": 1}).insert()
    readonly = frappe.get_doc({"doctype":"Task", "subject":"CI Read-only Share " + email}).insert()
    add_docshare("Task", readonly.name, user=user.name, read=1, write=0, notify=0)
    # The actual Comment controller uses the native mention HTML format.
    mentioned.add_comment("Comment", text=f'<span class="mention" data-id="{user.name}">@CI Review</span>')
    frappe.set_user(user.name)
    try:
        context = {"user": user.name, "scope": "personal", "complete": True}
        shares = review_items(context, "share")
        mentions = review_items(context, "mention")
        assert not any(row["route"] in (["Form", "Task", managed.name], ["Form", "Task", readonly.name]) for row in shares), shares
        assert any(row["route"] == ["Form", "Task", shared.name] for row in shares), shares
        assert any(row["route"] == ["Form", "Task", mentioned.name] for row in mentions), mentions
        frappe.get_doc("Task", shared.name).add_comment("Comment", text="CI review completed")
        frappe.get_doc("Task", mentioned.name).add_comment("Comment", text="CI mention answered")
        assert not any(row["route"] == ["Form", "Task", shared.name] for row in review_items(context, "share"))
        assert not any(row["route"] == ["Form", "Task", mentioned.name] for row in review_items(context, "mention"))
    finally:
        frappe.set_user("Administrator")
    print("PASS: native share and mention review sources, recipient scoping and subsequent response", flush=True)


def prepare():
    if (
        frappe.local.site != "qorg-ci.localhost"
        or not frappe.conf.get("qorg_isolated_runtime_tests")
        or not frappe.conf.get("allow_tests")
        or frappe.session.user != "Administrator"
    ):
        raise RuntimeError("Browser fixtures are restricted to the isolated CI site.")

    # This disposable site was installed by bench without the interactive
    # setup wizard. Only the browser fixture marks the two shell prerequisites
    # complete; this does not assert that setup-wizard UX was tested.
    from frappe.desk.page.setup_wizard.setup_wizard import enable_setup_wizard_complete
    for app in ("frappe", "erpnext"):
        enable_setup_wizard_complete(app)
    frappe.db.set_single_value("System Settings", "setup_complete", 1)
    check_native_review_queue()

    for subject in (SUBJECT, OTHER_SUBJECT):
        name = frappe.db.exists("Task", {"subject": subject})
        if not name:
            name = frappe.get_doc({"doctype": "Task", "subject": subject}).insert().name
        # Isolated presentation fixture: seed the assignment pointer independently
        # of HR setup so the browser test proves actual personal filter scope.
        frappe.db.set_value("Task", name, "custom_user_id", frappe.session.user if subject == SUBJECT else None)

    # Same source/filter on both surfaces; only the personal surface must
    # exclude records assigned to somebody else and completed records.
    for suffix, assignee, status in (("Assigned", frappe.session.user, "Open"),
                                     ("Unassigned", None, "Open"),
                                     ("Completed", frappe.session.user, "Completed")):
        subject = "CI Work Scope " + suffix
        name = frappe.db.exists("Task", {"subject": subject})
        if not name:
            name = frappe.get_doc({"doctype": "Task", "subject": subject}).insert().name
        frappe.db.set_value("Task", name, {"custom_user_id": assignee, "status": status})
    for index in range(30):
        description = f"CI Work Queue {index:02d}"
        if not frappe.db.exists("ToDo", {"description": description, "allocated_to": frappe.session.user}):
            frappe.get_doc({"doctype":"ToDo", "allocated_to":frappe.session.user, "description":description,
                            "status":"Open", "date":frappe.utils.nowdate()}).insert()

    def metric():
        return {
            "label": METRIC_LABEL, "enabled": 1, "doctype_name": "Task",
            "direct_aggregate": "Count", "filter_1_field": "subject",
            "filter_1_operator": "Equals", "filter_1_value": SUBJECT,
            "click_action": "Open Filtered List", "color_source": "Theme Colors",
        }

    def action():
        return {
            "label": ACTION_LABEL, "enabled": 1, "action_type": "Open List",
            "document_type": "Task", "style": "Secondary",
        }

    # Reuse the same saved definition on both operational pages. The source
    # predicate, rather than a duplicate page filter, decides what is shown.
    from qorg.qorg.experience.widget_source_contract import approved_provider
    widgets = {}
    for kind, label in (("Metric", "CI Saved Widget Count"), ("List", "CI Saved Widget Records"),
                        ("Table", "CI Saved Widget Status")):
        key = "ci_browser_saved_" + kind.lower()
        existing = frappe.db.get_value("Widget Definition", {"widget_key": key}, "name")
        widget = frappe.get_doc("Widget Definition", existing) if existing else frappe.new_doc("Widget Definition")
        widget.update({"widget_key": key, "label": label, "enabled": 1,
            "widget_type": kind, "data_source_type": "DocType", "metric_source_doctype": "Task",
            "provider_method": approved_provider("DocType", kind), "placement": "My Work Center",
            "permission_mode": "Current User", "interaction": "Route", "refresh_policy": "On Load",
            "stale_after_seconds": 900, "item_limit": 1, "data_aggregate": "Count",
            "surfaces": "my-work-center,executive-brief"})
        widget.set("source_filters", [{"fieldname": "subject", "operator": "=",
                                       "value_source": "Fixed Value", "value": SUBJECT}])
        if kind == "List":
            widget.list_columns = "status"
            widget.record_action_type = "Open Record"
        if kind == "Table":
            widget.data_group_field = "docstatus"
        widget.save()
        widgets[kind] = (widget.name, label)

    settings = frappe.get_single("Experience Settings")
    for prefix, switch in (
        ("executive", "enable_executive_brief"),
        ("my_work", "enable_my_work"),
        ("preview", "enable_experience_preview"),
    ):
        settings.set(switch, 1)
        settings.set(f"{prefix}_page_actions_mode", "Configured Only")
        settings.set(f"{prefix}_page_actions", [])
        settings.append(f"{prefix}_page_actions", action())
        settings.set(f"{prefix}_page_metrics", [])
        settings.append(f"{prefix}_page_metrics", metric())
        if prefix in ("executive", "my_work"):
            scoped = metric()
            scoped.update({"label":SCOPE_METRIC_LABEL, "filter_1_operator":"Contains", "filter_1_value":"CI Work Scope"})
            settings.append(f"{prefix}_page_metrics", scoped)
            if prefix == "my_work":
                settings.append(f"{prefix}_page_metrics", {"label":"CI Assigned Work", "enabled":1,
                    "registered_indicator":"Assigned Tasks", "click_action":"Open Filtered List", "color_source":"Theme Colors"})
            for kind, (name, label) in widgets.items():
                settings.append(f"{prefix}_page_metrics", {"label":label, "enabled":1,
                    "widget_definition":name, "click_action":"Open Filtered List", "color_source":"Theme Colors",
                    "display_placement":"Automatic", "card_design":"Summary Card" if kind == "Metric" else None})

    settings.set("my_work_page_sections", [
        {"section_key":"Header", "enabled":1, "sequence":10},
        {"section_key":"KPI Cards", "enabled":1, "sequence":20},
        {"section_key":"Widget Metric Cards", "enabled":1, "sequence":30},
        # Older settings can place tables before cards; cards must stay first.
        {"section_key":"Data Views", "enabled":1, "sequence":15},
        {"section_key":"Needs Attention", "enabled":1, "sequence":40},
        {"section_key":"Responsibilities", "enabled":1, "sequence":50},
        {"section_key":"Recent Activity", "enabled":0, "sequence":60}])
    settings.set("executive_page_sections", [
        {"section_key":"Header", "enabled":1, "sequence":10},
        {"section_key":"KPI Cards", "enabled":1, "sequence":20},
        {"section_key":"Widget Metric Cards", "enabled":1, "sequence":30},
        {"section_key":"Needs Attention", "enabled":1, "sequence":40},
        # A saved full-width chart must not split the two half-width panels.
        {"section_key":"Data Views", "enabled":1, "sequence":45},
        {"section_key":"Analytics", "enabled":1, "sequence":50},
        {"section_key":"Workload", "enabled":1, "sequence":60}])
    settings.save()

    name = frappe.db.get_value("Workspace Presentation", {"workspace": "Management Overview"}, "name")
    if not name:
        raise RuntimeError("Management Overview presentation was not provisioned.")
    workspace = frappe.get_doc("Workspace Presentation", name)
    workspace.enabled = 1
    workspace.set("actions", [])
    workspace.append("actions", action())
    workspace.set("metrics", [])
    workspace.append("metrics", metric())
    workspace.save()
    frappe.clear_cache()
    frappe.db.commit()

def prepare_acceptance_roles():
    """Only the disposable site's users; no real credentials or records."""
    if (
        frappe.local.site != "qorg-ci.localhost"
        or not frappe.conf.get("qorg_isolated_runtime_tests")
        or not frappe.conf.get("allow_tests")
        or frappe.session.user != "Administrator"
    ):
        raise RuntimeError("Role fixtures are restricted to isolated CI.")
    from frappe.utils.password import update_password
    password = os.environ["QORG_CI_ROLE_PASSWORD"]
    if len(password) < 32:
        raise RuntimeError("Expected an ephemeral CI-generated role password.")

    for email, role, theme in (
        ("ci-uat-officer@example.com", "Procurement Officer", "Light"),
        ("ci-uat-manager@example.com", "Procurement Manager", "Dark"),
    ):
        user = frappe.get_doc("User", email) if frappe.db.exists("User", email) else frappe.new_doc("User")
        user.update({"email": email, "first_name": role, "enabled": 1,
                     "user_type": "System User", "send_welcome_email": 0,
                     "language": "en", "desk_theme": theme})
        user.set("roles", [{"role": role}])
        user.save()
        update_password(email, password)
        frappe.clear_cache(user=email)
    frappe.db.commit()


def prepare_passenger_acceptance():
    """Prepare a closed native trip and one blank, server-issued questionnaire."""
    if (
        frappe.local.site != "qorg-ci.localhost"
        or not frappe.conf.get("qorg_isolated_runtime_tests")
        or not frappe.conf.get("allow_tests")
        or frappe.session.user != "Administrator"
    ):
        raise RuntimeError("Fleet fixtures are restricted to isolated CI.")
    from frappe.utils import add_days, add_to_date, now_datetime, today
    from frappe.utils.password import update_password
    from qorg.qorg.employee_mobility import fleet_api

    password = os.environ["QORG_CI_ROLE_PASSWORD"]
    if len(password) < 32:
        raise RuntimeError("Expected an ephemeral CI-generated role password.")
    for party in ("Supplier", "Employee"):
        if not frappe.db.exists("Party Type", party):
            frappe.get_doc({"doctype": "Party Type", "party_type": party, "account_type": "Payable"}).insert()
    if not frappe.db.exists("Warehouse Type", "Transit"):
        frappe.get_doc({"doctype": "Warehouse Type"}).insert(set_name="Transit")
    company = frappe.get_doc({"doctype": "Company", "company_name": "CI Browser Fleet Company",
        "abbr": "CBFL", "default_currency": "USD", "country": "United States"}).insert().name
    if not frappe.db.exists("UOM", "Nos"):
        frappe.get_doc({"doctype": "UOM", "uom_name": "Nos", "must_be_whole_number": 1}).insert()
    gender = frappe.db.get_value("Gender", {}, "name")
    if not gender:
        gender = frappe.get_doc({"doctype": "Gender", "gender": "Not Specified"}).insert().name

    def employee(first_name, email=None):
        values = {"doctype": "Employee", "first_name": first_name, "company": company,
            "gender": gender, "date_of_birth": "1985-01-01",
            "date_of_joining": "2020-01-01", "status": "Active"}
        if email:
            frappe.get_doc({"doctype": "User", "email": email, "first_name": first_name,
                "user_type": "System User", "language": "en", "send_welcome_email": 0,
                "roles": [{"role": "Employee"}]}).insert()
            update_password(email, password)
            values.update({"user_id": email, "create_user_permission": 1})
        return frappe.get_doc(values).insert()

    driver = employee("CI Browser Driver")
    actual, absent, outsider = (
        employee("CI Browser " + role.title(), f"ci-uat-{role}@example.com")
        for role in ("passenger", "absent", "nonpassenger")
    )
    settings_name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
    settings = frappe.get_doc("Company Feature Settings", settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
    settings.update({"company": company, "enabled": 1, "enable_fleet_management": 1})
    settings.save()
    fleet = frappe.get_single("Fleet Settings")
    fleet.update({"inspection_required": 0, "require_valid_training": 0, "require_valid_fitness": 0,
        "require_driver_profile": 1, "request_feedback": 1, "allocation_buffer": 5,
        "return_grace_minutes": 30, "default_fuel_uom": "Nos", "feedback_due_days": 7})
    fleet.save()
    for dt in ("Vehicle Request", "Vehicle Trip", "Trip Feedback"):
        for wf in frappe.get_all("Workflow", filters={"document_type": dt, "is_active": 1}, pluck="name"):
            frappe.db.set_value("Workflow", wf, "is_active", 0)
        frappe.clear_cache(doctype=dt)
    plate = "CI-BROWSER-" + frappe.generate_hash(length=8)
    vehicle = frappe.get_doc({"doctype": "Vehicle", "license_plate": plate, "make": "CI",
        "model": "CI", "company": company, "last_odometer": 100, "fuel_type": "Diesel", "uom": "Nos",
        "qorg_capacity": 2, "qorg_vehicle_type": plate, "qorg_operational_status": "Available"}).insert()
    frappe.get_doc({"doctype": "Driver Profile", "employee": driver.name, "company": company,
        "license_number": plate, "license_expiry": add_days(today(), 30), "active": 1}).insert()
    frappe.get_doc({"doctype": "Feedback Template", "template_name": plate, "vehicle_type": plate,
        "active": 1, "items": [{"category": "Driver", "criterion": "Safe service", "weight": 100}]}).insert()
    request = frappe.get_doc({"doctype": "Vehicle Request", "requester": driver.name, "company": company,
        "request_date": today(), "request_purpose": "CI browser passenger acceptance",
        "origin": "CI A", "destination": "CI B", "capacity_required": 2,
        "required_from": add_to_date(now_datetime(), minutes=-1, as_datetime=True),
        "required_until": add_to_date(now_datetime(), hours=1, as_datetime=True),
        "vehicle": vehicle.name, "driver": driver.name,
        "passengers": [{"passenger_type": "Employee", "employee": person.name,
                        "full_name": person.employee_name} for person in (actual, absent)]}).insert().submit()
    trip = frappe.get_doc("Vehicle Trip", fleet_api.make_trip(request.name))
    trip.submit()
    fleet_api.start_trip(trip.name)
    fleet_api.return_trip(trip.name, 120, 0)
    frappe.get_doc("Vehicle Log", fleet_api.make_log(trip.name)).submit()
    fleet_api.close_trip(trip.name)
    trip.reload()
    actual_row = next(row for row in trip.passengers if row.employee == actual.name)
    fleet_api.confirm_passengers(trip.name, [actual_row.name])
    assert fleet_api.request_feedback(trip.name)["created"] == 1
    assert fleet_api.request_feedback(trip.name)["existing"] == 1
    assert frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": actual.name})
    for person in (absent, outsider):
        assert not frappe.db.exists("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": person.name})
    frappe.clear_cache()
    frappe.db.commit()


def prepare_web_presentation():
    """Dedicated synthetic form and portal presentation settings on CI only."""
    if (frappe.local.site != "qorg-ci.localhost"
        or not frappe.conf.get("qorg_isolated_runtime_tests")
        or not frappe.conf.get("allow_tests")
        or frappe.session.user != "Administrator"):
        raise RuntimeError("Portal fixtures are restricted to isolated CI.")
    from frappe.utils.password import update_password

    password = os.environ["QORG_CI_ROLE_PASSWORD"]
    for language in ("en", "ar"):
        email = f"ci-uat-web-{language}@example.com"
        user = frappe.get_doc("User", email) if frappe.db.exists("User", email) else frappe.new_doc("User")
        user.update({"email": email, "first_name": "CI Portal", "enabled": 1,
                     "user_type": "Website User", "send_welcome_email": 0, "language": language})
        if frappe.db.exists("Role", "External Applicant"):
            user.set("roles", [{"role": "External Applicant"}])
        user.save()
        update_password(email, password)
        frappe.clear_cache(user=email)
    frappe.db.set_single_value("Website Settings", "qorg_enable_enhanced_web_form_design", 1)
    frappe.db.set_single_value("Website Settings", "qorg_opportunity_portal_enabled", 1)
    for route, values in (
        ("external-profile-form", {"qorg_web_form_design_mode": "Enhanced Design",
          "qorg_web_form_max_content_width_override": 980,
          "qorg_web_form_sticky_actions_mode": "Enable", "qorg_web_form_header_style_override": "Hero"}),
        ("supplier-registration", {"qorg_web_form_design_mode": "Standard Frappe Design"}),
    ):
        name = frappe.db.get_value("Web Form", {"route": route}, "name")
        frappe.db.set_value("Web Form", name, values)
        frappe.clear_document_cache("Web Form", name)
    frappe.clear_cache()
    frappe.db.commit()
