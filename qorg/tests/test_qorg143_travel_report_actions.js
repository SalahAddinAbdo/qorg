"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const calls = [], routes = [], messages = [], prompts = [];
let options = [], handlers;
const frappe = {
    ui: {form: {on: (_, h) => { handlers = h; }}},
    call: args => {
        calls.push(args);
        if (args.method.endsWith("get_claim_options")) args.callback({message: options});
        else if (args.method.endsWith("make_claim")) args.callback({message: "EC-1"});
    },
    prompt: (fields, callback) => prompts.push({fields, callback}),
    msgprint: message => messages.push(message),
    set_route: (...args) => routes.push(args)
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../public/js/travel_report.js"), "utf8"),
    {frappe, __: x => x});
const buttons = {};
const frm = {doc:{name:"REP-1",travel_request:"TR-1",docstatus:1},
    add_custom_button: (label, action) => { buttons[label] = action; }};
handlers.refresh(frm);
options = [{currency:"USD"},{currency:"EUR"},{currency:"EUR"}];
buttons["Expense Claim"]();
assert.equal(prompts[0].fields[0].options, "USD\nEUR");
assert.equal(calls.length, 1);
prompts[0].callback({currency:"EUR"});
assert.equal(calls[1].args.currency,"EUR");
assert.equal(calls[1].args.report,"REP-1");
assert.equal(calls[1].args.name,"TR-1");
assert.equal(routes[0][2],"EC-1");
options = [{currency:"USD",exists:true}];
buttons["Expense Claim"]();
assert.equal(calls[3].args.currency,"USD");
options = [];
buttons["Expense Claim"]();
assert.equal(messages[0],"No eligible currency amount remains.");
frm.doc.docstatus=0;
const draftButtons={};
handlers.refresh({...frm,add_custom_button:(label,action)=>{draftButtons[label]=action;}});
assert.equal(Object.keys(draftButtons).length,0);
console.log("Travel report currency selection, existing claims, empty options and draft actions passed");
