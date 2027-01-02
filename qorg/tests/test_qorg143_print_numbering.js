const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function style() {
    const values = new Map();
    return {
        setProperty: (key, value, priority = "") => values.set(key, [value, priority]),
        getPropertyValue: key => values.get(key)?.[0] || "",
        getPropertyPriority: key => values.get(key)?.[1] || "",
        removeProperty: key => values.delete(key)
    };
}
function node() {
    const classes = new Set();
    return {style: style(), dataset: {}, children: [], classList: {
        add: (...names) => names.forEach(n => classes.add(n)),
        remove: (...names) => names.forEach(n => classes.delete(n)), contains: n => classes.has(n)
    }, getClientRects: () => [{}], getAttribute: () => null, closest: () => null,
    contains: child => child === root || child === sheet,
    appendChild(child) { this.children.push(child); child.remove = () => { this.children = this.children.filter(n => n !== child); }; }};
}
const root = node(), sheet = node();
sheet.getBoundingClientRect = () => ({left:0,top:0,right:400,bottom:200,width:400,height:200});
sheet.style.setProperty("min-height", "85mm");
sheet.style.setProperty("--qorg-letter-footer-height", "9mm", "important");
const html = {dataset: {}, lang: "en", dir: "ltr"};
const oldContext = {dataset: {doctype: "Old Type", printFormat: "Old Format"}};
let route = ["print", "Task", "CI-TASK"], format = "Current Format", printed = 0, pending, rejectRequest;
const location = {pathname: "/desk/print/Task/CI-TASK", href: "https://test.invalid/desk/print/Task/CI-TASK"};
const document = {
    documentElement: html, readyState: "loading", styleSheets: [], body: root,
    addEventListener() {},
    querySelector(selector) { if (selector === "#qorg-browser-print-context") return oldContext; if (selector === ".preview-beta-wrapper iframe") return null; return root; },
    querySelectorAll(selector) {
        if (selector === ".print-format, .print-preview") return [root];
        if (selector === '[data-fieldname="print_format"]') return [{getClientRects:()=>[{}], querySelector:()=>({value:format})}];
        if (selector === ".print-page") return [sheet];
        if (selector === ".qorg-browser-page-number") return sheet.children;
        return [];
    },
    createElement: node
};
const frappe = {get_route: () => route, router: {on() {}}, call: () => new Promise((resolve, reject) => { pending = resolve; rejectRequest = reject; })};
const listeners = new Map();
const window = {frappe, print: () => printed++, addEventListener: (name, cb) => listeners.set(name, cb)};
const ctx = {window, document, location, console, URL, URLSearchParams, setTimeout:()=>0, clearTimeout(){},
    MutationObserver:class {}, requestAnimationFrame:cb=>cb()};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../public/js/browser_print_page_numbering_v3.js"), "utf8"), ctx);
const api = window.qorgBrowserPageNumbering;
const config = {enabled: true, show_first_page: true, language:"Arabic", format:"Page Number of Total",
    position:"Bottom Center", page_size:"A4", page_orientation:"Landscape", page_top_margin:10,
    page_bottom_margin:10, footer_reserve_height:12, footer_gap:3};
