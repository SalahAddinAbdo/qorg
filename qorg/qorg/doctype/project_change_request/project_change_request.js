async function qorg_load_project_team(frm){frm.__project_team=[];if(!frm.doc.project)return;const r=await frappe.call({method:"qorg.qorg.project_management.api.get_project_team_employees",args:{project:frm.doc.project}});frm.__project_team=r.message||[];}
function qorg_team_query(frm){const e=frm.__project_team||[];return{filters:[["Employee","status","=","Active"],["Employee","name",e.length?"in":"=",e.length?e:"__none__"]]};}

frappe.ui.form.on("Project Change Request",{setup(frm){frm.__project_team=[];qorg_set_queries(frm);},async onload(frm){await qorg_load_project_team(frm);qorg_set_queries(frm);},async refresh(frm){await qorg_load_project_team(frm);qorg_set_queries(frm);},async project(frm){await qorg_load_project_team(frm);qorg_set_queries(frm);}});
function qorg_set_queries(frm){frm.set_query("requested_by",()=>qorg_team_query(frm));frm.set_query("implementation_responsible",()=>qorg_team_query(frm));}

// Approval is the standard Submit action. Manual implementation is a
// distinct, audited step after submission, not an optional Workflow state.
frappe.ui.form.on("Project Change Request", {
    refresh(frm) {
        if (frm.doc.docstatus === 1 && frm.doc.status === "Approved" && !frm.doc.change_applied) {
            const transfer = Boolean(frm.doc.budget_transfer_required || (frm.doc.budget_transfer_rows || []).length);
            const action = transfer ? __("Apply Budget Transfer") : __("Confirm Manual Implementation");
            frm.add_custom_button(action, () => {
                frappe.prompt([{fieldname:"evidence", fieldtype:"Small Text", label:__("Implementation Evidence / Reference"), reqd:1}],
                    values => frappe.call({
                        method:"qorg.qorg.project_management.services.change_control.confirm_manual_implementation",
                        args:{name:frm.doc.name, evidence:values.evidence},
                        freeze:true,
                        callback:()=>frm.reload_doc()
                    }), action, __("Confirm"));
            });
        }
    }
});
