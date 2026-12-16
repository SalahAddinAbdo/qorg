/* Shared, page-scoped presentation of configured actions and metrics. */
(function () {
    'use strict';
    const requests = new WeakMap();
    const allowed = new Set(['New Document', 'Open List', 'Open Report', 'Open Page', 'Open Workspace']);
    const MODES = new Set(['Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide']);
    function modeVisibility(mode) {
        const value = MODES.has(mode) ? mode : 'Extend Defaults';
        return {native: value === 'Extend Defaults' || value === 'Defaults Only',
                configured: value === 'Extend Defaults' || value === 'Configured Only'};
    }
    function navigate(item) {
        if (!item || !allowed.has(item.action_type) || !item.target) return;
        switch (item.action_type) {
            case 'New Document': frappe.new_doc(item.target); break;
            case 'Open List': frappe.set_route('List', item.target); break;
            case 'Open Report': frappe.set_route('query-report', item.target); break;
            case 'Open Page': frappe.set_route(item.target); break;
            case 'Open Workspace': frappe.set_route('Workspaces', item.target); break;
        }
    }
    function makeIcon(name) {
        if (!name || !/^[\w-]{1,48}$/.test(name)) return '';
        return typeof frappe.utils.icon === 'function' ? frappe.utils.icon(name, 'sm') : '';
    }
    function render(root, response) {
        root.find('.experience-configured-actions,.experience-configured-metrics').remove();
        const visual = response.visual || {};
        const hex = value => typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value);
        if (hex(visual.primary)) root[0].style.setProperty('--experience-accent', visual.primary);
        else root[0].style.removeProperty('--experience-accent');
        if (hex(visual.secondary)) root[0].style.setProperty('--experience-secondary', visual.secondary);
        else root[0].style.removeProperty('--experience-secondary');
        for (const [field, variable] of [['button_radius', '--experience-action-radius'], ['card_radius', '--experience-card-radius']]) {
            const number = Number(visual[field]);
            if (visual[field] !== null && visual[field] !== undefined && Number.isInteger(number) && number >= 0 && number <= 32)
                root[0].style.setProperty(variable, `${number}px`);
            else root[0].style.removeProperty(variable);
        }
        const height = Number(visual.button_height);
        if (Number.isInteger(height) && height >= 32 && height <= 64)
            root[0].style.setProperty('--experience-button-height', `${height}px`);
        else root[0].style.removeProperty('--experience-button-height');
        const header = root.children('header').first();
        if (!header.length) return;
        const actions = (response.actions || []).filter(x => x && allowed.has(x.action_type) && x.target);
        const metrics = (response.metrics || []).filter(x => x && x.label);
        let anchor = header;
        if (actions.length) {
            const nav = $('<nav class="experience-configured-actions" data-page-section="Quick Actions" aria-label="Quick actions"></nav>');
            actions.forEach(item => {
                const button = $('<button type="button" class="experience-configured-action"></button>');
                button.append($(makeIcon(item.icon)));
                $('<span></span>').text(__(item.label)).appendTo(button);
                button.on('click', () => navigate(item));
                nav.append(button);
            });
            anchor.after(nav); anchor = nav;
        }
        if (metrics.length) {
            const section = $('<section class="experience-configured-metrics" data-page-section="KPI Cards" aria-label="Additional indicators"></section>');
            metrics.forEach(item => {
                const unavailable = Boolean(item.unavailable);
                const button = $('<button type="button" class="experience-configured-metric"></button>');
                const dark = document.documentElement.dataset.theme === 'dark' || document.documentElement.classList.contains('dark') || document.body.classList.contains('dark');
                const colors = (dark ? item.dark_colors : item.light_colors) || [];
                if (Array.isArray(colors) && /^#[0-9a-f]{6}$/i.test(colors[0] || '')) {
                    button[0].style.setProperty('--experience-metric-accent', colors[0]);
                }
                $('<span class="experience-configured-metric-icon"></span>').append($(makeIcon(item.icon))).appendTo(button);
                $('<strong></strong>').text(unavailable ? __('Unavailable') : String(item.value == null ? 0 : item.value)).appendTo(button);
                $('<span></span>').text(__(item.label)).appendTo(button);
                if (unavailable || !['Open Filtered List', 'Open Report', 'Open Workspace'].includes(item.click_action)) {
                    button.prop('disabled', true).attr('aria-disabled', 'true');
                } else {
                    button.on('click', () => {
                        const type = item.click_action;
                        if (type === 'Open Filtered List' && item.doctype) {
                            frappe.route_options = item.filters || {};
                            frappe.set_route('List', item.doctype);
                        } else if (type === 'Open Report' && item.click_reference) {
                            frappe.set_route('query-report', item.click_reference);
                        } else if (type === 'Open Workspace' && item.click_reference) {
                            frappe.set_route('Workspaces', item.click_reference);
                        }
                    });
                }
                section.append(button);
            });
            anchor.after(section);
        }
        applySections(root, response.sections || []);
        const modes = response.modes || {};
        for (const [kind, key, nativeSelector, configuredSelector] of [
            ['actions', 'Quick Actions', '.mw-quick-actions', '.experience-configured-actions'],
            ['metrics', 'KPI Cards', '.mw-summary,.experience-executive-metrics,.ep-preview-summary', '.experience-configured-metrics']
        ]) {
            const visibility = modeVisibility(modes[kind]);
            const native = root.children(nativeSelector);
            const configured = root.children(configuredSelector);
            native.prop('hidden', !visibility.native);
            configured.prop('hidden', !visibility.configured);
        }

    }
    function applySections(root, rules) {
        const overrides = new Map((rules || [])
            .filter(row => row && typeof row.key === 'string')
            .map(row => [row.key, row]));
        const nodes = root.children('[data-page-section]').toArray();
        if (!nodes.length) return;
        // Treat all nodes with the same section key as one group. Built-in and
        // configured cards/actions must move and hide together.
        const groups = new Map();
        nodes.forEach((node, index) => {
            const key = node.dataset.pageSection;
            if (!groups.has(key)) groups.set(key, {key, first: index, nodes: []});
            groups.get(key).nodes.push(node);
            const override = overrides.get(key);
            node.hidden = Boolean(override && override.visible === false);
        });
        const ordered = [...groups.values()].sort((a, b) => {
            const left = overrides.get(a.key), right = overrides.get(b.key);
            const rankA = left ? Number(left.order) : 100 + a.first;
            const rankB = right ? Number(right.order) : 100 + b.first;
            if (a.key === 'Header') return -1;
            if (b.key === 'Header') return 1;
            return rankA - rankB || a.first - b.first;
        });
        // Keep untagged content in place and never move it outside this page.
        const slots = nodes.map(node => {
            const slot = document.createComment('section-slot');
            node.parentNode.insertBefore(slot, node);
            return slot;
        });
        const flattened = ordered.flatMap(group => group.nodes);
        flattened.forEach((node, index) => slots[index].parentNode.insertBefore(node, slots[index]));
        slots.forEach(slot => slot.remove());
    }
    async function mount(root, page, options = {}) {
        const element = root && root[0];
        if (!element) return;
        const token = (requests.get(element) || 0) + 1;
        requests.set(element, token);
        try {
            const result = await frappe.call({method: 'qorg.qorg.experience.page_presentation.get_page_presentation', args: {page, company: options.company || null}});
            if (requests.get(element) !== token || !element.isConnected) return;
            render(root, result.message || {});
        } catch (error) {
            // Preserve last successful configuration on transient failures.
            // Built-in page sections remain usable if optional configuration fails.
        }
    }
    function invalidate(root) {
        const element = root && root[0];
        if (element) requests.set(element, (requests.get(element) || 0) + 1);
    }
    window.experiencePageComponents = {mount, invalidate, modeVisibility};
})();
