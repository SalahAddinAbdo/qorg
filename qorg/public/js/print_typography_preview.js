/* QOrg: isolated, additive Desk print preview typography. */
(() => {
  "use strict";
  if (window.__qorgPrintTypographyPreviewV6) return;
  window.__qorgPrintTypographyPreviewV6 = true;
  const MARKER = "data-qorg-preview-typography";
  let serial = 0, timer = null, observedRoot = null, rootObserver = null;
  const route = () => (window.frappe && frappe.get_route && frappe.get_route()) || [];
  // Frappe v16 routes are module-scoped: /desk/<module>/print/<doctype>/<name>.
  // Older installations may still use /app/print/<doctype>/<name>.
  function printContext() {
    const parts = window.location.pathname.split('/').filter(Boolean).map(x => {
      try { return decodeURIComponent(x); } catch (_) { return x; }
    });
    const index = parts.indexOf('print');
    if (index >= 0 && parts[index + 1] && parts[index + 2] &&
        (parts[0] === 'desk' || parts[0] === 'app')) {
      return {doctype: parts[index + 1], name: parts[index + 2]};
    }
    const r = route(), i = r.indexOf('print');
    return i >= 0 && r[i + 1] && r[i + 2] ? {doctype:r[i + 1], name:r[i + 2]} : null;
  }
  const isPrint = () => Boolean(printContext());
  function currentFormat() {
    const page = frappe.pages && frappe.pages.print;
    const view = page && (page.print_view || page.printView);
    const control = view && (view.print_format || view.print_format_name || view.frm?.doc?.print_format);
    if (typeof control === "string" && control.trim()) return control.trim();
    if (control && typeof control.get_value === "function") return control.get_value() || "";
    const field = document.querySelector('.page-container [data-fieldname="print_format"]') || document.querySelector('[data-fieldname="print_format"]');
    const input = field && field.querySelector('input,select');
    return input && input.value ? input.value.trim() : "";
  }
  function previewLanguage(root) {
    const field = document.querySelector('[data-fieldname="language"] input, [data-fieldname="language"] select');
    const value = ((field && field.value) || root.getAttribute('lang') || root.ownerDocument.documentElement?.getAttribute('lang') || '').toLowerCase();
    if (value === 'ar' || value.includes('arab') || value.includes('العرب')) return 'ar';
    if (value === 'en' || value.includes('english') || value.includes('الإنجل')) return 'en';
    return (root.getAttribute('dir') === 'rtl' || root.closest('[dir="rtl"]')) ? 'ar' : 'en';
  }
  function previewOverrides(fonts, language) {
    const safe = name => typeof name === 'string' && /^[A-Za-z][A-Za-z0-9 _-]{0,60}$/.test(name.trim()) ? JSON.stringify(name.trim()) : '';
    const ar = safe(fonts?.ar), en = safe(fonts?.en);
    if (!ar && !en) return '';
    const arabic = [ar, en, 'Arial', 'sans-serif'].filter(Boolean).join(',');
    const english = [en, ar, 'Arial', 'sans-serif'].filter(Boolean).join(',');
    // Preview-only: Frappe's standard formats often assign font-family to descendants.
    // Scope to document text, never Desk controls, icons or QR/SVG content.
    const text = ':is(p,div,span,td,th,li,h1,h2,h3,h4,h5,h6,label,strong,b,em,small,section,article)';
    const exclude = ':not(.fa):not(.icon):not([class*="icon-"]):not([class*="fa-"])';
    const main = language === 'ar' ? arabic : english;
    return `.print-format ${text}${exclude}{font-family:${main} !important;}` +
      `.print-format ${text}${exclude}[lang="ar"],.print-format [lang="ar"] ${text}${exclude}{font-family:${arabic} !important;}` +
      `.print-format ${text}${exclude}[lang="en"],.print-format [lang="en"] ${text}${exclude}{font-family:${english} !important;}`;
  }
  function printRoot() {
    // Frappe can render the preview in a same-origin iframe outside .page-container.
    // Search the current document and same-origin child documents only.
    const seen = new Set();
    function scan(doc, depth) {
      if (!doc || seen.has(doc) || depth > 2) return null;
      seen.add(doc);
      const root = doc.querySelector('.print-format');
      if (root) return root;
      for (const frame of doc.querySelectorAll('iframe')) {
        try { const nested = scan(frame.contentDocument, depth + 1); if (nested) return nested; }
        catch (_) { /* cross-origin iframe, never access */ }
      }
      return null;
    }
    return scan(document, 0);
  }
  function watchRoot(root) {
    if (observedRoot === root) return;
    if (rootObserver) rootObserver.disconnect();
    observedRoot = root;
    rootObserver = new MutationObserver(changes => {
      if (changes.some(m => Array.from(m.addedNodes).some(n => n.nodeType === 1 && !n.hasAttribute?.(MARKER)))) schedule();
    });
    rootObserver.observe(root, {childList:true, subtree:true});
  }
  async function update() {
    if (!isPrint()) { serial++; if (rootObserver) rootObserver.disconnect(); observedRoot = null; return; }
    const context = printContext(), root = printRoot();
    if (!context || !root) return;
    // Universal has its own font rules in the template and already previews correctly.
    if (root.querySelector('.universal-print')) { root.ownerDocument.querySelector('style[' + MARKER + ']')?.remove(); return; }
    watchRoot(root);
    const format = currentFormat(); // Empty means Frappe's default format.
    const language = previewLanguage(root);
    const key = [context.doctype, context.name, format, language].join('|');
    const existing = root.ownerDocument.querySelector('style[' + MARKER + ']');
    if (existing && existing.dataset.qorgKey === key) return;
    const token = ++serial;
    try {
      const response = await frappe.call({method:'qorg.printing.typography.get_preview_typography',
        args:{doctype:context.doctype, print_format:format}});
      if (token !== serial || !isPrint() || printRoot() !== root || currentFormat() !== format || previewLanguage(root) !== language) return;
      const html = response.message && response.message.css || '';
      const match = html.match(/^<style[^>]*>([\s\S]*)<\/style>$/);
      let style = root.ownerDocument.querySelector('style[' + MARKER + ']');
      if (!style) { style = root.ownerDocument.createElement('style'); style.setAttribute(MARKER, '1'); (root.ownerDocument.head || root.ownerDocument.documentElement).appendChild(style); }
      style.textContent = (match ? match[1] : '') + '\n' + previewOverrides(response.message?.fonts || {}, language);
      style.dataset.qorgKey = key;
    } catch (err) { console.warn('QOrg print preview typography:', err); }
  }
  function schedule() { if (timer) clearTimeout(timer); timer = setTimeout(update, 160); }
  function start() {
    document.addEventListener('change', e => { if (isPrint() && e.target.closest('[data-fieldname="print_format"], [data-fieldname="language"]')) { serial++; schedule(); } }, true);
    if (frappe.router && frappe.router.on) frappe.router.on('change', () => { serial++; schedule(); });
    // Detect Frappe's replacement of preview DOM without modifying PrintView itself.
    const pageObserver = new MutationObserver(changes => {
      if (!isPrint()) return;
      if (changes.some(m => Array.from(m.addedNodes).some(n => n.nodeType === 1 && (n.matches?.('.print-format, iframe') || n.querySelector?.('.print-format, iframe'))))) schedule();
    });
    document.addEventListener('load', e => { if (isPrint() && e.target?.tagName === 'IFRAME') schedule(); }, true);
    const page = document.body;
    pageObserver.observe(page, {childList:true, subtree:true});
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once:true}); else start();
})();
