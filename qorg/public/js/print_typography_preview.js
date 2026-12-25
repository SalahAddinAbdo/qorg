/* QOrg: isolated, additive Desk print preview typography. */
(() => {
  "use strict";
  if (window.__qorgPrintTypographyPreviewV4) return;
  window.__qorgPrintTypographyPreviewV4 = true;
  const MARKER = "data-qorg-preview-typography";
  let serial = 0, timer = null, observedRoot = null, rootObserver = null;
  const route = () => (window.frappe && frappe.get_route && frappe.get_route()) || [];
  const isPrint = () => route()[0] === "print";
  function currentFormat() {
    const page = frappe.pages && frappe.pages.print;
    const view = page && (page.print_view || page.printView);
    const control = view && (view.print_format || view.print_format_name || view.frm?.doc?.print_format);
    if (typeof control === "string" && control.trim()) return control.trim();
    if (control && typeof control.get_value === "function") return control.get_value() || "";
    const field = document.querySelector('[data-fieldname="print_format"]');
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
    // Universal has its own font rules in the template and already previews correctly.
    if (root.querySelector('.universal-print')) { root.querySelector('style[' + MARKER + ']')?.remove(); return; }
    watchRoot(root);
    const format = currentFormat(); // Empty means Frappe's default format.
    const language = previewLanguage(root);
    const key = [r[1], r[2] || '', format, language].join('|');
    const existing = root.querySelector('style[' + MARKER + ']');
    if (existing && existing.dataset.qorgKey === key) return;
    const token = ++serial;
    try {
      const response = await frappe.call({method:'qorg.printing.typography.get_preview_typography',
        args:{doctype:r[1], print_format:format}});
      if (token !== serial || !isPrint() || printRoot() !== root || currentFormat() !== format || previewLanguage(root) !== language) return;
      const html = response.message && response.message.css || '';
      const match = html.match(/^<style[^>]*>([\s\S]*)<\/style>$/);
      let style = root.querySelector('style[' + MARKER + ']');
      if (!style) { style = root.ownerDocument.createElement('style'); style.setAttribute(MARKER, '1'); root.appendChild(style); }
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
    const page = document.querySelector('.page-container') || document.body;
    pageObserver.observe(page, {childList:true, subtree:true});
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once:true}); else start();
})();
