(() => {
  const profileCache = new Map();
  const taskState = new WeakMap();

  function renderEmployee(profile) {
    if (!profile) return `<span class="text-ink-gray-5">${__("Unassigned")}</span>`;
    const label = frappe.utils.escape_html(profile.employee_name || profile.name);
    const avatar = frappe.ui.avatar_group.html({ avatars: [{ label, image: profile.image }], max: 1, size: "sm" });
    return `<span class="flex items-center">${avatar}<span class="ms-2 truncate">${label}</span></span>`;
  }

  async function enrichTaskEmployees(rows) {
    if (!rows.length || !frappe.model.can_read("Employee")) return rows;
    const missing = rows.map((row) => row.name).filter((name) => name && !profileCache.has(name));
    if (missing.length) {
      try {
        const profiles = await frappe.xcall(
          "qorg.qorg.project_management.insights_api.get_task_employee_profiles",
          { task_names: missing },
        );
        missing.forEach((name) => profileCache.set(name, profiles?.[name] || null));
      } catch (error) {
        console.error("Unable to load assigned employee profiles", error);
        missing.forEach((name) => profileCache.set(name, null));
      }
    }
    return rows.map((row) => ({ ...row, qorg_employee: profileCache.get(row.name) || null }));
  }

  function renderTasks(frm) {
  		const $wrapper = frm.get_field("tasks_html").$wrapper.empty();
  		if (frm.is_new()) {
  			$wrapper.html(
  				`<p class="text-muted">${__("Save the Project first to add and view its Tasks.")}</p>`
  			);
  			return Promise.resolve();
  		}

  		const project = frm.doc.name;
  		frm.tasks_sort ??= { sort_by: "creation", sort_order: "asc" };
  		const local = taskState.get(frm) || { employee: "" };
  		taskState.set(frm, local);
  		// loading Task's meta also loads task_list.js, whose indicators the Status column reuses
  		const pending = Promise.all([
  			frappe.require("embedded_list.bundle.js"),
  			frappe.model.with_doctype("Task"),
  		]).then(() => {
  			// a refresh while loading starts over with a list of its own
  			if (frm.tasks_list !== pending) return;

  			const can_edit = frappe.model.can_write("Task");
  			const editable = (field, html) => (can_edit ? frm.events.inline_edit_html(field, html) : html);
  			const list = new frappe.ui.EmbeddedList({
  				wrapper: $wrapper,
  				get_page: async ({ start, page_length, txt }) => {
  				let rows;
  				if (local.employee) {
  					const result = await frappe.xcall(
  						"qorg.qorg.project_management.insights_api.get_project_task_rows",
  						{ project, assigned_to: local.employee, ...frm.tasks_sort, start, page_length, txt },
  					);
  					rows = result?.rows || [];
  				} else {
  					rows = await frappe.xcall(
  						"erpnext.projects.doctype.project.project.get_project_tasks",
  						{ project, ...frm.tasks_sort, start, page_length, txt },
  					);
  				}
  				return enrichTaskEmployees(rows || []);
  			},
  				empty_message: __("No Tasks in this Project yet."),
  				add_button: frappe.model.can_create("Task") && {
  					label: __("Add Task"),
  					action: () => frm.events.create_task(frm),
  				},
  				on_row_click: (row) => frm.events.open_task(frm, row.name),
  				columns: [
  					{ label: __("Task Name"), fieldname: "subject" },
  					{
  						label: __("Status"),
  						fieldname: "status",
  						render: (row) => {
  							if (!row.status) return "";
  							// the Task list gives no colour for statuses missing from its map, e.g. ones
  							// added through Customize Form
  							const [label, color] = frappe.get_indicator(row, "Task") || [];
  							const badge = frappe.ui.badge.html({
  								label: label || __(row.status),
  								// badge knows "darkgrey" but not the list view's "dark grey"
  								theme: (color || "gray").replace(" ", ""),
  							});
  							return editable("status", badge);
  						},
  					},
  					{
  						label: __("Priority"),
  						fieldname: "priority",
  						render: (row) => editable("priority", erpnext.utils.task_priority_html(row.priority)),
  					},
  					{
  						label: __("Start Date"),
  						fieldname: "exp_start_date",
  						render: (row) => frappe.datetime.str_to_user(row.exp_start_date, false, true),
  					},
  					{
  						label: __("End Date"),
  						fieldname: "exp_end_date",
  						render: (row) => frappe.datetime.str_to_user(row.exp_end_date, false, true),
  					},
  					{
  						label: __("Progress"),
  						fieldname: "progress",
  						align: "right",
  						render: (row) => frappe.format(flt(row.progress), { fieldtype: "Percent" }),
  					},
  					{
  					label: __("Assigned Employee"),
  					fieldname: "qorg_employee",
  					width: 2,
  					render: (row) => renderEmployee(row.qorg_employee),
  				},
  				{
  						label: __("Assigned To"),
  						render: (row) =>
  							frappe.ui.avatar_group.html({
  								avatars: JSON.parse(row._assign || "[]").map((user) => {
  									const { fullname, image } = frappe.user_info(user);
  									return { label: fullname, image };
  								}),
  								max: 3,
  								size: "sm",
  								add: { title: __("Assign") },
  							}),
  					},
  				],
  			});

  			const $actions = $wrapper.find(".embedded-list-header-actions");
  		const $employee_filter = $('<div class="qorg-task-employee-filter min-w-48"></div>')
  			.insertAfter($actions.find("[data-action='search']"));
  		const employee_control = frappe.ui.form.make_control({
  			parent: $employee_filter[0],
  			render_input: true,
  			df: {
  				fieldtype: "Link",
  				options: "Employee",
  				placeholder: __("Assigned Employee"),
  				get_query: () => ({
  					query: "qorg.qorg.project_management.insights_api.search_project_assignees",
  					filters: { project },
  				}),
  				onchange: () => {
  					local.employee = employee_control.get_value() || "";
  					list.start = 0;
  					list.refresh();
  				},
  			},
  		});
  		employee_control.refresh();
  			new frappe.ui.SortSelector({
  				parent: $actions,
  				doctype: "Task",
  				args: {
  					sort_by: frm.tasks_sort.sort_by,
  					sort_order: frm.tasks_sort.sort_order,
  					options: [
  						{ fieldname: "creation", label: __("Created On") },
  						{ fieldname: "modified", label: __("Last Updated On") },
  						...list.columns
  							.filter((column) => column.fieldname)
  							.map(({ fieldname, label }) => ({ fieldname, label })),
  					],
  				},
  				onchange: (sort_by, sort_order) => {
  					frm.tasks_sort = { sort_by, sort_order };
  					list.refresh();
  				},
  			}).wrapper.insertAfter($actions.find("[data-action='search']"));

  			$wrapper.off(".project_tasks").on("click.project_tasks", ".task-inline-edit", (e) => {
  				e.stopPropagation();
  				const button = e.currentTarget;
  				if ($(button).data("dropdown")) return;

  				const row = list.data[$(button).closest("tr").attr("data-row-idx")];
  				const field = button.dataset.field;
  				const dropdown = new frappe.ui.Dropdown({
  					trigger: button,
  					options: () =>
  						frm.events.task_field_options(frm, row, field, () =>
  							frm.events.reload_task_rows(list)
  						),
  				});
  				$(button).data("dropdown", dropdown);
  				dropdown.open();
  			});

  			// cells are HTML, so the group's add button has no handler of its own
  			$wrapper.on("click.project_tasks", ".es-avatar-group", (e) => {
  				// the avatars only show their user's name on hover, rather than opening the task
  				e.stopPropagation();
  				if (!$(e.target).closest(".es-avatar-group__add").length) return;

  				const row = list.data[$(e.currentTarget).closest("tr").attr("data-row-idx")];
  				frm.events.assign_task(frm, row, () => frm.events.reload_task_rows(list));
  			});

  			list.refresh();
  			return list;
  		});
  		return pending;
  }

  frappe.ui.form.on("Project", {
    setup(frm) {
      frm.events.render_tasks = renderTasks;
    },
  });
})();
