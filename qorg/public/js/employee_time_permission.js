frappe.ui.form.on("Employee Time Permission",{
 setup(frm){frm.set_query("permission_type",()=>({filters:{active:1}}));frm.set_query("task",()=>({filters:frm.doc.project?{project:frm.doc.project}:{name:"__none"}}));},
 project(frm){if(!frm.doc.project)frm.set_value("task",null);},
 refresh(frm){if(frm.doc.docstatus!==1)return;
  if(frappe.session.user!=="Administrator"&&!["HR Manager","HR User","System Manager"].some(role=>frappe.user.has_role(role)))return;
  if(!["Matched","Exceeded","Not Required"].includes(frm.doc.reconciliation_status)&&!frm.doc.ledger_entry)frm.add_custom_button(__("Reconcile"),()=>call(frm,"reconcile"),__("Actions"));
  if(frm.doc.workflow_state==="Closed"&&frm.doc.processing_status==="Completed"&&frappe.user.has_role("HR Manager"))frm.add_custom_button(__("Reopen Processing"),()=>frappe.prompt([{fieldname:"reason",fieldtype:"Small Text",label:__("Correction Reason"),reqd:1}],v=>call(frm,"reopen_processing",false,null,v)),__("Actions"));
  if(["Matched","Exceeded","Not Required"].includes(frm.doc.reconciliation_status)&&frappe.user.has_role("HR Manager"))frm.add_custom_button(__("Reopen Reconciliation"),()=>frappe.prompt([{fieldname:"reason",fieldtype:"Small Text",label:__("Correction Reason"),reqd:1}],v=>call(frm,"reopen_reconciliation",false,null,v)),__("Actions"));
  if(frm.doc.timing==="Full Shift"&&!frm.doc.attendance_request)frm.add_custom_button(__("Attendance Request"),()=>call(frm,"make_attendance",true,"Attendance Request"),__("Create"));
  if(["Matched","Exceeded","Not Required"].includes(frm.doc.reconciliation_status)&&frm.doc.processing_status==="Pending"){
   if(frm.doc.treatment==="Convert to Leave")frm.add_custom_button(__("Create Leave"),()=>call(frm,"make_leave",true,"Leave Application"),__("Actions"));
   if(frm.doc.treatment==="Payroll Deduction")frm.add_custom_button(__("Send Payroll"),()=>call(frm,"make_payroll",true,"Additional Salary"),__("Actions"));
   frm.add_custom_button(__("Waive"),()=>frappe.prompt([{fieldname:"notes",fieldtype:"Small Text",label:__("Waiver Reason"),reqd:1}],v=>call(frm,"waive",false,null,v)),__("Actions"));
  }
 }
});
function call(frm,method,route=false,doctype=null,args={}){frappe.call({method:`qorg.qorg.employee_mobility.api.${method}`,args:{name:frm.doc.name,...args},freeze:true,callback:r=>{if(route&&r.message)frappe.set_route("Form",doctype,r.message);else frm.reload_doc();}});}
