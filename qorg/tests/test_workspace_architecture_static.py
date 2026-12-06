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
        chart_names = {r["chart_name"] for r in doc.get("charts", [])}
        number_card_names = {r["number_card_name"] for r in doc.get("number_cards", [])}
        for block in blocks:
            if block["type"] == "card":
                assert block["data"]["card_name"] in card_names
            elif block["type"] == "shortcut":
                assert block["data"]["shortcut_name"] in shortcut_names
            elif block["type"] == "chart":
                assert block["data"]["chart_name"] in chart_names
            elif block["type"] == "number_card":
                assert block["data"]["number_card_name"] in number_card_names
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



def test_each_domain_has_module_local_sidebar():
    docs=workspace_docs()
    for doc in docs:
        slug=doc["module"].lower().replace(" ", "_")
        path=ROOT/slug/"sidebar"/slug/f"{slug}.json"
        assert path.is_file(), path
        sidebar=json.loads(path.read_text())
        assert sidebar["module"]==doc["module"]
        assert sidebar["items"][0]["label"]=="Home"
        assert sidebar["items"][0]["link_to"]==doc["name"]
        assert any(row["type"]=="Section Break" for row in sidebar["items"])
        assert any(row["child"]==1 for row in sidebar["items"])

def test_desktop_icons_use_folder_and_child_hierarchy():
    icons=[json.loads(p.read_text()) for p in (ROOT/"desktop_icon").glob("*.json")]
    folders=[x for x in icons if x["icon_type"]=="Folder"]
    children=[x for x in icons if x["icon_type"]=="Link"]
    assert len(folders)==9
    assert len(children)==9
    folder_names={x["name"] for x in folders}
    assert all(not x["parent_icon"] for x in folders)
    assert all(x["parent_icon"] in folder_names for x in children)
    assert all(x["link_type"]=="Workspace Sidebar" for x in children)

def test_obsolete_central_sidebars_and_qorg_navigation_are_removed():
    assert not (ROOT/"workspace_sidebar").exists()
    assert not (ROOT/"qorg"/"sidebar").exists()
    assert not any(x.get("name")=="Q Org" for x in [json.loads(p.read_text()) for p in (ROOT/"desktop_icon").glob("*.json")])
    patches=(ROOT/"patches.txt").read_text()
    assert "qorg.qorg.patches.v6_7.rebuild_frappe16_navigation" in patches

def test_qorg_remains_technical_only_until_controllers_are_migrated():
    modules=(ROOT/"modules.txt").read_text().splitlines()
    assert "QOrg" in modules
    navigation=(ROOT/"qorg"/"enterprise_foundation"/"navigation.py").read_text()
    assert '"Module Def", "QOrg"' in navigation
    assert '"hidden", 1' in navigation
    hooks=(ROOT/"hooks.py").read_text()
    assert '"name": "qorg"' in hooks
    assert '"route": "/desk/management/management-overview"' in hooks
    assert '"logo": "/assets/qorg/images/qorg_project_cycle.png"' in hooks
    assert "provision_frappe16_navigation" not in hooks


def test_navigation_rebuild_avoids_stale_document_updates():
    source=(ROOT/"qorg"/"enterprise_foundation"/"navigation.py").read_text()
    assert 'frappe.db.delete("Desktop Icon"' in source
    assert 'frappe.clear_document_cache("Desktop Icon")' in source
    assert '.insert(ignore_permissions=True' in source
    assert '.save(ignore_permissions=True)' not in source
    assert '0 if values.get("icon_type") == "Folder" else 1' in source


def test_desktop_icon_filename_matches_document_name():
    for path in (ROOT/"desktop_icon").glob("*.json"):
        doc=json.loads(path.read_text())
        expected=doc["name"].lower().replace(" ", "_")+".json"
        assert path.name==expected, (path.name, doc["name"], expected)

def test_navigation_is_not_recreated_in_after_migrate():
    hooks=(ROOT/"hooks.py").read_text()
    assert "navigation.provision_frappe16_navigation" not in hooks


def test_app_launcher_is_present_without_legacy_qorg_desktop_icon():
    hooks=(ROOT/"hooks.py").read_text()
    assert "add_to_apps_screen = [" in hooks
    assert '"name": "qorg"' in hooks
    assert '"title": "QOrg"' in hooks
    assert '"route": "/desk/management/management-overview"' in hooks
    assert not (ROOT/"desktop_icon"/"q_org.json").exists()
    assert (ROOT/"public"/"images"/"qorg_project_cycle.png").is_file()


def test_qorg_uses_current_sidebar_doctype():
    paths=list(ROOT.glob("*/sidebar/*/*.json"))
    assert len(paths)==9
    for path in paths:
        doc=json.loads(path.read_text())
        assert doc["doctype"]=="Sidebar"
        assert doc["app"]=="qorg" and doc["standard"]==1
        assert doc["name"]==doc["module"]
        assert doc["items"][0]["label"]=="Home"
        assert doc["items"][0]["link_type"]=="Workspace"
        for i,row in enumerate(doc["items"]):
            assert row["doctype"]=="Sidebar Item"
            if row["type"]=="Section Break":
                assert row["child"]==0 and row["indent"]==1 and row["keep_closed"]==1
                assert i+1<len(doc["items"]) and doc["items"][i+1]["child"]==1
            elif row.get("child"):
                assert row["indent"]==0 and row["icon"] is None


def test_boot_does_not_override_framework_sidebars():
    source=(ROOT/"qorg"/"enterprise_foundation"/"boot.py").read_text()
    assert "module_sidebars" not in source
    assert "Workspace Sidebar" not in source
    assert "_restore_qorg_module_sidebars" not in source


def test_modern_sidebars_are_curated_unique_and_icon_complete():
    for path in ROOT.glob("*/sidebar/*/*.json"):
        doc=json.loads(path.read_text())
        rows=doc["items"]
        assert 2 <= len(rows) <= 24, (doc["name"], len(rows))
        keys=[]
        for row in rows:
            if row["type"]=="Link" and row.get("link_to"):
                key=(row["link_type"], row["link_to"])
                assert key not in keys, (doc["name"], key)
                keys.append(key)
            if row["type"]=="Section Break" or not row.get("child"):
                assert row.get("icon"), (doc["name"], row["label"])
            else:
                assert row.get("icon") is None, (doc["name"], row["label"])
        top_links=[r for r in rows if r["type"]=="Link" and not r.get("child")]
        assert len(top_links) <= 6, (doc["name"], len(top_links))
