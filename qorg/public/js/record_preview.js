/* Desk List View record preview. Progressive enhancement, no Frappe core patches. */
(() => {
  'use strict';
  if (window.__recordPreviewInstalled) return;
  window.__recordPreviewInstalled = true;

  const tr = (s) => (typeof window.__ === 'function' ? window.__(s) : s);
  const state = { panel: null, serial: 0, refs: [], index: -1, restoreFocus: null, route: null };
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = String(text ?? '');
    return node;
  };
  const button = (label, className, action, title) => {
    const node = element('button', className, label);
    node.type = 'button';
    if (title) node.title = title;
    node.addEventListener('click', action);
    return node;
  };
  // Render from DocField metadata. Keep raw values as text, never as injected HTML.
  function renderValue(parent, field) {
    const raw = field?.value == null ? '' : String(field.value);
    const type = field?.fieldtype || 'Data';
    const target = type === 'Link' ? field.options : type === 'Dynamic Link' ? field.link_doctype : null;
    if (raw && target && window.frappe?.router?.slug) {
      const a = element('a', 'record-preview-link', raw);
      a.href = '/app/' + encodeURIComponent(frappe.router.slug(target)) + '/' + encodeURIComponent(raw);
      a.addEventListener('click', (event) => {
        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        navigate(target, raw, false);
      });
      // Use Frappe's link-title cache, not an independent title resolver.
      const utils = window.frappe?.utils;
      const cached = utils?.get_link_title?.(target, raw);
      if (cached) { a.textContent = cached; a.title = raw; }
      else if (utils?.fetch_link_title) {
        Promise.resolve(utils.fetch_link_title(target, raw)).then((title) => {
          // Do not update a detached cell after switching records.
          if (a.isConnected && title) { a.textContent = title; a.title = raw; }
        }).catch(() => {});
      }
      parent.append(a);
      return;
    }
    let display = raw;
    if (type === 'Check') {
      const check = element('input', 'record-preview-checkbox');
      check.type = 'checkbox'; check.disabled = true;
      check.checked = raw === '1' || raw === 'true';
      check.setAttribute('aria-label', check.checked ? tr('Yes') : tr('No'));
      parent.append(check);
      return;
    }
    else if (raw && window.frappe?.format && ['Date', 'Datetime', 'Time', 'Currency', 'Int', 'Float', 'Percent'].includes(type)) {
      try { display = frappe.format(raw, { fieldtype: type, options: field.options || undefined }); }
      catch (_) { display = raw; }
    }
    // Frappe formatters may return HTML wrappers (e.g. currency/percent).
    // Extract visible text without injecting formatter markup into the document.
    if (display != null && typeof display === 'string' && /<[^>]+>/.test(display)) {
      const template = document.createElement('template');
      template.innerHTML = display;
      display = template.content.textContent || '';
    }
    const value = element('span', 'record-preview-value', display);
    if (['Currency', 'Int', 'Float', 'Percent', 'Date', 'Datetime', 'Time'].includes(type)) value.setAttribute('dir', 'auto');
    parent.append(value);
  }
  function close(restore = true, animate = true) {
    state.serial++;
    const old = state.panel;
    state.panel = null;
    document.body.classList.remove('record-preview-active');
    if (old) {
      if (animate && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        old.classList.remove('record-preview-visible');
        old.classList.add('record-preview-leaving');
        window.setTimeout(() => old.remove(), 230);
      } else old.remove();
    }
    if (restore && state.restoreFocus?.isConnected) state.restoreFocus.focus({ preventScroll: true });
  }
  function navigate(doctype, name, print) {
    close(false, false);
    if (window.frappe?.set_route) frappe.set_route(print ? 'print' : 'Form', doctype, name);
  }
  function getRef(anchor) {
    if (!window.frappe?.get_route || !anchor) return null;
    const route = frappe.get_route();
    if (route[0] !== 'List' || route[2] !== 'List' || !route[1]) return null;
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
    return { doctype: route[1], name, anchor };
  }
  function visibleRefs(doctype) {
    const found = [], seen = new Set();
    document.querySelectorAll('.frappe-list .list-row a[href], .list-view .list-row a[href], .list-container .list-row a[href]').forEach((a) => {
      const ref = getRef(a);
      if (ref && ref.doctype === doctype && !seen.has(ref.name)) {
        seen.add(ref.name); found.push(ref);
      }
    });
    return found;
  }
  function showPreviewRowDialog(table, index) {
    const row = table.native_rows?.[index];
    if (!row || !frappe?.ui?.Dialog) return;
    const fields = [];
    const types = new Set(['Data', 'Read Only', 'Link', 'Select', 'Date', 'Datetime',
      'Time', 'Currency', 'Float', 'Int', 'Percent', 'Check', 'Text', 'Small Text', 'Long Text']);
    for (const df of table.row_layout || []) {
      if (['Tab Break', 'Section Break', 'Column Break'].includes(df.fieldtype)) {
        const layoutBreak = { fieldtype: df.fieldtype === 'Tab Break' ? 'Section Break' : df.fieldtype,
          label: df.label || '' };
        if (fields.some((field) => field.fieldname)) fields.push(layoutBreak);
        continue;
      }
      if (!types.has(df.fieldtype) && df.fieldtype !== 'Dynamic Link') continue;
      const type = df.fieldtype === 'Dynamic Link' ? 'Data' : df.fieldtype;
      const value = row[df.value_field];
      fields.push({
        fieldname: `qorg_preview_${df.fieldname}`, fieldtype: type,
        label: df.label, options: type === 'Link' || type === 'Select' ? df.options : undefined,
        default: value == null ? '' : value, read_only: 1, reqd: 0,
      });
    }
    while (fields.length && ['Section Break', 'Column Break'].includes(fields.at(-1).fieldtype)) fields.pop();
    if (!fields.some((field) => field.fieldname)) return;
    const dialog = new frappe.ui.Dialog({
      title: `${tr('Row')} #${row.idx || index + 1}`, size: 'large', fields,
    });
    dialog.show();
  }
  function renderChildTable(table, isCurrent) {
    const section = element('section', 'record-preview-table-section');
    if (!table.count || !table.native_rows?.length || !table.native_fields?.length) return section;
    const host = element('div', 'record-preview-native-grid');
    section.append(host);
    // Frappe FieldGroup instantiates the real ControlTable > Grid > GridRow
    // lifecycle, including the standard row expansion UI.
    if (!window.frappe?.ui?.FieldGroup) {
      section.append(element('p', 'record-preview-description', tr('Native grid is unavailable. Open the document.')));
      return section;
    }
    requestAnimationFrame(() => {
    if (!host.isConnected || !isCurrent()) return;
    try {
      const df = {
        fieldtype: 'Table', fieldname: table.fieldname,
        label: table.label, options: table.child_doctype,
        read_only: 1, cannot_add_rows: 1, cannot_delete_rows: 1,
        in_place_edit: false, data: table.native_rows,
        fields: table.native_fields.map((field) => ({ ...field, read_only: 1, reqd: 0 })),
        get_data: () => table.native_rows,
      };
      // Isolated parent document, never insert these rows into frappe.model.locals.
      // FieldGroup owns the native Table control; Grid and GridRow are created by Frappe.
      const parentDoc = {
        doctype: table.parent_doctype, name: table.parent_name,
        docstatus: table.docstatus || 0, __islocal: 0,
        [table.fieldname]: table.native_rows.map((row) => ({ ...row })),
      };
      df.data = parentDoc[table.fieldname];
      df.get_data = () => parentDoc[table.fieldname];
      const group = new frappe.ui.FieldGroup({ fields: [df], body: $(host) });
      group.doc = parentDoc;
      group.make();
      if (group.layout) group.layout.doc = parentDoc;
      const control = group.fields_dict?.[table.fieldname];
      if (!control?.grid || !Array.isArray(control.grid.grid_rows)) {
        throw Error('Frappe Grid was not initialized');
      }
      if (control.grid.grid_rows.length !== table.native_rows.length) {
        throw Error('Frappe Grid row count differs from the preview data');
      }
      // No write-capable parent Form is supplied. All native DocFields are read-only.
      // This avoids changing the active Form or the document cache.
      host.__qorgNativeFieldGroup = group;
      // GridRow handles row opening; disable mutation affordances in preview.
      host.classList.add('record-preview-native-readonly');
      // Native GridRow remains responsible for the table display. In this preview,
      // opening a row uses the standard Frappe Dialog and original child DocField layout.
      // Capture before GridRow's inline editor to avoid 'Editing Row' in the drawer.
      host.addEventListener('click', (event) => {
        const rowEl = event.target.closest('.grid-row[data-idx], .grid-row[data-name]');
        if (!rowEl || !host.contains(rowEl)) return;
        const idx = Number(rowEl.dataset.idx || table.native_rows.findIndex((row) => row.name === rowEl.dataset.name) + 1);
        if (!Number.isSafeInteger(idx) || idx < 1 || idx > table.native_rows.length) return;
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();
        showPreviewRowDialog(table, idx - 1);
      }, true);
    } catch (error) {
      console.error('QOrg native child grid initialization failed', error);
      host.replaceChildren(element('p', 'record-preview-description', tr('Unable to show native grid. Open the document.')));
    }
    });
    if (table.count > table.native_rows.length) {
      section.append(element('p', 'record-preview-description',
        `${tr('Showing')} ${table.native_rows.length} / ${table.count}`));
    }
    return section;
  }
  const trText = (value) => tr(value);
  function show(doctype, name, focusSource) {
    // Keep the drawer mounted while switching records; only replace its contents.
    const existingPanel = state.panel?.isConnected ? state.panel : null;
    state.restoreFocus = focusSource || state.restoreFocus;
    state.route = JSON.stringify(frappe.get_route());
    state.refs = visibleRefs(doctype);
    state.index = state.refs.findIndex((r) => r.name === name);
    const request = ++state.serial;
    const isCurrent = () => request === state.serial && state.panel === panel;
    const panel = existingPanel || element('aside', 'record-preview-panel');
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-label', tr('Record preview'));
    panel.setAttribute('aria-modal', 'false');
    const head = element('header', 'record-preview-header');
    const label = element('div', 'record-preview-heading', doctype);
    const controls = element('div', 'record-preview-controls');
    const previous = button('‹', 'record-preview-icon', () => move(-1), tr('Previous'));
    const next = button('›', 'record-preview-icon', () => move(1), tr('Next'));
    previous.setAttribute('aria-label', tr('Previous'));
    next.setAttribute('aria-label', tr('Next'));
    previous.disabled = state.index <= 0;
    next.disabled = state.index < 0 || state.index >= state.refs.length - 1;
    const dismiss = button('×', 'record-preview-icon', () => close(), tr('Close'));
    dismiss.setAttribute('aria-label', tr('Close'));
    controls.append(previous, next, dismiss);
    head.append(label, controls);
    const body = element('div', 'record-preview-body', tr('Loading...'));
    body.setAttribute('aria-live', 'polite');
    const foot = element('footer', 'record-preview-footer');
    foot.append(button(tr('Open'), 'btn btn-primary btn-sm', () => navigate(doctype, name, false)));
    const printButton = button('', 'btn btn-default btn-sm record-preview-print', () => navigate(doctype, name, true));
    printButton.setAttribute('aria-label', tr('Print'));
    const printIcon = element('span', 'record-preview-print-icon');
    printIcon.setAttribute('aria-hidden', 'true');
    // Frappe's icon utility supplies the Desk icon without changing the print action.
    if (window.frappe?.utils?.icon) printIcon.innerHTML = frappe.utils.icon('printer', 'sm');
    else printIcon.textContent = '⎙';
    printButton.append(printIcon);
    printButton.disabled = true;
    printButton.title = tr('Checking print permission');
    printButton.hidden = true;
    foot.append(printButton);
    panel.replaceChildren(head, body, foot);
    if (!existingPanel) {
      document.body.appendChild(panel);
      document.body.classList.add('record-preview-active');
    }
    state.panel = panel;
    if (!existingPanel) {
      requestAnimationFrame(() => { if (state.panel === panel) panel.classList.add('record-preview-visible'); });
      dismiss.focus({ preventScroll: true });
    }
    Promise.resolve(frappe.call({
      method: 'qorg.record_preview.get_record_preview', args: { doctype, name }
    })).then((result) => {
      if (!isCurrent()) return;
      const data = result?.message;
      if (!data || data.doctype !== doctype || data.name !== name || !Array.isArray(data.fields) || !Array.isArray(data.tables)) throw Error('Preview document identity mismatch');
      body.replaceChildren();
      body.append(element('h3', '', data.title), element('p', 'record-preview-reference', data.name));
      // Mirror DocField tab / section / column breaks rather than flattening the form.
      const tabs = [];
      let tab = null, section = null, column = null, tableAnchor = null;
      const makeTab = (label) => {
        const content = element('div', 'record-preview-tab-content');
        const entry = { label: label || tr('Details'), content };
        tabs.push(entry); tab = entry; section = null; column = null; tableAnchor = null;
      };
      const makeSection = (label) => {
        if (!tab) makeTab(tr('Details'));
        const card = element('section', 'record-preview-form-section');
        if (label) card.append(element('h4', 'record-preview-form-section-title', label));
        const columns = element('div', 'record-preview-form-columns');
        card.append(columns); tab.content.append(card);
        section = { card, columns }; column = null; tableAnchor = card;
      };
      const makeColumn = () => {
        if (!section) makeSection('');
        column = element('div', 'record-preview-form-column');
        section.columns.append(column);
      };
      for (const field of data.fields) {
        if (field.fieldtype === 'Tab Break') { makeTab(field.label); continue; }
        if (field.fieldtype === 'Section Break') { makeSection(field.label); continue; }
        if (field.fieldtype === 'Column Break') { makeColumn(); continue; }
        if (field.fieldtype === 'Table') {
          const table = data.tables.find((t) => t.fieldname === field.fieldname);
          if (table) {
            // Child tables are full-width siblings of form cards, never nested
            // inside a form card or its columns. Keep their DocField order.
            if (!tab) makeTab(tr('Details'));
            const tableSection = renderChildTable(table, isCurrent);
            if (tableAnchor?.parentNode === tab.content) {
              tableAnchor.after(tableSection);
            } else {
              tab.content.append(tableSection);
            }
            tableAnchor = tableSection;
          }
          continue;
        }
        if (!column) makeColumn();
        const cell = element('div', 'record-preview-field');
        const label = element('label', 'record-preview-label', field.label);
        if (field.reqd) label.append(element('span', 'record-preview-required', ' *'));
        const value = element('div', 'record-preview-control');
        renderValue(value, field);
        cell.append(label, value);
        if (field.description) cell.append(element('p', 'record-preview-description', field.description));
        column.append(cell);
      }
      // Remove empty sections and tabs, including empty child-table-only sections.
      tabs.forEach((entry) => {
        entry.content.querySelectorAll('.record-preview-form-section').forEach((card) => {
          if (!card.querySelector('.record-preview-field, .record-preview-native-grid')) card.remove();
          else card.querySelectorAll('.record-preview-form-column').forEach((col) => {
            if (!col.children.length) col.remove();
          });
        });
      });
      for (let i = tabs.length - 1; i >= 0; i--) {
        if (!tabs[i].content.querySelector('.record-preview-form-section, .record-preview-table-section')) tabs.splice(i, 1);
      }
      if (tabs.length > 1) {
        const nav = element('nav', 'record-preview-tabs');
        nav.setAttribute('aria-label', tr('Document sections'));
        const selectTab = (selected) => {
          tabs.forEach((entry, i) => {
            entry.content.hidden = i !== selected;
            entry.button.classList.toggle('active', i === selected);
            entry.button.setAttribute('aria-selected', String(i === selected));
          });
        };
        tabs.forEach((entry, i) => {
          entry.button = button(entry.label, 'record-preview-tab-button', () => selectTab(i));
          entry.button.setAttribute('role', 'tab');
          nav.append(entry.button);
        });
        nav.setAttribute('role', 'tablist');
        body.append(nav);
        tabs.forEach((entry) => body.append(entry.content));
        selectTab(0);
      } else if (tabs.length) body.append(tabs[0].content);
      printButton.hidden = !data.can_print;
      printButton.disabled = !data.can_print;
      printButton.title = data.can_print ? tr('Print') : tr('Print not permitted');
    }).catch(() => {
      if (request === state.serial && state.panel === panel) {
        body.textContent = tr('Unable to load preview. Open the document to view it.');
      }
    });
  }
  function move(step) {
    const ref = state.refs[state.index + step];
    if (ref) show(ref.doctype, ref.name, state.restoreFocus);
  }
  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const anchor = event.target.closest?.('a[href]');
    if (!anchor || (anchor.target && anchor.target !== '_self') || anchor.hasAttribute('download')) return;
    const ref = getRef(anchor);
    if (!ref) return;
    event.preventDefault(); event.stopPropagation();
    show(ref.doctype, ref.name, anchor);
  }, true);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && state.panel) { event.preventDefault(); close(); }
  });
  // Close the preview on an ordinary click outside its boundary.
  // Frappe Dialogs (including child-row details) are portaled to document.body;
  // interacting with them or their backdrop must not dismiss the preview.
  document.addEventListener('click', (event) => {
    const panel = state.panel;
    if (!panel || !panel.isConnected || event.button !== 0) return;
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (panel.contains(target)) return;
    if (target.closest('.modal, .modal-backdrop')) return;
    // A Frappe modal may be open even if a click lands on the page behind it.
    if (document.querySelector('.modal.show, .modal.in')) return;
    close(false);
  });
  window.addEventListener('popstate', () => close(false));
})();
