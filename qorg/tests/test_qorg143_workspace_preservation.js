// Executes the production JS against small DOM/RPC doubles, without changing its public API.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = name => fs.readFileSync(path.join(__dirname, '../public/js', name), 'utf8');

async function main() {
    const workspaceCode = source('workspace_presentation_v239.js');
    let captured = '', requests = 0, pending = null, route = ['Workspaces', 'Management Overview'];
    const host = {isConnected:true, insertAdjacentHTML:(_, html) => {captured = html;}};
    const ctx = {
        window:{addEventListener(){}}, location:{pathname:'/desk'}, 
        document:{readyState:'loading', body:{}, getElementById:()=>null, querySelectorAll:()=>[], addEventListener(){}},
        MutationObserver:class {observe(){}}, clearTimeout(){}, requestAnimationFrame(){},
        frappe:{get_route:()=>route, utils:{escape_html:s=>s,icon:()=>''}, router:{on(){}},
            call:()=>{requests++; return pending || Promise.resolve({message:{value:requests}});}},
        __:s=>s,
    };
    const exposedWorkspace = workspaceCode.replace(/\}\)\(\);\s*$/, 'window.test = {mount, request, schedule};})();');
    assert.notEqual(exposedWorkspace, workspaceCode);
    vm.runInNewContext(exposedWorkspace, ctx);
    const api=ctx.window.test;
    const first=await api.request(0);
    assert.equal((await api.request(0)).value, first.value);
    assert.equal(requests,1,'cache remains within the current visit');
    api.schedule();
    assert.equal((await api.request(1)).value,2,'revisiting refreshes source data');
    api.schedule();
    let finish;
    pending=new Promise(resolve=>{finish=resolve;});
    const old=api.request(2);
    api.schedule();
    finish({message:{value:999}});
    assert.equal(await old,null,'late response cannot repopulate current route cache');
    pending=null;
    assert.notEqual((await api.request(3)).value,999);
    api.mount(host,{title:'Management Overview',metrics:[
        {value:0,label:'True zero',unavailable:false},
        {value:0,label:'Unavailable count',unavailable:true}
    ]});
    assert.ok(captured.includes('<strong>0</strong><span>True zero</span>'));
    assert.ok(captured.includes('<strong>Unavailable</strong><span>Unavailable count</span>'));
    assert.ok(captured.includes('class="qorg-wp-header"'));
    assert.ok(captured.includes('class="qorg-wp-metric"'));

    // Execute the existing configured-data-view block, including actual chart and
    // list rendering. A collection with chainable methods is sufficient to catch
    // wrong-scope references and record insertion counts in the production block.
    const pagesCode = source('experience_page_components.js');
    const start=pagesCode.indexOf('        const content = ordered.filter');
    const end=pagesCode.indexOf('        // Configured My Work',start);
    assert.ok(start>=0 && end>start);
    let recordAppends=0, labelled=0;
    class Node {
        constructor(markup='', length=1) {this.markup=markup;this.length=length;this[0]={};}
        attr(key,value){if(this.markup.includes('experience-content-widgets') && key==='aria-label' && value==='Data views')labelled++;return this;}
        addClass(){return this;} text(){return this;} css(){return this;} on(){return this;} prop(){return this;}
        append(node){if(this.markup.includes('experience-record-list-item') && node?.markup.includes('experience-record-open'))recordAppends++;return this;}
        appendTo(node){node.append(this);return this;}
        find(){return new Node('',0);} children(){return new Node('',0);} first(){return this;} last(){return this;}
        after(){return this;} before(){return this;}
    }
    const ordered=[
        {content_type:'Chart',label:'Task status',rows:[{label:'Open',value:2}]},
        {content_type:'List',label:'My tasks',rows:[{name:'T1',doctype:'Task',route:['Form','Task','T1'],status:'Open'}]},
        {content_type:'Chart',label:'Empty chart',rows:[],placement:'After Main Content'},
    ];
    vm.runInNewContext(pagesCode.slice(start,end),{ordered,$:s=>new Node(s),__:s=>s,root:new Node(),header:new Node('header'),frappe:ctx.frappe});
    assert.equal(recordAppends,1,'one Open button per record');
    assert.equal(labelled,3,'every configured data view runs without an undefined section');
    console.log('workspace refresh, unavailable values, existing header, chart/list rendering assertions passed');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
