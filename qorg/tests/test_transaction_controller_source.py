"""Regression: linked budget queries must not capture a stale project."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_budget_queries_resolve_current_project_at_search_time():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the client-controller regression.")
    path = Path(__file__).resolve().parents[1] / "public/js/transaction_controller.js"
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
global.window = {};
global.locals = { Row: { row: {} } };
const field = (fieldname, fieldtype, options) => ({fieldname, fieldtype, options});
const rowMeta = {fields: [field("budget_line", "Link", "Budget Line")]};
const headerMeta = {fields: [
    field("custom_project", "Link", "Project"),
    field("custom_budget_line", "Link", "Budget Line"),
    field("items", "Table", "Row"),
]};
const meta = {
    Row: rowMeta,
    "Budget Line": {fields: [field("project", "Link", "Project")]},
};
global.frappe = {
    boot: {},
    get_meta: (name) => meta[name],
    scrub: (s) => s,
    model: {with_doctype: async () => {}},
    ui: {form: {on: () => {}}},
};
const gridField = {};
const queries = {};
const frm = {
    doctype: "Material Request",
    meta: headerMeta,
    doc: {items: [], custom_project: ""},
    fields_dict: {items: {grid: {get_field: () => gridField}}},
    set_query: (name, callback) => { queries[name] = callback; },
};
eval(fs.readFileSync(process.argv[1], "utf8"));
(async () => {
    await window.qorg_initialize_transaction_controller(frm);
    const header = queries.custom_budget_line;
    const row = () => gridField.get_query(frm.doc, "Row", "row");
    const noProject = {filters: {name: "__qorg_project_required__"}};
    assert.deepEqual(header(), noProject);
    assert.deepEqual(row(), noProject);
    // Deliberately do not fire any form event: a link query must read the
    // actual current project, not rely on refresh/event ordering.
    for (const project of ["PROJECT-A", "PROJECT-B"]) {
        frm.doc.custom_project = project;
        assert.deepEqual(header(), {filters: {project}});
        assert.deepEqual(row(), {filters: {project}});
    }
    frm.doc.custom_project = "";
    assert.deepEqual(header(), noProject);
    assert.deepEqual(row(), noProject);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run([node, "-e", script, str(path)], check=True)
