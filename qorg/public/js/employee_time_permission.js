frappe.ui.form.on("Employee Time Permission",{
 setup(frm){frm.set_query("permission_type",()=>({filters:{active:1}}));frm.set_query("task",()=>({filters:frm.doc.project?{project:frm.doc.project}:{name:"__none"}}));},
 project(frm){if(!frm.doc.project)frm.set_value("task",null);},
 refresh(frm){if(frm.doc.docstatus!==1)return;
  if(["Approved","Reconciliation Pending","HR Review"].includes(frm.doc.workflow_state)&&!frm.doc.ledger_entry)frm.add_custom_button(__("Reconcile"),()=>call(frm,"reconcile"),__("Actions"));
  if(frm.doc.timing==="Full Shift"&&!frm.doc.attendance_request)frm.add_custom_button(__("Attendance Request"),()=>call(frm,"make_attendance",true,"Attendance Request"),__("Create"));
  if(["Matched","Exceeded","Not Required"].includes(frm.doc.reconciliation_status)&&frm.doc.processing_status==="Pending"){
   if(frm.doc.treatment==="Convert to Leave")frm.add_custom_button(__("Create Leave"),()=>call(frm,"make_leave",true,"Leave Application"),__("Actions"));
   if(frm.doc.treatment==="Payroll Deduction")frm.add_custom_button(__("Send Payroll"),()=>call(frm,"make_payroll",true,"Additional Salary"),__("Actions"));
   frm.add_custom_button(__("Waive"),()=>call(frm,"waive"),__("Actions"));
  }
 }
});
function call(frm,method,route=false,doctype=null){frappe.call({method:`qorg.qorg.employee_mobility.api.${method}`,args:{name:frm.doc.name},freeze:true,callback:r=>{if(route&&r.message)frappe.set_route("Form",doctype,r.message);else frm.reload_doc();}});}
