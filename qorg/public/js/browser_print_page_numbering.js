(() => {
  if (window.__qorgBrowserPageNumberingLoaded) return;
  window.__qorgBrowserPageNumberingLoaded = true;
  const API = "qorg.printing.browser_page_numbering.get_effective_settings";
  const cache = new Map(); let timer = null; let observer = null;
  const parseSettings = u => { try { return JSON.parse(u.searchParams.get("settings") || "{}"); } catch (e) { console.warn("QOrg could not parse print settings", e); return {}; } };
  const context = () => { const u=new URL(location.href), settings=parseSettings(u), node=document.querySelector("#qorg-browser-print-context"); return {doctype:node?.dataset.doctype||u.searchParams.get("doctype")||"", print_format:node?.dataset.printFormat||u.searchParams.get("format")||u.searchParams.get("print_format")||settings.print_format||settings.format||""}; };
  const printRoot = () => document.querySelector(".print-format") || document.querySelector(".print-preview") || document.querySelector(".print-preview-wrapper");
  const isPrintContext = () => /\/print(view)?(?:\/|$)/.test(location.pathname) || !!printRoot() || window.self!==window.top && !!document.querySelector(".print-format");
  const visible = n => !!n && (n.getClientRects().length>0 || getComputedStyle(n).display!=="none");
  const pageBreakContainers = () => [...document.querySelectorAll(".page-break")].filter(n => visible(n) && (n.children.length || (n.textContent||"").trim()));
  const pages = cfg => {
    let nodes=[];
    if (cfg.selector) { try { nodes=[...document.querySelectorAll(cfg.selector)]; } catch(e) { console.warn("QOrg invalid page selector",e); } }
    if (!nodes.length) nodes=[...document.querySelectorAll(".qorg-browser-print-page")];
    if (!nodes.length) nodes=[...document.querySelectorAll(".print-page")];
    if (!nodes.length && ["Automatic","Each Page Break Is a Page Container"].includes(cfg.interpretation)) nodes=pageBreakContainers();
    if (!nodes.length && printRoot()) nodes=[printRoot()];
    return nodes.filter((n,i,a)=>visible(n)&&a.indexOf(n)===i);
  };
  const language = cfg => cfg.language==="Arabic"?"ar":cfg.language==="English"?"en":((document.documentElement.lang||"").startsWith("ar")||document.documentElement.dir==="rtl"?"ar":"en");
  const label = (cfg,n,total) => {const ar=language(cfg)==="ar"; if(cfg.format==="Number")return String(n); if(cfg.format==="Number of Total")return `${n} / ${total}`; if(cfg.format==="Page Number")return ar?`الصفحة ${n}`:`Page ${n}`; return ar?`الصفحة ${n} من ${total}`:`Page ${n} of ${total}`;};
  const remove = () => document.querySelectorAll(".qorg-browser-page-number").forEach(x=>x.remove());
  const resolvedAnchor = cfg => cfg.anchor!=="Automatic"?cfg.anchor:(cfg.position.startsWith("Top")?"Below Header":"Above Footer");
  const clamp = (page,el,cfg) => { const pr=page.getBoundingClientRect(), er=el.getBoundingClientRect(); let dx=0,dy=0; const safe=(cfg.safe_edge_margin||0)*3.7795; if(er.left<pr.left+safe)dx=pr.left+safe-er.left; if(er.right>pr.right-safe)dx=pr.right-safe-er.right; if(er.top<pr.top+safe)dy=pr.top+safe-er.top; if(er.bottom>pr.bottom-safe)dy=pr.bottom-safe-er.bottom; if(dx||dy){el.style.setProperty("--qorg-pn-clamp-x",`${dx}px`);el.style.setProperty("--qorg-pn-clamp-y",`${dy}px`);} };
  const render = cfg => { remove(); if(!cfg?.enabled||!isPrintContext())return; const list=pages(cfg),total=list.length; list.forEach((page,i)=>{if(i===0&&!cfg.show_first_page)return;page.classList.add("qorg-numbered-print-page");const el=document.createElement("div"); const anchor=resolvedAnchor(cfg);el.className=`qorg-browser-page-number qorg-pos-${cfg.position.toLowerCase().replaceAll(" ","-")} qorg-anchor-${anchor.toLowerCase().replaceAll(" ","-")}`;el.dir=language(cfg)==="ar"?"rtl":"ltr";el.textContent=label(cfg,i+1,total);el.style.setProperty("--qorg-pn-x",`${cfg.horizontal_offset}${cfg.offset_unit}`);el.style.setProperty("--qorg-pn-y",`${cfg.vertical_offset}${cfg.offset_unit}`);el.style.setProperty("--qorg-pn-size",`${cfg.font_size}px`);el.style.setProperty("--qorg-pn-safe",`${cfg.safe_edge_margin}mm`);page.appendChild(el);requestAnimationFrame(()=>clamp(page,el,cfg));}); };
  const requestSettings = async c => { if(window.frappe?.call)return (await frappe.call({method:API,args:c})).message; const query=new URLSearchParams({doctype:c.doctype||"",print_format:c.print_format||""}); const response=await fetch(`/api/method/${API}?${query.toString()}`,{credentials:"same-origin",headers:{Accept:"application/json"}}); if(!response.ok)throw new Error(`QOrg page-number settings request failed: HTTP ${response.status}`); return (await response.json()).message; };
  const load = async () => { if(!isPrintContext())return null; const c=context(); if(!c.doctype)return null; const key=`${c.doctype}::${c.print_format}`; if(cache.has(key))return cache.get(key); const value=await requestSettings(c);cache.set(key,value);return value; };
  const update = () => {clearTimeout(timer);timer=setTimeout(async()=>{try{render(await load());}catch(e){console.warn("QOrg page numbering unavailable",e);}},100);};
  const start = () => {if(!isPrintContext())return;update();const root=printRoot()||document.documentElement;observer=new MutationObserver(update);observer.observe(root,{childList:true,subtree:true});let quiet=setTimeout(()=>observer?.disconnect(),3000);root.addEventListener?.("transitionend",()=>{clearTimeout(quiet);quiet=setTimeout(()=>observer?.disconnect(),600);},{once:true});};
  window.addEventListener("beforeprint",update);window.addEventListener("afterprint",remove); if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start,{once:true});else start();
  window.qorgBrowserPageNumbering={refresh:()=>{cache.clear();update();},render};
})();
