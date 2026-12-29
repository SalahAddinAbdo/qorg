const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
let handler, roles = ["HR User"], buttons = [];
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../public/js/employee_time_permission.js"), "utf8"), {
    frappe: {session:{user:"hr@example.test"},user:{has_role:r=>roles.includes(r)},ui:{form:{on:(name,events)=>handler=events}}},
    __:x=>x,
});
const frm = {doc:{docstatus:1, workflow_state:"Draft", reconciliation_status:"Pending"},add_custom_button:name=>buttons.push(name)};
handler.refresh(frm);
assert.ok(buttons.includes("Reconcile"), "submitted without workflow may reconcile");
frm.doc.reconciliation_status = "Matched"; buttons=[];
handler.refresh(frm);
assert.ok(!buttons.includes("Reconcile"), "completed reconciliation is not offered again");
frm.doc.reconciliation_status = "Pending"; roles=[]; buttons=[];
handler.refresh(frm);
assert.equal(buttons.length,0,"unprivileged user sees no HR actions");
console.log("Time permission reconciliation UI state and role checks passed");
// Historical workflow text is not an operational closure after migration.
roles=["HR User"]; buttons=[]; frm.doc.permission_status="Reconciliation Pending"; frm.doc.workflow_state="Closed";
handler.refresh(frm);
assert.ok(buttons.includes("Reconcile"));
frm.doc.permission_status="Closed"; buttons=[];
handler.refresh(frm);
assert.ok(!buttons.includes("Reconcile"));
