/* QOrg List View adapter for Frappe v16's native SidePanel. */
(() => {
  'use strict';
  if (window.__qorgListSidePanelAdapterInstalled) return;
  window.__qorgListSidePanelAdapterInstalled = true;

  const tr = (text) => typeof window.__ === 'function' ? __(text) : text;
  const state = { doctype: null, refs: [], loading: null, request: 0 };
  function nativePanelReady() {
    if (window.frappe?.ui?.get_side_panel) return Promise.resolve();
    if (!window.frappe?.require) return Promise.reject(new Error('Frappe asset loader unavailable'));
    if (!state.loading) {
      state.loading = Promise.resolve(frappe.require('/assets/frappe/js/frappe/ui/side_panel.js'))
        .then(() => {
          if (!frappe.ui?.get_side_panel) throw new Error('Frappe SidePanel did not register');
        }).catch((error) => { state.loading = null; throw error; });
    }
    return state.loading;
  }
  const listRoute = () => {
    const route = window.frappe?.get_route?.() || [];
    return route[0] === 'List' && route[2] === 'List' ? route[1] : null;
  };

  function recordLink(anchor, doctype) {
    if (!window.frappe?.get_route || !anchor) return null;
    const route = frappe.get_route();
    if (route[0] !== 'List' || route[2] !== 'List' || route[1] !== doctype) return null;
    const row = anchor.closest('.list-row-container, .list-row');
    if (!row || row.classList.contains('list-row-head') || !row.closest('.frappe-list, .list-view, .list-container')) return null;
    if (anchor.closest('.list-row-checkbox, .list-row-actions, .dropdown, .btn')) return null;
    const name = row.dataset.name || row.closest('[data-name]')?.dataset.name || anchor.dataset.name;
    const href = anchor.getAttribute('href') || '';
    if (!name || !href || !/\/(app|desk)\//.test(href)) return null;
    const path = href.split(/[?#]/)[0].replace(/\/+$/, '');
    const last = path.split('/').pop();
    if (last !== name && last !== encodeURIComponent(name)) return null;
    // Only the row's own document link, not links to related records.
    const slug = String(route[1]).toLowerCase().replace(/\s+/g, '-');
    if (!path.toLowerCase().includes('/' + slug + '/')) return null;
    if (anchor.getAttribute('role') === 'button') return null;
    return { doctype, name, anchor };
  }
  function visibleRecords(doctype) {
    const seen = new Set();
    const result = [];
    document.querySelectorAll('.frappe-list .list-row a[href], .list-view .list-row a[href], .list-container .list-row a[href]').forEach((anchor) => {
      const ref = recordLink(anchor, doctype);
      if (ref && !seen.has(ref.name)) { seen.add(ref.name); result.push(ref); }
    });
    return result;
  }

  function makeButton(icon, label, action, extraClass) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-default btn-sm qorg-list-side-action ' + extraClass;
    button.title = label;
    button.setAttribute('aria-label', label);
    if (window.frappe?.utils?.icon) {
      try { button.innerHTML = frappe.utils.icon(icon, 'sm'); }
      catch (_) { button.textContent = label; }
    } else button.textContent = label;
    button.addEventListener('click', action);
    return button;
  }

  function ensureActions(panel) {
    const root = panel?.$panel?.[0];
    if (!root) return;
    const actions = root.querySelector('.side-panel-actions');
    if (!actions) return;
    if (actions.querySelector('.qorg-list-side-print')) return;
    const print = makeButton('printer', tr('Print'), () => {
      const current = panel.current;
      if (!current?.doctype || !current?.docname ||
          !frappe.model?.can_print?.(current.doctype)) return;
      // Frappe's print view enforces document-level print permissions.
      panel.close();
      frappe.set_route('print', current.doctype, current.docname);
    }, 'qorg-list-side-print');
    const previous = makeButton('chevron-left', tr('Previous record'), () => move(panel, -1), 'qorg-list-side-previous');
    const next = makeButton('chevron-right', tr('Next record'), () => move(panel, 1), 'qorg-list-side-next');
    const nativeOpen = actions.querySelector('button');
    if (nativeOpen) nativeOpen.after(print);
    else actions.prepend(print);
    // List-only controls; leave Frappe's own history/back and open/close untouched.
    const header = root.querySelector('.side-panel-header');
    if (header) { header.append(previous, next); }
    refreshActions(panel);
  }

  function refreshActions(panel) {
    const root = panel?.$panel?.[0];
    if (!root) return;
    const current = panel.current;
    const idx = current?.doctype === state.doctype
      ? state.refs.findIndex((ref) => ref.name === current.docname) : -1;
    const listActive = idx >= 0 && listRoute() === state.doctype;
    const print = root.querySelector('.qorg-list-side-print');
    if (print) {
      print.hidden = !listActive || !frappe.model?.can_print?.(current?.doctype);
      print.disabled = !frappe.model?.can_print?.(current?.doctype);
    }
    for (const [selector, enabled] of [
      ['.qorg-list-side-previous', listActive && idx > 0],
      ['.qorg-list-side-next', listActive && idx < state.refs.length - 1]
    ]) {
      const btn = root.querySelector(selector);
      if (btn) { btn.hidden = !listActive; btn.disabled = !enabled; }
    }
  }

  function move(panel, step) {
    const current = panel.current;
    if (!current || current.doctype !== state.doctype) return;
    const idx = state.refs.findIndex((ref) => ref.name === current.docname);
    const target = state.refs[idx + step];
    if (idx < 0 || !target) return;
    panel.open(target.doctype, target.name, { push: false });
    refreshActions(panel);
  }

  function hideListControls() {
    const root = window.frappe?.ui?._side_panel?.$panel?.[0];
    if (!root) return;
    root.querySelectorAll('.qorg-list-side-action').forEach((button) => { button.hidden = true; });
  }

  document.addEventListener('click', (event) => {
    if (event.target.closest?.('a[data-doctype][data-name]') && !listRoute()) {
      hideListControls();
      return;
    }
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey) return;
    const doctype = listRoute();
    const anchor = event.target.closest?.('a[href]');
    const ref = recordLink(anchor, doctype);
    if (!ref) return;
    event.preventDefault();
    event.stopPropagation();
    const request = ++state.request;
    nativePanelReady().then(() => {
      if (request !== state.request || listRoute() !== doctype) return;
      const panel = frappe.ui.get_side_panel();
      state.doctype = doctype;
      state.refs = visibleRecords(doctype);
      panel.open(ref.doctype, ref.name, { push: false });
      try { ensureActions(panel); refreshActions(panel); }
      catch (error) { console.warn('QOrg optional SidePanel actions unavailable', error); }
    }).catch((error) => {
      console.error('QOrg: native Frappe SidePanel unavailable', error);
      frappe.msgprint?.(tr('Document preview is unavailable. Please reload the page.'));
    });
  }, true);

  // Frappe closes its SidePanel on route change; hide only QOrg-owned controls.
  if (window.frappe?.router?.on) {
    frappe.router.on('change', hideListControls);
  }
})();
