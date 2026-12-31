"""Focused regression tests for cancelled and partial evidence."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
SRC=Path(__file__).resolve().parents[1]/'journey_evidence.py'

def load():
    fake=SimpleNamespace(db=SimpleNamespace(),has_permission=lambda *args:True)
    prior=sys.modules.get('frappe');sys.modules['frappe']=fake
    try:
        # Stub metrics imported by the evidence module.
        import types
        module_key='qorg.qorg.experience.journey_metrics'
        original=sys.modules.get(module_key)
        sys.modules[module_key]=types.SimpleNamespace(get_document_metrics=lambda *args:{},completion_from_metrics=lambda *args:None)
        try:
            spec=importlib.util.spec_from_file_location('isolated_evidence_summary',SRC)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        finally:
            if original is None:sys.modules.pop(module_key,None)
            else:sys.modules[module_key]=original
    finally:
        if prior is None:sys.modules.pop('frappe',None)
        else:sys.modules['frappe']=prior
    return module

def test_cancelled_never_counts_as_completed():
    m=load()
    assert m.summarize_evidence([{'state':'cancelled'}])=='cancelled'
    assert m.summarize_evidence([{'state':'completed'},{'state':'cancelled'}])=='partial'
    assert m.summarize_evidence([{'state':'completed'},{'state':'cancelled'}],'All Linked Documents')=='partial'

def test_any_and_saved_policies():
    m=load()
    assert m.summarize_evidence([{'state':'completed'},{'state':'active'}],'Any Linked Document')=='completed'
    assert m.summarize_evidence([{'state':'active'}],'Saved Document')=='completed'
    assert m.summarize_evidence([{'state':'cancelled'}],'Saved Document')=='cancelled'
    assert m.summarize_evidence([])=='available'


class TaskRoot(dict):
    doctype = "Task"


def test_project_task_stage_counts_all_readable_tasks():
    m = load()
    project = SimpleNamespace(doctype="Project")
    rows = [{"name": f"TASK-{i}", "status": "Completed"} for i in range(20)]
    rows.append({"name": "TASK-older", "status": "Open", "workflow_state": "Approved"})
    def get_list(doctype, **kwargs):
        assert doctype == "Task"
        assert kwargs["filters"] == {"project": "PROJECT-1"}
        assert kwargs["limit_page_length"] == 0
        return rows
    m.frappe.get_list = get_list
    result = m.resolve_project_task_stage(project, "PROJECT-1")
    assert result["state"] == "partial"
    assert result["count"] == 21
    assert len(result["evidence"]) == 20
    rows[-1]["status"] = "Completed"
    assert m.resolve_project_task_stage(project, "PROJECT-1")["state"] == "completed"


def test_task_stage_uses_native_status_for_current_task():
    m = load()
    task = TaskRoot(name="TASK-1", status="Open", workflow_state="Approved")
    assert m.resolve_project_task_stage(task, None)["state"] == "active"
    task["status"] = "Completed"
    assert m.resolve_project_task_stage(task, None)["state"] == "completed"
    task["status"] = "Cancelled"
    assert m.resolve_project_task_stage(task, None)["state"] == "cancelled"


def test_task_stage_respects_read_permissions():
    m = load()
    m.frappe.has_permission = lambda *args: False
    project = SimpleNamespace(doctype="Project")
    assert m.resolve_project_task_stage(project, "PROJECT-1") == {
        "state": "available", "count": 0, "evidence": [],
    }


def test_builtin_task_policy_reconciliation_is_narrow_and_idempotent():
    fake = SimpleNamespace(utils=SimpleNamespace(cint=int))
    prior = {key: sys.modules.get(key) for key in ("frappe", "frappe.utils")}
    sys.modules["frappe"] = fake
    sys.modules["frappe.utils"] = fake.utils
    try:
        spec = importlib.util.spec_from_file_location(
            "isolated_journey_provisioning", SRC.with_name("journey_provisioning.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for key, value in prior.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value
    task = SimpleNamespace(stage_key="task", document_type="Task", completion_policy="Saved Document")
    other = SimpleNamespace(stage_key="project", document_type="Project", completion_policy="Saved Document")
    saves = []
    doc = SimpleNamespace(
        get=lambda key: [task, other], flags=SimpleNamespace(),
        save=lambda **kwargs: saves.append(kwargs),
    )
    module._reconcile_builtin_task_policy(doc, "other_route")
    assert not saves
    module._reconcile_builtin_task_policy(doc, "project_lifecycle")
    module._reconcile_builtin_task_policy(doc, "project_lifecycle")
    assert task.completion_policy == "Workflow or Status"
    assert other.completion_policy == "Saved Document"
    assert saves == [{"ignore_permissions": True}]
