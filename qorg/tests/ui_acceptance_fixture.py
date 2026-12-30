"""Synthetic browser acceptance data; never run against any other site."""
import os
import frappe

SUBJECT = "CI Browser Acceptance Task"
OTHER_SUBJECT = "CI Browser Excluded Task"
METRIC_LABEL = "CI Filtered Task Count"
ACTION_LABEL = "CI Open Tasks"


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

    for subject in (SUBJECT, OTHER_SUBJECT):
        if not frappe.db.exists("Task", {"subject": subject}):
            frappe.get_doc({"doctype": "Task", "subject": subject}).insert()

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
