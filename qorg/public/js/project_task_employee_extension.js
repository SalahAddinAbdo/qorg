(() => {
  const profileCache = new Map();
  const enhancedLists = new WeakSet();

  function employeeColumn() {
    return {
      label: __("Assigned Employee"),
      fieldname: "qorg_employee",
      width: 2,
      render(row) {
        const profile = row.qorg_employee;
        if (!profile) return `<span class="text-ink-gray-5">${__("Unassigned")}</span>`;
        const label = frappe.utils.escape_html(profile.employee_name || profile.name);
        const avatar = frappe.ui.avatar_group.html({
          avatars: [{ label, image: profile.image }], max: 1, size: "sm",
        });
        return `<span class="flex items-center">${avatar}<span class="ms-2 truncate">${label}</span></span>`;
      },
    };
  }

  async function enrich(rows) {
    if (!rows?.length || !frappe.model.can_read("Employee")) return rows || [];
    const missing = rows.map((row) => row.name).filter((name) => name && !profileCache.has(name));
    if (missing.length) {
      const profiles = await frappe.xcall(
        "qorg.qorg.project_management.insights_api.get_task_employee_profiles",
        { task_names: missing },
      );
      missing.forEach((name) => profileCache.set(name, profiles?.[name] || null));
    }
    return rows.map((row) => ({ ...row, qorg_employee: profileCache.get(row.name) || null }));
  }

  function installEmployeeFilter(frm, list, local) {
    const actions = list?.wrapper?.find?.(".embedded-list-header-actions");
    if (!actions?.length || actions.find(".qorg-task-employee-filter").length) return;
    const holder = $('<div class="qorg-task-employee-filter min-w-48"></div>').prependTo(actions);
    const control = frappe.ui.form.make_control({
      parent: holder[0],
      render_input: true,
      df: {
        fieldtype: "Link",
        options: "Employee",
        placeholder: __("Assigned Employee"),
        get_query: () => ({
          query: "qorg.qorg.project_management.insights_api.search_project_assignees",
          filters: { project: frm.doc.name },
        }),
        onchange: () => {
          local.employee = control.get_value() || "";
          list.start = 0;
          list.refresh();
        },
      },
    });
    control.refresh();
  }

  async function extendExistingList(frm) {
    const list = typeof frm.tasks_list?.then === "function" ? await frm.tasks_list : frm.tasks_list;
    if (!list || enhancedLists.has(list)) return list;
    enhancedLists.add(list);
    const local = { employee: "" };
    const originalGetPage = list.get_page.bind(list);
    list.get_page = async (args = {}) => {
      let rows;
      if (local.employee) {
        const result = await frappe.xcall(
          "qorg.qorg.project_management.insights_api.get_project_task_rows",
          {
            project: frm.doc.name,
            assigned_to: local.employee,
            start: args.start || 0,
            page_length: args.page_length || 50,
            txt: args.txt || "",
            ...(frm.tasks_sort || {}),
          },
        );
        rows = result?.rows || [];
      } else {
        rows = await originalGetPage(args);
      }
      return enrich(rows || []);
    };
    if (!list.columns.some((column) => column.fieldname === "qorg_employee")) {
      const index = list.columns.findIndex((column) => column.label === __("Assigned To"));
      list.columns.splice(index >= 0 ? index : list.columns.length, 0, employeeColumn());
      if (typeof list.render === "function") await list.render();
    }
    installEmployeeFilter(frm, list, local);
    await list.refresh();
    return list;
  }

  async function renderTasksWithEmployee(frm, standardRenderTasks) {
    await frappe.require("embedded_list.bundle.js");
    const Base = frappe.ui.EmbeddedList;
    const local = { employee: "" };
    let createdList = null;

    frappe.ui.EmbeddedList = class QOrgProjectTaskList extends Base {
      constructor(options) {
        const isProjectTaskList = options?.wrapper?.is?.(frm.fields_dict.tasks_html.$wrapper);
        if (isProjectTaskList && frappe.model.can_read("Employee")) {
          const originalGetPage = options.get_page;
          options.columns = [...(options.columns || [])];
          if (!options.columns.some((column) => column.fieldname === "qorg_employee")) {
            const index = options.columns.findIndex((column) => column.label === __("Assigned To"));
            options.columns.splice(index >= 0 ? index : options.columns.length, 0, employeeColumn());
          }
          options.get_page = async (args = {}) => {
            let rows;
            if (local.employee) {
              const result = await frappe.xcall(
                "qorg.qorg.project_management.insights_api.get_project_task_rows",
                {
                  project: frm.doc.name,
                  assigned_to: local.employee,
                  start: args.start || 0,
                  page_length: args.page_length || 50,
                  txt: args.txt || "",
                  ...(frm.tasks_sort || {}),
                },
              );
              rows = result?.rows || [];
            } else {
              rows = await originalGetPage(args);
            }
            return enrich(rows || []);
          };
        }
        super(options);
        if (isProjectTaskList) createdList = this;
      }
    };

    try {
      await standardRenderTasks(frm);
    } catch (error) {
      console.error("Unable to initialize the enhanced Project task list; using the standard list.", error);
      frappe.ui.EmbeddedList = Base;
      frm.tasks_list = null;
      await standardRenderTasks(frm);
      return extendExistingList(frm);
    } finally {
      frappe.ui.EmbeddedList = Base;
    }

    const list = createdList || (typeof frm.tasks_list?.then === "function" ? await frm.tasks_list : frm.tasks_list);
    if (list) {
      enhancedLists.add(list);
      installEmployeeFilter(frm, list, local);
    }
    return list;
  }

  frappe.ui.form.on("Project", {
    setup(frm) {
      const standardRenderTasks = frm.events?.render_tasks;
      if (!standardRenderTasks || standardRenderTasks.__qorg_employee_extension) return;
      const enhancedRenderTasks = async (targetFrm) =>
        renderTasksWithEmployee(targetFrm || frm, standardRenderTasks);
      enhancedRenderTasks.__qorg_employee_extension = true;
      frm.events.render_tasks = enhancedRenderTasks;
    },
    refresh(frm) {
      if (frm.tasks_list) extendExistingList(frm).catch(console.error);
    },
    tasks_tab(frm) {
      if (frm.tasks_list) extendExistingList(frm).catch(console.error);
    },
  });
})();
