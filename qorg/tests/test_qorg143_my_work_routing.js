// Isolated JS regression of the actual row-selection block; not a browser test.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const text = fs.readFileSync(path.join(__dirname, '../qorg/page/my_work_center/my_work_center.js'), 'utf8');
const start = text.indexOf('        const isAttention = i =>');
const end = text.indexOf('        const selectedCard =', start);
assert.ok(start >= 0 && end > start);
assert.ok(text.includes('const rows = panelRows[group] || [];'));
function run(visible, managed, workSections) {
    return vm.runInNewContext(text.slice(start,end) + '\nJSON.stringify(panelRows)', {
        visible, data: {work_content_managed: managed}, workSections
    });
}
const rows = [
    {action_id:'configured-attention', provider:'a',severity:'normal'},
    {action_id:'configured-responsibility',provider:'b',severity:'critical'},
    {action_id:'more-category',provider:'c',severity:'normal'},
    {action_id:'multiple',source_providers:['b','a'],severity:'normal'}
];
const managed=JSON.parse(run(rows,true,{a:'Needs Attention',b:'My Responsibilities',c:'More Work Categories'}));
assert.deepEqual(managed.attention.map(x=>x.action_id),['configured-attention','multiple']);
assert.deepEqual(managed.responsibility.map(x=>x.action_id),['configured-responsibility','more-category']);
const native=JSON.parse(run(rows,false,{}));
assert.deepEqual(native.attention.map(x=>x.action_id),['configured-responsibility']);
assert.equal(native.responsibility.length,3);
assert.equal(new Set([...managed.attention,...managed.responsibility].map(x=>x.action_id)).size,rows.length);
console.log('5 work-panel routing and partition assertions passed');
