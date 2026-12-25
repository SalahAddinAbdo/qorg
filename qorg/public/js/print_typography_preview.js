/* QOrg: isolated, additive Desk print preview typography. */
(() => {
  "use strict";
  if (window.__qorgPrintTypographyPreviewV2) return;
  window.__qorgPrintTypographyPreviewV2 = true;
  const MARKER = "data-qorg-preview-typography";
  let serial = 0, timer = null, observedRoot = null, rootObserver = null;
  const route = () => (window.frappe && frappe.get_route && frappe.get_route()) || [];
  const isPrint = () => route()[0] === "print";
  function currentFormat() {
    const page = frappe.pages && frappe.pages.print;
    const view = page && (page.print_view || page.printView);
    const control = view && (view.print_format || view.print_format_name);
    if (typeof control === "string" && control.trim()) return control.trim();
    if (control && typeof control.get_value === "function") return control.get_value() || "";
    const field = document.querySelector('[data-fieldname="print_format"]');
    const input = field && field.querySelector('input,select');
    return input && input.value ? input.value.trim() : "";
  }
  function printRoot() {
    const containers = document.querySelectorAll('.page-container iframe, .page-container .print-format');
    for (const node of containers) {
      if (node.matches('.print-format')) return node;
      try { const root = node.contentDocument && node.contentDocument.querySelector('.print-format'); if (root) return root; }
      catch (_) { /* foreign iframe */ }
    }
    return null;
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
    const r = route(), root = printRoot();
    if (!root || !r[1]) return;
    watchRoot(root);
    const format = currentFormat(); // Empty means Frappe's default format.
    const key = [r[1], r[2] || '', format].join('|');
    const existing = root.querySelector('style[' + MARKER + ']');
    if (existing && existing.dataset.qorgKey === key) return;
    const token = ++serial;
    try {
      const response = await frappe.call({method:'qorg.printing.typography.get_preview_typography',
        args:{doctype:r[1], print_format:format}});
      if (token !== serial || !isPrint() || printRoot() !== root || currentFormat() !== format) return;
      const html = response.message && response.message.css || '';
      const match = html.match(/^<style[^>]*>([\s\S]*)<\/style>$/);
      let style = root.querySelector('style[' + MARKER + ']');
      if (!style) { style = root.ownerDocument.createElement('style'); style.setAttribute(MARKER, '1'); root.appendChild(style); }
      style.textContent = match ? match[1] : '';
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
    const page = document.querySelector('.page-container') || document.body;
    pageObserver.observe(page, {childList:true, subtree:true});
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once:true}); else start();
})();
