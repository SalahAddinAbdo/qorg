const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

async function testRuntime(blockReads) {
    const props = new Map(), elements = new Map(), callbacks = [], mediaListeners = [];
    const root = {dataset:{}, style:{setProperty:(k,v)=>props.set(k,v),removeProperty:k=>props.delete(k)}};
    const old = {font_family:'"Old Font"',font_stylesheet_url:'https://example.test/old.css',
        user_theme_mode:'Automatic', theme:{primary_color:'#111111'}};
    const fresh = {font_family:null,font_stylesheet_url:null,primary_color:'#123456',
        user_theme_mode:'Automatic',font_size_h5:21,font_size_h6:17,
        theme:{primary_color:'#123456',secondary_color:'#abcdef',
            sizes:{workspace_widget_hover_lift:0,native_surface_shadow:9,desk_field_height:35,web_field_height:47},
            colors:{journey_completed_color:'#098765',journey_partial_color:'#223344',journey_returned_color:'#334455',journey_blocked_color:'#445566',desk_light_text:'#101010',desk_dark_text:'#eeeeee',web_light_text:'#202020',web_dark_text:'#dddddd'}}};
    // Every visible Desk/Web, menu, sidebar and journey color must be emitted
    // from the saved setting with the exact name consumed by theme styles.
    const schema=JSON.parse(source('qorg/doctype/design_system_settings/design_system_settings.json'));
    const themeColors=schema.fields.filter(f=>f.fieldtype==='Color'&&!f.hidden&&
        /^(desk_light_|desk_dark_|web_light_|web_dark_|light_sidebar_|dark_sidebar_|light_menu_|dark_menu_|journey_)/.test(f.fieldname));
    for (const [index,field] of themeColors.entries()) if (!(field.fieldname in fresh.theme.colors))
        fresh.theme.colors[field.fieldname]='#'+(0x100000+index).toString(16);
    const service=source('qorg/design_system/service.py');
    const sizeFields=[...service.split('THEME_SIZE_FIELDS = (')[1].split(')')[0].matchAll(/"([a-z_]+)"/g)].map(m=>m[1]);
    const allCSS=fs.readdirSync(path.join(__dirname,'..','public','css')).filter(f=>f.endsWith('.css'))
        .map(f=>source('public/css/'+f)).join('\n');
    for (const [index,name] of sizeFields.entries()) {
        if (!(name in fresh.theme.sizes)) fresh.theme.sizes[name]=index+3;
        assert.ok(allCSS.includes('var(--qorg-'+name.replaceAll('_','-')),name+' needs a CSS consumer');
    }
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
    if(!blockReads){assert.equal(props.get('--qorg-font-family'),'"Old Font"');assert.equal(root.dataset.qorgCustomFont,'1');assert.ok(link);}
    callbacks.forEach(fn=>fn());
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(requests,1,'both consumers share one configuration request');
    assert.equal(props.get('--primary-color'),'#123456');
    assert.equal(props.get('--primary'),'#123456');
    assert.equal(root.dataset.qorgCustomFont,'0');
    assert.equal(props.get('--link-color'),'var(--qorg-link, var(--primary-color))');
    assert.equal(props.has('--qorg-font-family'),false);
    assert.equal(link==null,true);
    const css = elements.get('qorg-theme-runtime').textContent;
    assert.ok(css.includes('--qorg-brand-primary:#123456'));
    for (const {fieldname:name} of themeColors) {
        const key=name.replace(/^(desk_light_|desk_dark_|web_light_|web_dark_|light_|dark_)/,'').replaceAll('_','-');
        assert.ok(css.includes('--qorg-'+key+':'+fresh.theme.colors[name]),name);
    }
    for (const name of sizeFields) {
        const expected=fresh.theme.sizes[name]+(name==='native_surface_shadow'?'':'px');
        assert.ok(css.includes('--qorg-'+name.replaceAll('_','-')+':'+expected),name);
    }
    for (const [state,color] of Object.entries({completed:'#098765',partial:'#223344',returned:'#334455',blocked:'#445566'}))
        assert.ok(css.includes('--qorg-journey-'+state+'-color:'+color),state);
    assert.ok(css.includes('--qorg-native-surface-shadow:9;'));
    assert.ok(!css.includes('--qorg-native-surface-shadow:9px'));
    assert.ok(css.includes('--qorg-desk-field-height:35px'));
    assert.ok(css.includes('--qorg-web-field-height:47px'));
    assert.equal(props.get('--qorg-font-size-h5'),'21px');
    assert.equal(props.get('--qorg-font-size-h6'),'17px');
    assert.equal(props.has('--font-stack'),false);
    const themeCSS = source('public/css/qorg_theme_runtime.css');
    assert.ok(themeCSS.includes('--qorg-runtime-field-height:var(--qorg-web-field-height,44px)'));
    assert.ok(themeCSS.includes('min-height: var(--qorg-runtime-field-height)'));
    const tokenCSS = source('public/css/qorg_ui_tokens.css');
    assert.ok(tokenCSS.includes('.btn-default:not(.experience-queue-action)'));
    assert.ok(tokenCSS.includes('var(--qorg-font-size-h5,'));
    assert.ok(tokenCSS.includes('var(--qorg-font-size-h6,'));
    assert.ok(tokenCSS.includes('html[data-qorg-custom-font="1"] body'));
    assert.ok(tokenCSS.includes('--qorg-control-focus-border: var(--qorg-field-focus'));
    assert.ok(!source('public/css/qorg_native_workspace_experience.css').includes('color: var(--qorg-component-text) !important;'));
    const loginCSS=source('public/scss/qorg_login_experience.bundle.scss');
    const loginJS=source('public/js/qorg_login_experience.bundle.js');
    const portalCSS=source('public/css/qorg_portal.css');
    assert.ok(!/^body \.page-content-wrapper/m.test(loginCSS),'login must not reset every website layout');
    assert.ok(!loginCSS.includes('html:not([data-qorg-login-ready="1"])'),'native login must remain available when disabled or JS fails');
    assert.ok(loginCSS.includes('var(--qorg-web-field-height, 44px)'));
    assert.ok(loginCSS.includes('var(--qorg-button-text, #fff)'));
    assert.ok(loginJS.includes('originalSections].reverse()'));
    assert.ok(loginJS.includes('!AUTH_PATHS.has(location.pathname) || !shell()'));
    assert.ok(!portalCSS.includes('-webkit-text-fill-color: #fff'));
    assert.ok(portalCSS.includes('.qorg-portal .qorg-status-item'));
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
