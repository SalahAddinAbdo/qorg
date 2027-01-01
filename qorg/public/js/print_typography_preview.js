/* QOrg Desk print preview typography. One controller, one stylesheet per preview document. */
(() => {
  "use strict";
  if (window.__qorgPrintTypographyPreviewClean) return;
  window.__qorgPrintTypographyPreviewClean = true;

  const ATTRIBUTE = "data-qorg-preview-typography";
  const METHOD = "qorg.printing.typography.get_preview_typography";
  let revision = 0;
  let timer = null;
  let activeRoot = null;
  let rootObserver = null;

  function context() {
    const parts = location.pathname.split("/").filter(Boolean).map(part => {
      try { return decodeURIComponent(part); } catch (_) { return part; }
    });
    let i = parts.indexOf("print");
    if ((parts[0] === "desk" || parts[0] === "app") && i >= 0 && parts[i + 2]) {
      return {doctype: parts[i + 1], name: parts[i + 2]};
    }
    const route = window.frappe?.get_route?.() || [];
    i = route.indexOf("print");
    return i >= 0 && route[i + 2] ? {doctype: route[i + 1], name: route[i + 2]} : null;
  }

  function root() {
    const seen = new Set();
    function search(doc, depth) {
      if (!doc || seen.has(doc) || depth > 2) return null;
      seen.add(doc);
      const nodes = [...doc.querySelectorAll(".print-format")];
      const node = nodes.find(item => item.getClientRects().length);
      if (node) return node;
      for (const iframe of doc.querySelectorAll("iframe")) {
        if (!iframe.getClientRects().length) continue;
        try { const match = search(iframe.contentDocument, depth + 1); if (match) return match; }
        catch (_) { /* Ignore cross-origin frames. */ }
      }
      return null;
    }
    return search(document, 0);
  }

  function selectedFormat() {
    const page = frappe.pages?.print;
    const view = page?.print_view || page?.printView;
    const control = view?.print_format || view?.print_format_name;
    if (typeof control === "string") return control.trim();
    if (typeof control?.get_value === "function") return String(control.get_value() || "").trim();
    const field = document.querySelector('[data-fieldname="print_format"]');
    return String(field?.querySelector("input,select")?.value || "").trim();
  }

  function language(node) {
    const field = document.querySelector('[data-fieldname="language"] input, [data-fieldname="language"] select');
    const value = String(field?.value || node.getAttribute("lang") ||
      node.ownerDocument.documentElement.getAttribute("lang") || "").toLowerCase();
    if (/^(ar|arab)|العرب/.test(value)) return "ar";
    if (/^(en|english)|الإنجل/.test(value)) return "en";
    return node.closest('[dir="rtl"]') ? "ar" : "en";
  }

  function fontCSS(fonts, lang) {
    const quote = value => typeof value === "string" && /^[A-Za-z][A-Za-z0-9 _-]{0,60}$/.test(value.trim())
      ? JSON.stringify(value.trim()) : "";
    const ar = quote(fonts?.ar), en = quote(fonts?.en);
    if (!ar && !en) return "";
    const arabic = [ar, en, "Arial", "sans-serif"].filter(Boolean).join(",");
    const english = [en, ar, "Arial", "sans-serif"].filter(Boolean).join(",");
    const elements = ":is(p,div,span,td,th,li,h1,h2,h3,h4,h5,h6,label,strong,b,em,small,section,article)";
    const text = `${elements}:not(.fa):not(.icon):not([class*="icon-"]):not([class*="fa-"])`;
    const family = lang === "ar" ? arabic : english;
    return `.print-format{font-family:${family} !important;}` +
      `.print-format ${text}{font-family:${family} !important;}` +
      `.print-format [lang="ar"] ${text},.print-format ${text}[lang="ar"]{font-family:${arabic} !important;}` +
      `.print-format [lang="en"] ${text},.print-format ${text}[lang="en"]{font-family:${english} !important;}`;
  }

  function stylesheet(doc) {
    return doc.querySelector(`style[${ATTRIBUTE}]`);
  }

  function observe(node) {
    if (activeRoot === node) return;
    rootObserver?.disconnect();
    activeRoot = node;
    rootObserver = new MutationObserver(records => {
      if (records.some(record => [...record.addedNodes].some(item => item.nodeType === 1))) schedule();
    });
    rootObserver.observe(node, {childList:true, subtree:true});
  }

  async function update() {
    const ctx = context();
    if (!ctx) {
      revision++;
      rootObserver?.disconnect();
      if (activeRoot) stylesheet(activeRoot.ownerDocument)?.remove();
      activeRoot = null;
      return;
    }
    const node = root();
    if (!node) return;
    observe(node);
    const doc = node.ownerDocument;
    if (node.matches(".universal-print") || node.querySelector(".universal-print")) {
      stylesheet(doc)?.remove();
      return;
    }
    const format = selectedFormat();
    const lang = language(node);
    const key = JSON.stringify([ctx.doctype, ctx.name, format, lang]);
    if (stylesheet(doc)?.dataset.qorgKey === key) return;
    const token = ++revision;
    try {
      const response = await frappe.call({method: METHOD, args: {doctype: ctx.doctype, print_format: format}});
      if (token !== revision || context()?.name !== ctx.name || context()?.doctype !== ctx.doctype || root() !== node ||
          selectedFormat() !== format || language(node) !== lang) return;
      const html = response.message?.css || "";
      const match = html.match(/^<style[^>]*>([\s\S]*)<\/style>$/);
      const css = (match?.[1] || "") + "\n" + fontCSS(response.message?.fonts, lang);
      let style = stylesheet(doc);
      if (!style) {
        style = doc.createElement("style");
        style.setAttribute(ATTRIBUTE, "1");
        (doc.head || doc.documentElement).appendChild(style);
      }
      style.textContent = css;
      style.dataset.qorgKey = key;
    } catch (error) {
      console.warn("QOrg print preview typography:", error);
    }
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(update, 150);
  }

  function start() {
    document.addEventListener("change", event => {
      if (context() && event.target.closest('[data-fieldname="print_format"],[data-fieldname="language"]')) {
        revision++;
        schedule();
      }
    }, true);
    document.addEventListener("load", event => {
      if (context() && event.target?.tagName === "IFRAME") schedule();
    }, true);
    frappe.router?.on?.("change", () => { revision++; schedule(); });
    const observer = new MutationObserver(records => {
      if (context() && records.some(record => [...record.addedNodes].some(item =>
        item.nodeType === 1 && (item.matches?.("iframe,.print-format") ||
          item.querySelector?.("iframe,.print-format"))))) schedule();
    });
    observer.observe(document.body, {childList:true, subtree:true});
    schedule();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, {once:true});
  else start();
})();
