/* Accessible visual adapter for Frappe's native Group By select. Native select remains source of truth. */
(() => {
  "use strict";
  if (window.__qorgGroupBySelectV1) return;
  window.__qorgGroupBySelectV1 = true;
  const selector = '.group-by-popover .group-by-box select.group-by.form-control';
  const enabled = () => document.documentElement.matches('html[data-qorg-scope="desk"][data-qorg-theme-runtime="1"]');
  let serial = 0;

  function close(wrapper, focus = false) {
    if (!wrapper) return;
    wrapper.classList.remove('is-open');
    const trigger = wrapper.querySelector('.qorg-group-select-trigger');
    trigger?.setAttribute('aria-expanded', 'false');
    if (focus) trigger?.focus();
  }
  function closeOthers(except) {
    document.querySelectorAll('.qorg-group-select.is-open').forEach(node => {
      if (node !== except) close(node);
    });
  }
  function enhance(select) {
    if (!enabled() || select.dataset.qorgGroupSelect || select.multiple || select.size > 1) return;
    const wrapper = document.createElement('div');
    wrapper.className = 'qorg-group-select';
    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'qorg-group-select-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    const list = document.createElement('div');
    list.className = 'qorg-group-select-list';
    list.id = 'qorg-group-select-' + (++serial);
    list.setAttribute('role', 'listbox');
    list.hidden = true;
    trigger.setAttribute('aria-controls', list.id);
    select.after(wrapper);
    wrapper.append(trigger, list);
    select.dataset.qorgGroupSelect = '1';
    select.classList.add('qorg-group-native');
    const options = () => [...select.options].filter(option => !option.disabled && option.value);
    const activeIndex = () => options().findIndex(option => option.value === select.value);
    function render() {
      if (!wrapper.isConnected || !select.isConnected) return;
      trigger.textContent = select.selectedOptions[0]?.textContent?.trim() || select.options[0]?.textContent?.trim() || '';
      trigger.disabled = select.disabled;
      list.replaceChildren();
      options().forEach(option => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'qorg-group-select-option';
        item.setAttribute('role', 'option');
        item.dataset.value = option.value;
        item.textContent = option.textContent;
        item.setAttribute('aria-selected', String(option.value === select.value));
        item.addEventListener('click', () => choose(option.value));
        list.appendChild(item);
      });
    }
    function choose(value) {
      if (!options().some(option => option.value === value)) return;
      const changed = select.value !== value;
      select.value = value;
      close(wrapper, true);
      list.hidden = true;
      render();
      if (changed) select.dispatchEvent(new Event('change', {bubbles:true}));
    }
    function open() {
      closeOthers(wrapper);
      render();
      list.hidden = false;
      wrapper.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
    }
    trigger.addEventListener('click', () => {
      if (wrapper.classList.contains('is-open')) {close(wrapper);list.hidden=true;}
      else open();
    });
    trigger.addEventListener('keydown', event => {
      if (event.key === 'Escape') {close(wrapper, true);list.hidden=true;return;}
      if (!['ArrowDown','ArrowUp','Home','End','Enter',' '].includes(event.key)) return;
      event.preventDefault();
      if (!wrapper.classList.contains('is-open')) {open();return;}
      const items = options();
      if (!items.length) return;
      if (event.key === 'Enter' || event.key === ' ') {choose(items[Math.max(0, activeIndex())].value);return;}
      let index = activeIndex();
      if (event.key === 'Home') index = 0;
      else if (event.key === 'End') index = items.length - 1;
      else index = (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
      choose(items[index].value);
    });
    select.addEventListener('change', render);
    const optionObserver = new MutationObserver(render);
    optionObserver.observe(select, {childList:true,subtree:true,attributes:true,attributeFilter:['disabled','selected']});
    const cleanup = new MutationObserver(() => {
      if (!select.isConnected || !wrapper.isConnected) {
        optionObserver.disconnect();cleanup.disconnect();
        if (select.isConnected) {select.classList.remove('qorg-group-native');delete select.dataset.qorgGroupSelect;}
      }
    });
    cleanup.observe(wrapper.parentElement, {childList:true});
    render();
  }
  function scan() {if (enabled()) document.querySelectorAll(selector).forEach(enhance);}
  document.addEventListener('pointerdown', event => {
    if (!event.target.closest('.qorg-group-select')) {
      document.querySelectorAll('.qorg-group-select.is-open').forEach(node => {
        close(node);node.querySelector('.qorg-group-select-list').hidden=true;
      });
    }
  }, true);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') document.querySelectorAll('.qorg-group-select.is-open').forEach(node => {
      close(node, true);node.querySelector('.qorg-group-select-list').hidden=true;
    });
  });
  function start() {
    const observer = new MutationObserver(records => {
      if (!enabled()) return;
      if (records.some(record => [...record.addedNodes].some(node => node.nodeType === 1 &&
        (node.matches?.('.group-by-popover') || node.querySelector?.('.group-by-popover'))))) scan();
    });
    observer.observe(document.body, {childList:true,subtree:true});
    document.addEventListener('click', event => {
      if (event.target.closest('.group-by-button')) setTimeout(scan, 0);
    }, true);
    scan();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true});
  else start();
})();
