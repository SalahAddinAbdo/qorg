import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOTS = [path / "workspace" for path in ROOT.iterdir() if (path / "workspace").is_dir()]


def workspace_docs():
    return [json.loads(path.read_text()) for workspace_root in WORKSPACE_ROOTS for path in workspace_root.glob("*/*.json")]


def test_workspace_modules_are_professional_and_unique():
    docs = workspace_docs()
    assert len(docs) == 9
    assert len({doc["module"] for doc in docs}) == len(docs)
    assert all("QOrg" not in doc["title"] for doc in docs)
    assert all(doc["public"] and not doc["is_hidden"] for doc in docs)
    assert all(doc["icon"] for doc in docs)


def test_cards_have_at_most_six_links_and_no_numeric_suffixes():
    for doc in workspace_docs():
        count = 0
        label = None
        for row in doc["links"]:
            if row["type"] == "Card Break":
                if label is not None:
                    assert count <= 6, (doc["name"], label, count)
                label = row["label"]
                assert not label.endswith((" 1", " 2", " 3"))
                assert not any(token in label for token in ("— Core", "— Operations", "— Controls", "— Monitoring", "— Analysis"))
                count = 0
            else:
                count += 1
        if label is not None:
            assert count <= 6, (doc["name"], label, count)


def test_workspace_links_resolve_to_shipped_doctypes_or_reports():
    doctypes = {
        json.loads(p.read_text()).get("name")
        for p in ROOT.glob("**/doctype/*/*.json")
        if json.loads(p.read_text()).get("doctype") == "DocType"
    }
    reports = {
        json.loads(p.read_text()).get("name")
        for p in ROOT.glob("**/report/*/*.json")
        if json.loads(p.read_text()).get("doctype") == "Report"
    }
    for doc in workspace_docs():
        for row in doc["links"]:
            if row["type"] != "Link":
                continue
            target = doctypes if row["link_type"] == "DocType" else reports
            assert row["link_to"] in target, (doc["name"], row["link_to"])


def test_content_references_declared_cards_and_shortcuts():
    for doc in workspace_docs():
        blocks = json.loads(doc["content"])
        card_names = {r["label"] for r in doc["links"] if r["type"] == "Card Break"}
        shortcut_names = {r["label"] for r in doc["shortcuts"]}
        for block in blocks:
            if block["type"] == "card":
                assert block["data"]["card_name"] in card_names
            elif block["type"] == "shortcut":
                assert block["data"]["shortcut_name"] in shortcut_names
            else:
                raise AssertionError(block["type"])


def test_legacy_workspace_patch_deletes_superseded_records():
    source=(ROOT/"qorg"/"patches"/"v6_7"/"retire_legacy_workspaces.py").read_text()
    assert 'frappe.delete_doc("Workspace", name' in source
    assert '"is_hidden"' not in source


def test_replacement_workspace_is_not_deleted_by_legacy_patch():
    source=(ROOT/"qorg"/"patches"/"v6_7"/"retire_legacy_workspaces.py").read_text()
    legacy_tuple=source.split("LEGACY_WORKSPACES = (",1)[1].split(")",1)[0]
    assert '"Inventory and Assets"' not in legacy_tuple


def test_every_modules_txt_entry_has_importable_python_package():
    modules = [line.strip() for line in (ROOT / "modules.txt").read_text().splitlines() if line.strip()]
    for module in modules:
        slug = module.lower().replace(" ", "_")
        assert (ROOT / slug / "__init__.py").is_file(), (module, slug)

def test_each_workspace_is_stored_below_its_declared_module():
    for workspace_root in WORKSPACE_ROOTS:
        module_slug = workspace_root.parent.name
        for path in workspace_root.glob("*/*.json"):
            doc = json.loads(path.read_text())
            assert doc["module"].lower().replace(" ", "_") == module_slug, path


def test_each_domain_has_a_standard_v16_sidebar_and_desktop_icon():
    docs = workspace_docs()
    modules = {doc["module"]: doc for doc in docs}
    sidebar_files = list((ROOT / "workspace_sidebar").glob("*.json"))
    icon_files = list((ROOT / "desktop_icon").glob("*.json"))
    assert len(sidebar_files) == len(modules) == 9
    assert len(icon_files) == len(modules) == 9
    for path in sidebar_files:
        sidebar = json.loads(path.read_text())
        assert sidebar["name"] in modules
        assert sidebar["module"] == sidebar["name"]
        assert sidebar["items"][0]["label"] == "Home"
        assert sidebar["items"][0]["link_type"] == "Workspace"
        assert sidebar["items"][0]["link_to"] == modules[sidebar["module"]]["name"]
        assert any(row["type"] == "Section Break" for row in sidebar["items"])
        assert any(row["child"] == 1 for row in sidebar["items"])
    for path in icon_files:
        icon = json.loads(path.read_text())
        assert icon["name"] in modules
        assert icon["link_type"] == "Workspace Sidebar"
        assert icon["link_to"] == icon["name"]
        assert icon["standard"] == 1 and not icon["hidden"]


def test_legacy_single_navigation_shell_is_removed():
    assert not (ROOT / "workspace_sidebar" / "q_org.json").exists()
    assert not (ROOT / "desktop_icon" / "q_org.json").exists()
    patches = (ROOT / "patches.txt").read_text()
    assert "qorg.qorg.patches.v6_7.replace_legacy_navigation_shell" in patches
