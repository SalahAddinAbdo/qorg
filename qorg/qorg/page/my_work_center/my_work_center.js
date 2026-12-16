frappe.pages["my-work-center"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My Work Center"), single_column: true });
    const root = $('<div class="experience-my-work"></div>').appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    const categories = [
        ["workflow", "Pending approvals", "my_work_show_workflow"],
        ["todo", "Assigned tasks", "my_work_show_tasks"],
        ["current_responsibility", "Under my responsibility", "my_work_show_current_user_documents"], ["workflow_current_user", "Other workflow responsibilities", "my_work_show_current_user_documents"],
                ["owned_workflow_drafts", "My draft documents", "my_work_show_owned_drafts"],
        ["evaluation_assignments", "Evaluation assignments", "my_work_show_tasks"],
        ["budget_alerts", "Budget alerts", "my_work_show_alerts"],
        ["project_activities", "Project activities", "my_work_show_tasks"],
        ["project_deliverables", "Project deliverables", "my_work_show_tasks"]
    ];
    let generation = 0;
    let last = null;
    let currentFilter = "all";
    let timer = null;
    let loading = false;
    let refreshTimer = null;
    const routeTo = item => {
        const route = item.route;
        if (!Array.isArray(route) || !route.length || !["Form", "List", "query-report", "Workspaces"].includes(route[0])) return;
        frappe.set_route(...route);
    };
    function renderWorkPanel(title, className, items, group) {
        return `<section class="mw-panel ${className}" data-page-section="${group === 'attention' ? 'Needs Attention' : 'Responsibilities'}"><div class="mw-panel-head"><h3>${escape(__(title))}</h3><span>${items.length} ${escape(__("shown"))}</span></div>
        ${items.length ? `<div class="mw-items">${items.map((i, index) => `<button type="button" class="mw-item" data-work-index="${index}" data-work-group="${group}" data-work-key="${escape(String(i.action_id || i.key || ''))}" data-work-provider="${escape(i.provider || '')}"><span class="mw-status" data-severity="${escape(i.severity)}"></span><span class="mw-item-text"><strong>${escape(i.label)}</strong><small>${escape(i.description || (i.source_providers || [i.provider]).join(', '))}</small></span><span class="mw-due">${escape(i.due_date || '')}</span></button>`).join('')}</div>` : `<p class="mw-empty">${escape(__("No items match this view."))}</p>`}</section>`;
    }
    function render(data) {
        last = data;
        scheduleRefresh(data.settings || {});
        if (data.disabled) { root.html(`<p class="mw-empty">${escape(__("My Work Center is disabled in Experience Settings."))}</p>`); return; }
        const settings = data.settings || {};
        const items = data.items || [];
        const enabled = categories.filter(c => settings[c[2]] !== false);
        const available = items.filter(i => (i.source_providers || [i.provider]).some(p => enabled.some(c => c[0] === p)));
        const providerCounts = data.provider_counts || {};
        const completeCounts = data.counts || {};
        const partial = Number(data.total || 0) > items.length || (data.diagnostics || []).some(d => d.status === "error");
        const cards = [["all", __("All open work"), Number(data.total || 0)]];
        if (settings.my_work_show_overdue !== false) cards.push(["overdue", __("Overdue"), Number(completeCounts.overdue || 0)]);
        if (settings.my_work_show_overdue === false && currentFilter === "overdue") currentFilter = "all";
        enabled.forEach(c => cards.push([c[0], __(c[1]), Number(providerCounts[c[0]] || 0)]));
        const visible = available.filter(i => currentFilter === "all" || (currentFilter === "overdue" ? i.severity === "overdue" : (i.source_providers || [i.provider]).includes(currentFilter)));
        const boundWidgets = (data.widgets || []).filter(w => w && w.key && Array.isArray(w.items));
        const mainCards = cards.filter(c => ['all','overdue','workflow','todo'].includes(c[0]));
        const extraCards = cards.filter(c => !['all','overdue','workflow','todo'].includes(c[0]));
        const metricIcons = {all: 'file-text', overdue: 'clock', workflow: 'users', todo: 'check-square', current_responsibility: 'users', workflow_current_user: 'git-branch', owned_workflow_drafts: 'file-text', evaluation_assignments: 'bar-chart', budget_alerts: 'database', project_activities: 'list', project_deliverables: 'box'};
        const icon = key => typeof frappe.utils.icon === 'function' ? frappe.utils.icon(metricIcons[key] || 'file', 'sm') : '';
        const metric = c => `<button type="button" class="mw-card ${currentFilter === c[0] ? 'active' : ''}" data-filter="${escape(c[0])}" aria-pressed="${currentFilter === c[0]}"><span class="mw-metric-icon" aria-hidden="true">${icon(c[0])}</span><span class="mw-metric-label">${escape(c[1])}</span><strong>${escape(c[2])}</strong><span class="mw-metric-arrow" aria-hidden="true">${icon('all') ? (typeof frappe.utils.icon === 'function' ? frappe.utils.icon('chevron-right', 'sm') : '') : ''}</span></button>`;
        const html = `<header class="mw-header" data-page-section="Header"><div><span class="mw-eyebrow">${escape(__("Your work overview"))}</span><h2>${escape(__("My Work Center"))}</h2><p>${escape(data.profile || __("Personal workspace"))}${data.company ? " · " + escape(data.company) : ""}</p></div><small>${escape(__("Updated"))}: ${escape(data.generated_at ? frappe.datetime.str_to_user(data.generated_at) : "")}</small></header>
        <section class="mw-summary" data-page-section="KPI Cards" aria-label="${escape(__("Work summary"))}"><div class="mw-cards">${mainCards.map(metric).join('')}</div></section>
        ${renderWorkPanel('My responsibilities', 'mw-responsibilities', visible.filter(i => !['critical', 'overdue'].includes(i.severity)), 'responsibility')}
        ${renderWorkPanel('Needs attention', 'mw-attention', visible.filter(i => ['critical', 'overdue'].includes(i.severity)), 'attention')}
        ${extraCards.length ? `<section class="mw-more" data-page-section="More Work Categories"><div class="mw-panel-head"><h3>${escape(__("More work categories"))}</h3></div><div class="mw-secondary">${extraCards.map(metric).join('')}</div></section>` : ''}`;
        root.html(html);
        if (partial) $('<p class="mw-partial" role="status"></p>').text(__("Showing a limited set of results. Summary totals may include more records.")).insertBefore(root.find('.mw-responsibilities'));
        const cols = Math.max(1, Math.min(4, Number(settings.page_card_columns) || 4));
        root.find('.mw-cards').css('--mw-columns', cols);
        root.toggleClass('mw-compact', settings.page_density === 'Compact');
        if (settings.my_work_show_actions !== false && Array.isArray(data.quick_actions) && data.quick_actions.length) {
            const actions = $('<nav class="mw-quick-actions" data-page-section="Quick Actions" aria-label="Quick actions"></nav>');
            data.quick_actions.forEach(item => {
                if (!item.doctype || !item.label) return;
                $('<button type="button" class="btn btn-default"></button>')
                    .text(__(item.label))
                    .on('click', () => frappe.new_doc(item.doctype))
                    .appendTo(actions);
            });
            root.find('.mw-header').append(actions);
        }
        const widgets = boundWidgets;
        if (widgets.length) {
            const panel = $('<section class="mw-panel mw-widgets" data-page-section="Additional Work Views"></section>');
            $('<div class="mw-panel-head"><h3></h3></div>').find('h3').text(__("Additional work views")).end().appendTo(panel);
            const list = $('<div class="mw-widget-list"></div>').appendTo(panel);
            const displayed = new Set(available.map(i => i.action_id || `${i.provider || "unknown"}:${i.key || JSON.stringify(i.route || [])}`));
            widgets.forEach(w => {
                const group = $('<div class="mw-widget-info"></div>').appendTo(list);
                $('<strong></strong>').text(__(w.label)).appendTo(group);
                $('<small></small>').text(`${w.count} ${__("items")}`).appendTo(group);
                if (!w.items.length) $('<span></span>').text(__("No current items")).appendTo(group);
                w.items.filter(i => currentFilter === "all" ||
                    (currentFilter === "overdue" ? i.severity === "overdue" :
                    (i.source_providers || [i.provider]).includes(currentFilter))).forEach(i => {
                    const identity = i.action_id || `${i.provider || "unknown"}:${i.key || JSON.stringify(i.route || [])}`;
                    if (displayed.has(identity)) return;
                    displayed.add(identity);
                    const action = $('<button type="button" class="btn btn-default"></button>').text(i.label || i.key || __("Open"));
                    action.on('click', () => routeTo(i));
                    group.append(action);
                });
            });
            if (displayed.size === available.length) $('<p class="mw-empty"></p>').text(__("No items match this view.")).appendTo(panel);
            root.append(panel);
        }
        if (settings.my_work_show_recent !== false && (data.recent_activity || []).length) {
            const panel = $('<section class="mw-panel mw-recent" data-page-section="Recent Activity"></section>').appendTo(root);
            $('<div class="mw-panel-head"><h3></h3></div>').find('h3').text(__("Recently completed"))
                .end().appendTo(panel);
            (data.recent_activity || []).forEach(item => {
                const row = $('<button type="button" class="mw-item"></button>').appendTo(panel);
                $('<span class="mw-item-text"></span>').text(item.label || __("Completed item")).appendTo(row);
                $('<small></small>').text(item.completed_at ? frappe.datetime.str_to_user(item.completed_at) : "").appendTo(row);
                row.on('click', () => routeTo(item));
            });
        }
        root.find('[data-filter]').on('click' , function () { currentFilter = $(this).attr('data-filter'); render(last); });
        root.find('[data-work-index]').on('click', function () { const index = Number($(this).attr('data-work-index')); const group = $(this).attr('data-work-group'); const rows = visible.filter(i => group === 'attention' ? ['critical', 'overdue'].includes(i.severity) : !['critical', 'overdue'].includes(i.severity)); if (Number.isInteger(index) && index >= 0 && index < rows.length) routeTo(rows[index]); });
        window.experiencePageComponents?.mount(root, 'my-work-center', {company: data.company || null});
    }
    async function load(silent = false) {
        if (loading) return;
        loading = true;
        const request = ++generation;
        if (!silent || !last) root.html(`<div class="mw-empty" role="status">${escape(__("Loading your work..."))}</div>`);
        try {
            const response = await frappe.call({ method: "qorg.qorg.experience.my_work.get_my_work", args: { limit: 50 } });
            if (request === generation) render(response.message || {});
        } catch (error) {
            if (request === generation) {
                if (last) { root.find('.mw-refresh-alert').remove(); $('<p class="mw-partial mw-refresh-alert" role="alert"></p>').text(__("Refresh failed; showing previously loaded results.")).prependTo(root); }
                else root.html(`<div class="mw-empty" role="alert">${escape(__("Your work could not be loaded. Please refresh."))}</div>`);
            }
        } finally { loading = false; }
    }
    function scheduleRefresh(settings) {
        if (refreshTimer) clearTimeout(refreshTimer);
        const seconds = Math.max(60, Math.min(3600, Number(settings?.page_refresh_seconds) || 300));
        refreshTimer = setTimeout(() => {
            if (document.visibilityState === "visible" && $(wrapper).is(":visible")) load(true);
            else scheduleRefresh(settings);
        }, seconds * 1000);
    }
    page.set_primary_action(__("Refresh"), load, "refresh");
    page.add_menu_item(__("My ToDos"), () => frappe.set_route("List", "ToDo"));
    page.add_menu_item(__("My Settings"), () => frappe.set_route("Form", "User", frappe.session.user));
    $(wrapper).on("show.my_work_center", () => load(Boolean(last)));
    const onVisibility = () => { if (document.visibilityState === 'visible' && $(wrapper).is(':visible')) load(Boolean(last)); };
    document.addEventListener('visibilitychange', onVisibility);
    $(wrapper).on('remove.my_work_center', () => { if (refreshTimer) clearTimeout(refreshTimer); document.removeEventListener('visibilitychange', onVisibility); window.experiencePageComponents?.invalidate(root); });
    load();
};
