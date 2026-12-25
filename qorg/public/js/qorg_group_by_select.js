/* Shared Desk popover select adapter. Native select remains the source of truth. */
(() => {
  "use strict";
  if (window.__qorgPopoverSelectV3) return;
  window.__qorgPopoverSelectV3 = true;
  const selector = '.popover .popover-body select.form-control.input-xs:not([multiple]):not([size]), .group-by-popover .group-by-box select.form-control:not([multiple]):not([size])';
  const scope = () => document.documentElement.matches('[data-qorg-scope="desk"][data-qorg-theme-runtime="1"]');
  const controllers = new Map();
  let serial = 0;
  let scheduled = false;
  function close(state, focus = false) {
    state.wrapper.classList.remove('is-open');
    state.list.hidden = true;
    state.trigger.setAttribute('aria-expanded', 'false');
    if (focus) state.trigger.focus();
  }
  function destroy(select) {
    const state = controllers.get(select);
    if (!state) return;
    close(state);
    state.observer.disconnect();
    state.wrapper.remove();
    select.classList.remove('qorg-group-native');
    controllers.delete(select);
  }
  function enhance(select) {
    if (controllers.has(select) || !scope() || select.multiple || select.size > 1 || select.closest('.qorg-group-select')) return;
    const wrapper = document.createElement('div');
    wrapper.className = 'qorg-group-select';
    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'qorg-group-select-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    const list = document.createElement('div');
    list.className = 'qorg-group-select-list';
    list.id = 'qorg-popover-select-' + (++serial);
    list.setAttribute('role', 'listbox');
    list.hidden = true;
    trigger.setAttribute('aria-controls', list.id);
    select.after(wrapper);
    wrapper.append(trigger, list);
    select.classList.add('qorg-group-native');
    const state = {wrapper, trigger, list, observer: null, cursor: 0};
    controllers.set(select, state);
    const choices = () => Array.from(select.options).filter(o => !o.disabled && o.value !== '');
    function render() {
      if (!select.isConnected || !wrapper.isConnected) return;
      const selected = select.selectedOptions[0];
      trigger.textContent = selected?.textContent?.trim() || select.options[0]?.textContent?.trim() || '';
      trigger.disabled = select.disabled;
      list.replaceChildren();
      const opts = choices();
      opts.forEach((option, index) => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'qorg-group-select-option';
        item.id = list.id + '-option-' + index;
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', String(option.selected));
        item.dataset.value = option.value;
        item.textContent = option.textContent;
        item.addEventListener('click', () => choose(option.value));
        list.append(item);
      });
      state.cursor = Math.max(0, Math.min(state.cursor, opts.length - 1));
      highlight();
    }
    function highlight() {
      const items = Array.from(list.children);
      items.forEach((item, i) => item.classList.toggle('is-active', i === state.cursor));
      const current = items[state.cursor];
      if (current) {
        trigger.setAttribute('aria-activedescendant', current.id);
        if (!list.hidden) current.scrollIntoView({block: 'nearest'});
      } else trigger.removeAttribute('aria-activedescendant');
    }
    function choose(value) {
      if (!choices().some(o => o.value === value)) return;
      const changed = select.value !== value;
      select.value = value;
      close(state, true);
      render();
      if (changed) select.dispatchEvent(new Event('change', {bubbles: true}));
    }
    function open() {
      controllers.forEach(other => {if (other !== state) close(other);});
      render();
      state.cursor = Math.max(0, choices().findIndex(o => o.value === select.value));
      list.hidden = false;
      wrapper.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
      highlight();
    }
    trigger.addEventListener('click', () => wrapper.classList.contains('is-open') ? close(state) : open());
    trigger.addEventListener('keydown', event => {
      if (event.key === 'Escape') {if (!list.hidden) {event.preventDefault();close(state, true);} return;}
      if (!['ArrowDown','ArrowUp','Home','End','Enter',' '].includes(event.key)) return;
      event.preventDefault();
      if (list.hidden) {open();return;}
      const opts = choices();
      if (!opts.length) return;
      if (event.key === 'Enter' || event.key === ' ') {choose(opts[state.cursor].value);return;}
      if (event.key === 'Home') state.cursor = 0;
      else if (event.key === 'End') state.cursor = opts.length - 1;
      else state.cursor = (state.cursor + (event.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length;
      highlight();
    });
    select.addEventListener('change', render);
    state.observer = new MutationObserver(render);
    state.observer.observe(select, {childList:true,subtree:true,attributes:true,attributeFilter:['disabled','selected','label']});
    render();
  }
  function scan() {
    scheduled = false;
    controllers.forEach((state, select) => {
      if (!scope() || !select.isConnected || !state.wrapper.isConnected || !select.matches(selector)) destroy(select);
      else {
        const label = select.selectedOptions[0]?.textContent?.trim() || select.options[0]?.textContent?.trim() || '';
        if (state.trigger.disabled !== select.disabled) state.trigger.disabled = select.disabled;
        if (state.trigger.textContent !== label) state.trigger.textContent = label;
      }
    });
    if (scope()) document.querySelectorAll(selector).forEach(enhance);
  }
  function schedule() {if (!scheduled) {scheduled = true;requestAnimationFrame(scan);}}
  document.addEventListener('pointerdown', event => {
    controllers.forEach(state => {if (!state.wrapper.contains(event.target)) close(state);});
  }, true);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') controllers.forEach(state => {if (!state.list.hidden) close(state, true);});
  });
  function start() {
    new MutationObserver(schedule).observe(document.body, {childList:true,subtree:true});
    new MutationObserver(schedule).observe(document.documentElement, {attributes:true,attributeFilter:['data-qorg-scope','data-qorg-theme-runtime']});
    document.addEventListener('click', schedule, true);
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once:true});
  else start();
})();
