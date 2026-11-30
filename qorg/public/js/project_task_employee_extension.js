(() => {
  const installed = new WeakSet();
  async function enrich(rows) {
    if (!rows.length) return rows;
    const profiles = await frappe.xcall("qorg.qorg.project_management.insights_api.get_task_employee_profiles", { task_names: rows.map(r => r.name) });
    return rows.map(row => ({ ...row, qorg_employee: profiles?.[row.name] || null }));
  }
  async function install(frm) {
    if (!frappe.model.can_read("Employee")) return;
    const pending = frm.tasks_list;
    if (!pending || typeof pending.then !== "function") return;
    const list = await pending;
    if (!list || installed.has(list)) return;
    installed.add(list);
    const originalGetPage = list.get_page.bind(list);
    let employee = "";
    list.get_page = async (args) => {
      let rows;
      if (employee) {
        const result = await frappe.xcall("qorg.qorg.project_management.insights_api.get_project_task_rows", {
          project: frm.doc.name, assigned_to: employee, start: args.start,
          page_length: args.page_length, txt: args.txt, ...frm.tasks_sort,
        });
        rows = result?.rows || [];
      } else rows = await originalGetPage(args);
      return enrich(rows || []);
    };
    const assignedColumn = {
      label: __("Assigned Employee"), fieldname: "qorg_employee", width: 2,
      render: row => {
        const e = row.qorg_employee;
        if (!e) return `<span class="text-ink-gray-5">${__("Unassigned")}</span>`;
        return frappe.ui.avatar_group.html({ avatars: [{ label: e.employee_name || e.name, image: e.image }], max: 1, size: "sm" }) +
          `<span class="ms-2">${frappe.utils.escape_html(e.employee_name || e.name)}</span>`;
      },
    };
    const assignmentIndex = list.columns.findIndex(c => c.label === __("Assigned To"));
    list.columns.splice(assignmentIndex >= 0 ? assignmentIndex : list.columns.length, 0, assignedColumn);
    const actions = list.wrapper.find(".embedded-list-header-actions");
    const holder = $('<div class="qorg-task-employee-filter min-w-48"></div>').prependTo(actions);
    const control = frappe.ui.form.make_control({ parent: holder[0], render_input: true, df: {
      fieldtype: "Link", options: "Employee", label: __("Assigned Employee"), placeholder: __("Assigned Employee"),
      get_query: () => ({ query: "qorg.qorg.project_management.insights_api.search_project_assignees", filters: { project: frm.doc.name } }),
      onchange: () => { employee = control.get_value() || ""; list.start = 0; list.refresh(); },
    }});
    control.refresh();
    list.refresh();
  }
  function schedule(frm) { setTimeout(() => install(frm).catch(console.error), 0); }
  frappe.ui.form.on("Project", { tasks_tab: schedule, refresh: schedule });
})();
