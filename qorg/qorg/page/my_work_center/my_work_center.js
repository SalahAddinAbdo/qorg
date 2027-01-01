frappe.pages["my-work-center"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My Work Center"), single_column: true });
    const root = $('<div class="experience-my-work"></div>').appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    const defaultCategories = [
        ["workflow", "Pending approvals", "my_work_show_workflow"],
        ["todo", "Assigned tasks", "my_work_show_tasks"],
        ["shared_review", "Shared with me", "my_work_show_tasks"],
        ["mentioned_review", "Mentions awaiting my response", "my_work_show_tasks"],
        ["current_responsibility", "Under my responsibility", "my_work_show_current_user_documents"], ["workflow_current_user", "Other workflow responsibilities", "my_work_show_current_user_documents"],
                ["owned_workflow_drafts", "My draft documents", "my_work_show_owned_drafts"],
        ["evaluation_assignments", "Evaluation assignments", "my_work_show_tasks"],
        ["budget_alerts", "Budget alerts", "my_work_show_alerts"],
        ["project_activities", "Project activities", "my_work_show_tasks"],
        ["project_deliverables", "Project deliverables", "my_work_show_tasks"]
    ];
    root.on('qorg:work-filter', (event, filter) => { if (typeof filter === 'string' && last) { currentFilter = filter; render(last, true); openQueue(filter); } });
    // Start the presentation request alongside work data when the user's company is known.
    // Reuse it only when the resolved company matches, avoiding cross-company content.
    const initialCompany = frappe.defaults?.get_user_default?.('Company') || null;
    let initialPresentation = frappe.call({
        method: 'qorg.qorg.experience.page_presentation.get_page_presentation',
        args: {page: 'my-work-center', company: initialCompany}
    });
    // A rejected prefetch must not become an unhandled promise rejection.
    initialPresentation.catch(() => {});
    let generation = 0;
    let last = null;
    let currentFilter = "all";
    let loading = false;
    let refreshTimer = null;
    let refreshQueued = false;
    let disposed = false;
    const routeTo = item => {
        const route = item?.route;
        if (!Array.isArray(route) || route.length < 2 || route.length > 4 || !["Form", "List", "query-report", "Workspaces"].includes(route[0])) return;
        // Never navigate from a work item to an unrestricted generic List.
        // Providers should supply a permitted Form route for the exact record.
        if (route[0] === 'List') return false;
        frappe.set_route(...route);
        return true;
    };
    const validRoute = item => Array.isArray(item?.route) && item.route.length >= 2 &&
        ['Form', 'query-report', 'Workspaces'].includes(item.route[0]);
    function openQueue(category, section = null) {
        window.experiencePageComponents?.openWorkQueue(section === 'attention' ? 'Needs attention' : section === 'review' ? 'Review requests' : section === 'more' ? 'More work categories' : 'My work records',
            'qorg.qorg.experience.my_work.get_my_work_items', {category, section, company: last?.company || null});
    }
    function dueLabel(value) {
        if (!value) return '';
        const raw = String(value);
        const iso = raw.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
        return iso ? (frappe.datetime?.str_to_user?.(iso) || iso) : raw;
    }
    function rowDescription(item) {
        const text = item.description || (item.provider === 'todo' ? __('Assigned work') :
            (item.source_providers || [item.provider]).join(', '));
        const due = dueLabel(item.due_date);
        return [text, due].filter(Boolean).join(' · ');
    }
    function renderWorkPanel(title, className, items, group, loadingIssue = false, total = items.length) {
        items = items.slice(0, 8);
        return `<section class="mw-panel ${className}" data-page-section="${group === 'attention' ? 'Needs Attention' : group === 'review' ? 'Review Requests' : group === 'more' ? 'More Work Categories' : 'Responsibilities'}"><div class="mw-panel-head"><h3>${escape(__(title))}</h3><span>${items.length} / ${total} ${total > items.length ? `<button class="btn btn-default btn-xs mw-view-all" type="button" data-section="${group}">${escape(__("View all"))}</button>` : ""}</span></div>
        ${items.length ? `<div class="mw-items">${items.map((i, index) => `<button type="button" class="mw-item" data-work-index="${index}" data-work-group="${group}" data-work-key="${escape(String(i.action_id || i.key || ''))}" data-work-provider="${escape(i.provider || '')}"><span class="mw-status" data-severity="${escape(i.severity)}"></span><span class="mw-item-text"><strong title="${escape(i.label)}">${escape(i.label)}</strong><small title="${escape(rowDescription(i))}">${escape(rowDescription(i))}</small></span>${validRoute(i) ? `<span class="mw-open-label">${escape(__("Open"))}</span>` : ''}</button>`).join('')}</div>` : `<p class="mw-empty">${escape(__(loadingIssue ? "Some work sources could not be loaded." : "No items match this view."))}</p>`}</section>`;
    }
    function focusWorkResults() {
        const target = root.find('.mw-filter-summary, .mw-responsibilities:visible, .mw-attention:visible').first();
        if (target.length) {
            target.attr('tabindex', '-1');
            target[0].scrollIntoView({behavior: 'smooth', block: 'nearest'});
            target.trigger('focus');
        }
    }
    function render(data, filterOnly = false) {
        const configuredNodes = filterOnly ? root.children('.experience-configured-actions,.experience-configured-metrics,.experience-linked-widget-metrics,.experience-content-widgets').detach() : $();
        // Filter changes must not recreate the header or its configured actions.
        const stableHeader = filterOnly ? root.find('.mw-header').detach() : $();
        last = data;
        scheduleRefresh(data.settings || {});
        if (data.disabled) { root.html(`<p class="mw-empty">${escape(__("My Work Center is disabled in Experience Settings."))}</p>`); return; }
        const settings = data.settings || {};
        const items = data.items || [];
        const configuredWork = Array.isArray(data.work_content) ? data.work_content : [];
        const categories = data.work_content_managed
            ? configuredWork.map(c => [c.key, c.label || c.key, null, c.section])
            : defaultCategories;
        const enabled = categories.filter(c => !c[2] || settings[c[2]] !== false);
        const providerCounts = data.provider_counts || {};
        const completeCounts = data.counts || {};
        const sourceError = (data.diagnostics || []).some(d => d.status === "error");
        const partial = Number(data.total || 0) > items.length || sourceError;
        const workSections = Object.fromEntries(configuredWork.map(c => [c.key, c.section]));
        
        const attentionCount = Number(data.section_counts?.all?.attention || 0);
        const countContext = {
            all: attentionCount ? `${attentionCount} ${__("need attention")}` : '',
            overdue: Number(completeCounts.overdue || 0) ? __("Requires follow-up") : '',
            workflow: Number(providerCounts.workflow || 0) ? __("Awaiting your review") : '',
            todo: Number(providerCounts.todo || 0) ? __("Assigned to you") : ''
        };
        const cards = [["all", __("All open work"), Number(data.total || 0)]];
        if (settings.my_work_show_overdue !== false) cards.push(["overdue", __("Overdue"), Number(completeCounts.overdue || 0)]);
        if (settings.my_work_show_overdue === false && currentFilter === "overdue") currentFilter = "all";
        enabled.forEach(c => cards.push([c[0], __(c[1]), Number(providerCounts[c[0]] || 0)]));
        
        // The backend partitions the complete queue before applying preview
        // limits. Use that same partition for counts, routes and View all.
        const panelRows = data.section_previews?.[currentFilter] || {};
        const totals = data.section_counts?.[currentFilter] || {};
        const responsibilityRows = panelRows.responsibility || [];
        const attentionRows = panelRows.attention || [];
        const reviewRows = panelRows.review || [];
        const moreRows = panelRows.more || [];
        const selectedCard = cards.find(c => c[0] === currentFilter);
        const visibleCount = Object.values(totals).reduce((sum, count) => sum + Number(count || 0), 0);
        const visible = Object.values(panelRows).flat();
        const resultSummary = currentFilter !== 'all' && selectedCard
            ? `<div class="mw-filter-summary" role="status"><span>${escape(selectedCard[1])}: ${visibleCount} ${escape(__("matching records"))}</span>${visibleCount === 1 && validRoute(visible[0]) ? `<button type="button" class="btn btn-default btn-xs mw-open-selected">${escape(__("Open record"))}</button>` : ""}</div>` : '';
        const boundWidgets = (data.widgets || []).filter(w => w && w.key && !['my_work_assignments', 'attention_center'].includes(w.key) && Array.isArray(w.items));
        const mainCards = cards.filter(c => data.work_content_managed ? ['all','overdue'].includes(c[0]) : ['all','overdue','workflow','todo'].includes(c[0]));
        const extraCards = cards.filter(c => data.work_content_managed ? workSections[c[0]] === 'More Work Categories' : !['all','overdue','workflow','todo'].includes(c[0]));
        const metricIcons = {all: 'file-text', overdue: 'clock', workflow: 'users', todo: 'list', current_responsibility: 'users', workflow_current_user: 'git-branch', owned_workflow_drafts: 'file-text', evaluation_assignments: 'file-text', budget_alerts: 'database', project_activities: 'list', project_deliverables: 'box'};
        const icon = key => typeof frappe.utils.icon === 'function' ? frappe.utils.icon(metricIcons[key] || 'file', 'sm') : '';
        const metric = c => `<button type="button" class="mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action ${currentFilter === c[0] ? 'active' : ''}" data-filter="${escape(c[0])}" aria-pressed="${currentFilter === c[0]}"><span class="mw-metric-icon qorg-home-metric__icon" aria-hidden="true">${icon(c[0])}</span><span class="mw-metric-label">${escape(c[1])}</span><strong>${escape(c[2])}</strong>${countContext[c[0]] ? `<small class="mw-metric-context">${escape(countContext[c[0]])}</small>` : ''}<span class="mw-metric-arrow" aria-hidden="true">${icon('all') ? (typeof frappe.utils.icon === 'function' ? frappe.utils.icon('chevron-right', 'sm') : '') : ''}</span></button>`;
        const html = `<header class="mw-header mw-workspace-header qorg-wp-header" data-page-section="Header"><div class="qorg-wp-identity"><span class="qorg-wp-icon" aria-hidden="true">${icon("all")}</span><div class="mw-header-copy"><span class="mw-eyebrow">${escape(__("Your work overview"))}</span><h2>${escape(__("My Work Center"))}</h2><p>${escape(data.profile || __("Personal workspace"))}${data.company ? " · " + escape(data.company) : ""}</p></div></div><small>${escape(__("Updated"))}: ${escape(data.generated_at ? frappe.datetime.str_to_user(data.generated_at) : "")}</small></header>
        ${resultSummary}
        <section class="mw-summary" hidden style="display:none" data-page-section="KPI Cards" aria-label="${escape(__("Work summary"))}"><div class="mw-cards">${mainCards.map(metric).join('')}</div></section>
        ${(!data.work_content_managed || totals.responsibility > 0 || configuredWork.some(c => c.section === 'My Responsibilities')) ? renderWorkPanel('My responsibilities', 'mw-responsibilities', responsibilityRows, 'responsibility', sourceError, totals.responsibility ?? 0) : ''}
        ${(!data.work_content_managed || totals.attention > 0 || configuredWork.some(c => c.section === 'Needs Attention')) ? renderWorkPanel('Needs attention', 'mw-attention', attentionRows, 'attention', sourceError, totals.attention ?? 0) : ''}
        ${totals.review > 0 ? renderWorkPanel('Review requests', 'mw-review', reviewRows, 'review', sourceError, totals.review) : ''}
        ${totals.more > 0 ? renderWorkPanel('More work categories', 'mw-more-records', moreRows, 'more', sourceError, totals.more) : ''}
        ${extraCards.length ? `<section class="mw-more" hidden style="display:none" data-page-section="More Work Categories"><div class="mw-panel-head"><h3>${escape(__("More work categories"))}</h3></div><div class="mw-secondary">${extraCards.map(metric).join('')}</div></section>` : ''}`;
        root.html(html);
        if (stableHeader.length) root.find('.mw-header').replaceWith(stableHeader);
        root.find('.mw-attention-summary').on('click', () => {
            if (!attentionCount) return;
            currentFilter = 'all';
            render(last);
            root.find('.mw-attention')[0]?.scrollIntoView({behavior: 'smooth', block: 'nearest'});
        });
        root.find('.mw-open-selected').on('click', () => routeTo(visible[0]));
        if (partial) $('<p class="mw-partial" role="status"></p>').text(__("Showing a limited set of results. Summary totals may include more records.")).insertBefore(root.find('.mw-responsibilities'));
        const cols = Math.max(1, Math.min(4, Number(settings.page_card_columns) || 4));
        root.find('.mw-cards').css('--mw-columns', cols);
        root.toggleClass('mw-compact', settings.page_density === 'Compact');
        // Quick actions are controlled exclusively by Experience Settings.
        // Do not append the unrelated global quick-create menu to this header.
        const widgets = boundWidgets;
        if (widgets.length) {
            const panel = $('<section class="mw-panel mw-widgets" data-page-section="Additional Work Views"></section>');
            $('<div class="mw-panel-head"><h3></h3></div>').find('h3').text(__("Additional work views")).end().appendTo(panel);
            const list = $('<div class="mw-widget-list"></div>').appendTo(panel);
            const alreadyDisplayed = new Set(Object.values(data.section_previews?.all || {}).flat().map(i => JSON.stringify(i.route || [i.provider, i.key])));
            let uniqueCount = 0;
            widgets.forEach(w => {
                const unique = (w.items || []).filter(i => {
                    const id = JSON.stringify(i.route || [i.provider, i.key]);
                    if (alreadyDisplayed.has(id)) return false;
                    alreadyDisplayed.add(id); uniqueCount += 1; return true;
                });
                const genuineEmpty = !(w.items || []).length && w.show_empty_state !== false;
                if (!unique.length && !genuineEmpty) return;
                if (genuineEmpty) uniqueCount += 1;
                const group = $('<section class="mw-widget-info"></section>').appendTo(list);
                $('<strong></strong>').text(__(w.label)).appendTo(group);
                const rows = unique.filter(i => currentFilter === 'all' ||
                    (currentFilter === 'overdue' ? i.severity === 'overdue' :
                    (i.source_providers || [i.provider]).includes(currentFilter)));
                if (w.show_item_count !== false) $('<small></small>').text(`${rows.length} ${__("shown")}`).appendTo(group);
                group.toggleClass('mw-widget-compact', w.display_style === 'Compact List');
                if (!rows.length && w.show_empty_state !== false) $('<p class="mw-empty"></p>').text(__("No items match this view.")).appendTo(group);
                rows.forEach(i => {
                    const route = i.route;
                    const valid = validRoute(i);
                    if (w.show_item_actions === false) { $('<span class="mw-widget-label"></span>').text(i.label || i.key || __('Item')).appendTo(group); return; }
                    const action = $('<button type="button" class="mw-widget-action btn btn-default"></button>')
                        .text(i.label || i.key || __("Open"))
                        .prop('disabled', !valid).appendTo(group);
                    if (valid) action.on('click', () => routeTo(i));
                });
            });
            if (uniqueCount) root.append(panel);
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
        root.find('[data-filter]').on('click', function () { currentFilter = $(this).attr('data-filter'); render(last, true); openQueue(currentFilter); });
        root.find('.mw-view-all').on('click', function () { openQueue(currentFilter, $(this).attr('data-section')); });
        root.find('[data-work-index]').on('click', function () { const index = Number($(this).attr('data-work-index')); const group = $(this).attr('data-work-group'); const rows = panelRows[group] || []; if (Number.isInteger(index) && index >= 0 && index < rows.length) routeTo(rows[index]); });
        if (filterOnly) {
            const anchor = root.find('.mw-filter-summary').first();
            if (anchor.length) anchor.after(configuredNodes);
            else root.find('.mw-header').first().after(configuredNodes);
            window.experiencePageComponents?.reapplySections?.(root);
        }
        if (!filterOnly) {
            const company = data.company || null;
            const prefetched = initialPresentation && company === initialCompany ? initialPresentation : null;
            initialPresentation = null;
            window.experiencePageComponents?.mount(root, 'my-work-center', {company, prefetched});
        }
    }
    async function load(silent = false) {
        if (disposed) return;
        if (loading) { refreshQueued = true; return; }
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
        } finally {
            loading = false;
            if (refreshQueued && !disposed) {
                refreshQueued = false;
                if (document.visibilityState === 'visible' && $(wrapper).is(':visible')) load(true);
            }
        }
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
    page.add_menu_item(__("My ToDos"), () => { frappe.route_options = {allocated_to: frappe.session.user, status: "Open"}; frappe.set_route("List", "ToDo"); });
    page.add_menu_item(__("My Settings"), () => frappe.set_route("Form", "User", frappe.session.user));
    $(wrapper).on("show.my_work_center", () => load(Boolean(last)));
    const onVisibility = () => { if (document.visibilityState === 'visible' && $(wrapper).is(':visible')) load(Boolean(last)); };
    document.addEventListener('visibilitychange', onVisibility);
    $(wrapper).on('remove.my_work_center', () => {
        disposed = true;
        generation++;
        if (refreshTimer) clearTimeout(refreshTimer);
        document.removeEventListener('visibilitychange', onVisibility);
        window.experiencePageComponents?.invalidate(root);
    });
    load();
};
