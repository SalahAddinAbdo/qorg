const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

async function testRuntime(blockReads) {
    const props = new Map(), elements = new Map(), callbacks = [], mediaListeners = [];
    const root = {dataset:{}, style:{setProperty:(k,v)=>props.set(k,v),removeProperty:k=>props.delete(k)}};
    const old = {font_family:'"Old Font"',font_stylesheet_url:'https://example.test/old.css',
        user_theme_mode:'Automatic', theme:{primary_color:'#111111'}};
    const fresh = {font_family:null,font_stylesheet_url:null,primary_color:'#123456',
        user_theme_mode:'Automatic',theme:{primary_color:'#123456',secondary_color:'#abcdef',sizes:{workspace_widget_hover_lift:0}}};
    let link, requests=0;
    const media = {matches:false,addEventListener:(event,fn)=>mediaListeners.push(fn)};
    const head = {append(el){if(el.rel==='stylesheet')link=el;else elements.set(el.id,el);},appendChild(el){this.append(el);return el;}};
    const document = {documentElement:root,head,body:{dataset:{},classList:{contains:()=>false}},
        querySelector:s=>s==='link[data-qorg-ui-font]'?link:null,querySelectorAll:()=>[],
        getElementById:id=>elements.get(id),createElement:()=>({dataset:{},remove(){if(link===this)link=null;}})};
    const frappe={after_ajax:fn=>callbacks.push(fn),call:async()=>{requests++;return {message:fresh};}};
    const window={frappe,location:{pathname:'/login'},history:{},matchMedia:()=>media,
        addEventListener(){},setTimeout(){}};
    const ctx={window,document,frappe,console,localStorage:{
        getItem(){if(blockReads)throw Error('blocked');return JSON.stringify(old);},
        setItem(){throw Error('quota');},removeItem(){throw Error('blocked');}},
        requestAnimationFrame(){},cancelAnimationFrame(){},clearTimeout(){},MutationObserver:class{observe(){}},
        queueMicrotask};
    vm.runInNewContext(source('public/js/qorg_ui_tokens.js'),ctx);
    vm.runInNewContext(source('public/js/qorg_theme_runtime.js'),ctx);
    if(!blockReads){assert.equal(props.get('--qorg-font-family'),'"Old Font"');assert.ok(link);}
    callbacks.forEach(fn=>fn());
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(requests,1,'both consumers share one configuration request');
    assert.equal(props.get('--primary-color'),'#123456');
    assert.equal(props.has('--qorg-font-family'),false);
    assert.equal(link==null,true);
    assert.ok(elements.get('qorg-theme-runtime').textContent.includes('--qorg-brand-primary:#123456'));
    assert.equal(root.dataset.qorgThemeMode,'light');
    media.matches=true;
    mediaListeners.forEach(fn=>fn());
    assert.equal(root.dataset.qorgThemeMode,'dark');
}

function testSettingsSave() {
    const removed=[], handlers=[];
    let reloaded=0;
    const storage={removeItem(key){removed.push(key);throw Error('blocked');}};
    vm.runInNewContext(source('qorg/doctype/design_system_settings/design_system_settings.js'),{
        frappe:{ui:{form:{on:(name,events)=>{if(name==='Design System Settings')handlers.push(events);}}},show_alert(){}},
        __:s=>s,localStorage:storage,sessionStorage:storage,window:{setTimeout:fn=>fn(),location:{reload(){reloaded++;}}}
    });
    handlers.find(h=>h.after_save).after_save();
    assert.ok(removed.includes('qorg-ui-tokens-v1.2.2'));
    assert.ok(removed.includes('qorg-theme-runtime-v1.5'));
    assert.equal(reloaded,1);
}
(async()=>{await testRuntime(false);await testRuntime(true);testSettingsSave();console.log('Theme configuration, storage failure, font reset and automatic mode passed');})()
    .catch(e=>{console.error(e);process.exitCode=1;});
