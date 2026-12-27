(() => {
 "use strict";
 const ID="qorg-workspace-presentation";let generation=0,timer=null,observer=null,attempted=-1,busy=-1;
 const esc=v=>frappe.utils.escape_html(String(v??""));
 const tr=v=>{const text=String(v??"");return typeof __==="function"?__(text):text};
 function candidates(){const r=frappe.get_route?.()||[],blocked=new Set(["Form","List","query-report","Report","Tree","Calendar","Kanban"]);if(!r.length||blocked.has(r[0]))return[];if(r[0]==="Workspaces")return r[1]?[r[1]]:[];const routeKey=r[r.length-1];if(routeKey&&!blocked.has(routeKey))return[routeKey];const path=location.pathname.replace(/^\/desk\/?/,"").split("/").filter(Boolean);return path.length?[path[path.length-1]]:[]}
 function host(){return [...document.querySelectorAll(".page-container:not(.hide) .layout-main-section,.page-container:not(.hide) .page-content")].find(n=>n.getClientRects().length)||null}
 function cleanup(){document.getElementById(ID)?.remove()}
 function goAction(b){const t=b.dataset.type,r=b.dataset.reference;if(t==="New Document")frappe.new_doc(r);else if(t==="Open List")frappe.set_route("List",r);else if(t==="Open Report")frappe.set_route("query-report",r);else if(t==="Open Page")frappe.set_route(r);else if(t==="Open Workspace")frappe.set_route("Workspaces",r);else if(t==="Advanced Route"&&b.dataset.route.startsWith("/desk/"))location.assign(b.dataset.route)}
 function mount(h,d){
  if(!h?.isConnected)return;cleanup();
  const actions=(d.actions||[]).map(a=>`<button type="button" class="qorg-wp-action" data-style="${esc((a.style||"Secondary").toLowerCase())}" data-type="${esc(a.action_type)}" data-reference="${esc(a.reference||"")}" data-route="${esc(a.route||"")}">${a.icon?frappe.utils.icon(a.icon,"sm"):""}<span>${esc(tr(a.label))}</span></button>`).join("");
  h.insertAdjacentHTML("afterbegin",`<section id="${ID}" class="qorg-wp experience-page experience-workspace" data-style="${esc((d.header_style||"Gradient").toLowerCase())}" style="--qorg-wp-primary:${esc(d.primary_color)};--qorg-wp-secondary:${esc(d.secondary_color)};--qorg-wp-button-height:${Number(d.button_height)||32}px;--qorg-wp-hover-lift:${Number(d.hover_lift)||2}px;--qorg-wp-columns:${Number(d.metric_columns)||4}"><header class="qorg-wp-header"><div class="qorg-wp-identity"><span class="qorg-wp-icon">${frappe.utils.icon(d.icon||"folder-normal","lg")}</span><div><h2>${esc(tr(d.title))}</h2>${d.subtitle?`<p>${esc(tr(d.subtitle))}</p>`:""}</div></div><div class="qorg-wp-actions">${actions}</div></header></section>`);
  document.querySelectorAll(`#${ID} .qorg-wp-action`).forEach(b=>b.addEventListener("click",()=>goAction(b)));
  window.experiencePageComponents?.renderConfigured($("#"+ID),{...d,actions:[],visual:{primary:d.primary_color,secondary:d.secondary_color,button_radius:d.button_radius,button_height:d.button_height,card_radius:d.card_radius}});
 }
 async function request(sig){for(const key of candidates()){if(sig!==generation)return null;const r=await frappe.call({method:"qorg.qorg.experience.workspace_presentation.get_workspace_presentation",args:{route_key:key},type:"GET"}).catch(()=>null);if(r?.message)return r.message}return null}
 async function attempt(sig,n=0){if(sig!==generation||busy===sig)return;const h=host();if(!h){if(n<80)timer=setTimeout(()=>attempt(sig,n+1),50);return}busy=sig;try{const data=await request(sig);if(sig!==generation)return;attempted=sig;if(data){const current=host();if(current)mount(current,data)}}finally{if(busy===sig)busy=-1}}
 function schedule(){generation++;clearTimeout(timer);cleanup();if(!candidates().length)return;const sig=generation;requestAnimationFrame(()=>attempt(sig))}
 frappe.router?.on?.("change",schedule);window.addEventListener("popstate",schedule);observer=new MutationObserver(()=>{if(candidates().length&&!document.getElementById(ID)&&attempted!==generation&&busy!==generation){clearTimeout(timer);timer=setTimeout(()=>attempt(generation),25)}});observer.observe(document.body||document.documentElement,{childList:true,subtree:true});if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",schedule,{once:true});else schedule();
})();