(async () => {
    const css = api.physicalPageCSS({...config, show_first_page:false}, api.geometry(config));
    assert.match(css, /@bottom-center/);
    assert.match(css, /counter\(page\).*counter\(pages\)/);
    assert.match(css, /@page :first/);
    const bands = {top:{height:25}, bottom:{height:18}};
    const layout = api.physicalLayout(config, api.geometry(config), bands, true);
    assert.ok(layout.bandHeights.top + layout.bandSpace.top >= 25, "actual header is reserved");
    assert.ok(layout.innerShift >= 24 && layout.bandSpace.bottom > 3, "the number sits inside the footer, not over it");
    const outer = api.physicalLayout({...config,anchor:"Page Edge"}, api.geometry(config), bands, true);
    assert.ok(outer.bandStarts.bottom > outer.padding, "edge number is outside footer");
    const noNumber = api.physicalLayout({...config,enabled:false}, api.geometry(config), bands, false);
    assert.ok(noNumber.bandHeights.top >= 25 && noNumber.bandHeights.bottom >= 18, "letterhead does not depend on numbering");
    assert.match(css, /size:297mm 210mm/);
    assert.match(api.physicalPageCSS({...config, position:"Top Right", anchor:"Above Footer"}, api.geometry(config)), /@top-right/);
    assert.equal(api.context().print_format, "Current Format", "active Desk selection wins over stale markup");
    assert.equal(api.render(config), 1);
    assert.equal(sheet.children[0].textContent, "الصفحة 1 من 1");
    assert.equal(sheet.style.getPropertyValue("min-height"), "190mm");
    assert.equal(sheet.children[0].style.getPropertyValue("bottom"), "15mm");
    assert.equal(api.render({...config, offset_unit:"%", horizontal_offset:10, vertical_offset:-5}), 1, "rerender cannot duplicate numbers");
    assert.equal(sheet.children[0].style.getPropertyValue("--qorg-pn-x"),"40px");
    assert.equal(sheet.children[0].style.getPropertyValue("--qorg-pn-y"),"-10px");
    assert.equal(api.render({enabled:false}), 0);
    assert.equal(sheet.children.length, 0);
    assert.equal(sheet.style.getPropertyValue("min-height"), "85mm");
    assert.equal(sheet.style.getPropertyValue("--qorg-letter-footer-height"), "9mm");
    assert.equal(sheet.style.getPropertyPriority("--qorg-letter-footer-height"), "important");
    const request = api.refresh();
    format = "Other Format";
    pending({message: config});
    assert.equal(await request, 0, "old asynchronous format response cannot render");
    // Same format must query the saved settings again on refresh.
    const second = api.refresh();
    pending({message:config});
    assert.equal(await second, 1);
    // A cancelled request must keep the exact format's last valid policy.
    const interrupted = api.refresh();
    rejectRequest(new TypeError("Failed to fetch"));
    assert.equal(await interrupted, 1);

    const third = api.refresh();
    pending({message:{...config,enabled:false}});
    assert.equal(await third, 0);
    route = ["Form","Task","CI-TASK"];
    location.pathname = "/desk/task/CI-TASK";
    window.print();
    assert.equal(printed, 1, "non-print Desk page keeps its native print call");
    window.parent = {frappe:{get_route:()=>["print","Task","CI-TASK"]}};
    location.href = "about:srcdoc";
    location.pathname = "srcdoc";
    route = []; // Child iframe does not carry the Desk router.
    assert.equal(api.render(config), 1, "native srcdoc frame receives numbering");
    assert.equal(api.context().print_format, "Old Format", "real frame uses its server marker");
    location.href = "https://test.invalid/printview?doctype=Other&format=Missing";
    location.pathname = "/printview";
    assert.equal(api.context().print_format, "Old Format", "resolved server format wins over missing requested format");
    assert.equal(api.context().doctype, "Old Type", "resolved server doctype wins over URL");
    location.href = "about:srcdoc";
    location.pathname = "srcdoc";
    window.parent.frappe.get_route = () => ["Form","Task","CI-TASK"];
    assert.equal(api.render(config), 0, "non-print srcdoc frame is untouched");
    const custom = api.geometry({...config,page_size:"Custom",custom_page_width:180,printable_page_height:200});
    assert.equal(custom.physicalHeight,220);
    assert.equal(custom.physicalWidth,180);
    assert.match(api.physicalPageCSS({...config,page_size:"Custom"},custom), /size:180mm 220mm/);
    console.log("Print numbering, active format, stale requests, geometry restoration and native print passed");
})().catch(error => { console.error(error);process.exitCode=1; });
