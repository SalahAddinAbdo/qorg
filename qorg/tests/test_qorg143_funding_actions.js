"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
let workflow = null, handlers, confirm, reloads = 0;
const calls = [];
const frappe = {
    ui: {form: {on: (_, h) => {handlers = h;}}},
    workflow: {get_workflow_name: () => workflow},
    call: opts => {calls.push(opts); opts.callback();},
    confirm: (_, cb) => {confirm = cb;}
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    "../qorg/doctype/funding_agreement/funding_agreement.js"), "utf8"), {frappe, __: x => x});
function form(status, docstatus = 1, perms = [{write:1, submit:1}], dirty = false) {
    const buttons = {};
    handlers.refresh({
        doc:{name:"F-1",status,docstatus}, doctype:"Funding Agreement", perm:perms,
        is_dirty:()=>dirty, set_query:()=>{}, toggle_reqd:()=>{}, set_df_property:()=>{},
        add_custom_button:(name, action)=>{buttons[name]=action;}, reload_doc:()=>{reloads++;}
    });
    return buttons;
}
assert.deepEqual(Object.keys(form("Active")), ["Suspend", "Closeout"]);
form("Active").Suspend();
assert.equal(calls[0].args.status,"Suspended");
assert.equal(reloads, 1);
assert.deepEqual(Object.keys(form("Suspended")), ["Resume"]);
const closing=form("Closing");
assert.deepEqual(Object.keys(closing), ["Resume","Close"]);
closing.Close();
assert.equal(calls.length, 1);
confirm();
assert.equal(calls[1].args.status, "Closed");
assert.equal(reloads, 2);
assert.deepEqual(Object.keys(form("Closed")), []);
assert.deepEqual(Object.keys(form("Active", 0)), []);
assert.deepEqual(Object.keys(form("Active", 1, [{write:1}])), []);
assert.deepEqual(Object.keys(form("Active", 1, [{write:1,submit:1}], true)), []);
workflow="Custom";
assert.deepEqual(Object.keys(form("Active")), []);
console.log("Funding Agreement native actions, permission, document state and workflow guards passed");
