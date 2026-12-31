"""Verify the physical verification action groups without a Frappe server."""
from pathlib import Path
import shutil
import subprocess
import unittest


class VerificationActionsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is required for JS regression")
    def test_snapshot_action_is_direct_and_keeps_draft_gate(self):
        path = Path(__file__).resolve().parents[1] / "qorg/doctype/physical_verification/physical_verification.js"
        code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");
let handlers, calls = [], buttons = [], confirmCallback;
const frappe = {
    ui: {form: {on: (_, h) => handlers = h}},
    confirm: (_, callback) => confirmCallback = callback,
    call: opts => { calls.push(opts); return Promise.resolve({message: null}); },
    model: {can_create: () => true, can_read: () => false},
};
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), {
    frappe, __: x => x, flt: x => Number(x) || 0
});
const frm = {
    doc: {name: "PV-TEST", docstatus: 0, snapshot_locked: 0},
    is_new: () => false,
    add_custom_button: (label, handler, group) => buttons.push({label, handler, group}),
    set_df_property: () => {}, reload_doc: () => {}
};
handlers.refresh(frm);
assert.equal(buttons.length, 1);
assert.equal(buttons[0].label, "Load Snapshot");
assert.equal(buttons[0].group, undefined);
buttons[0].handler();
assert.equal(calls.length, 0);
confirmCallback();
assert.equal(calls[0].method, "qorg.qorg.inventory_asset_custody.verification_service.load_snapshot");
assert.equal(calls[0].args.name, "PV-TEST");
buttons = [];
frm.doc.snapshot_locked = 1;
handlers.refresh(frm);
assert.equal(buttons.length, 0);
frm.doc.docstatus = 1;
frm.doc.snapshot_digest = "test";
frm.doc.items = [{record_type: "Stock Item", variance_qty: 1}];
handlers.refresh(frm);
assert.equal(buttons.length, 1);
assert.equal(buttons[0].label, "Open or Create Draft Reconciliation");
assert.equal(buttons[0].group, "Create");
"""
        subprocess.run(["node", "-e", code, str(path)], check=True, capture_output=True, text=True)
