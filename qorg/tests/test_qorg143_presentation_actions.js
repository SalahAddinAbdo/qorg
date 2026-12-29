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
