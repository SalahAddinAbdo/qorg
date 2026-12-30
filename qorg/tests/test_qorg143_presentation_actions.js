const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
let handler, calls = [], dirty = true, fail = false, wait = null;
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../public/js/print_settings.js"),"utf8"), {
    __: x=>x, frappe:{ui:{form:{on:(_name,events)=>handler=events}},
        call:async opts=>{calls.push("apply"); assert.equal(opts.type,"POST"); if(wait) await wait;}}
});
const frm={is_dirty:()=>dirty, save:async()=>{calls.push("save"); if(fail) throw Error("validation"); dirty=false;}, reload_doc:async()=>{calls.push("reload");}};
(async()=>{
    await handler.qorg_apply_formats(frm);
    assert.deepEqual(calls,["save","apply","reload"]);
    calls=[];dirty=true;fail=true;
    await assert.rejects(()=>handler.qorg_apply_formats(frm),/validation/);
    assert.deepEqual(calls,["save"]);assert.equal(frm.__applying_managed_formats,false);
    calls=[];dirty=false;fail=false;
    let done;wait=new Promise(resolve=>done=resolve);
    const pending=handler.qorg_apply_formats(frm);await handler.qorg_apply_formats(frm);
    assert.deepEqual(calls,["apply"]);done();await pending;
    assert.deepEqual(calls,["apply","reload"]);
    console.log("managed print action saves first, preserves failed edits, and rejects duplicate clicks");
})().catch(e=>{console.error(e);process.exitCode=1});

// Regression for the actual Asset Incident form: cancelled or unsaved
// documents cannot offer source-bound creation or communication actions.
let incidentEvents;
let allowRepair = true;
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../qorg/doctype/asset_incident/asset_incident.js"), "utf8"), {
    __: x => x,
    frappe: {
        ui: {form: {on: (_name, events) => {incidentEvents = events;}}},
        model: {can_create: () => allowRepair}
    }
});
function incidentButtons(doc, isNew = false) {
    const buttons = [];
    incidentEvents.refresh({doc, is_new: () => isNew,
        add_custom_button: label => buttons.push(label)});
    return buttons;
}
const active = {docstatus:0,asset:"A",decision:"Repair",responsible_person:"E"};
assert.deepEqual(incidentButtons(active), ["Create Asset Repair","Send Incident Email"]);
assert.deepEqual(incidentButtons({...active,docstatus:2}), []);
assert.deepEqual(incidentButtons(active,true), []);
assert.deepEqual(incidentButtons({...active,decision:"No Action",responsible_person:null}), []);
allowRepair = false;
assert.deepEqual(incidentButtons(active), ["Send Incident Email"]);
console.log("Asset Incident UI actions respect saved state, DocStatus, decision and create permission");
