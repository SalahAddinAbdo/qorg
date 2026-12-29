frappe.ui.form.on("Vehicle Trip",{refresh(frm){
 if(frm.is_new()||frm.doc.docstatus===2)return;
 const d=frm.doc, workflow=frappe.workflow.get_workflow_name(frm.doctype);
 const admin=frappe.session.user==="Administrator";
 const fleet=admin||frappe.user.has_role(["Fleet User","Fleet Manager","HR Manager","System Manager"]);
 const manager=admin||frappe.user.has_role("Fleet Manager");
 if(!frappe.model.can_write(frm.doctype))return;
 if(!d.actual_departure&&frappe.model.can_create("Vehicle Inspection"))frm.add_custom_button(__("Pre-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Pre-trip"},"Vehicle Inspection"),__("Create"));
 if(d.docstatus!==1)return;
 if((!workflow||d.workflow_state==="Ready")&&d.trip_status==="Ready")frm.add_custom_button(__("Start Trip"),()=>call(frm,"start_trip"),__("Actions"));
 if((!workflow||d.workflow_state==="In Progress")&&d.trip_status==="In Progress")frm.add_custom_button(__("Record Return"),()=>return_trip(frm),__("Actions"));
 if(d.trip_status==="Returned"){
  if(frappe.model.can_create("Vehicle Inspection"))frm.add_custom_button(__("Post-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Post-trip"},"Vehicle Inspection"),__("Create"));
  if(frappe.model.can_create("Vehicle Log"))frm.add_custom_button(__("Vehicle Log"),()=>call(frm,"make_log",{},"Vehicle Log"),__("Create"));
  if(!workflow&&manager)frm.add_custom_button(__("Close Trip"),()=>call(frm,"close_trip"),__("Actions"));
 }
 if(fleet&&["Returned","Closed"].includes(d.trip_status)){
  frm.add_custom_button(__("Confirm Actual Passengers"),()=>confirm_passengers(frm),__("Actions"));
 }
 if(d.trip_status==="Closed"){
  if(fleet&&d.passengers_confirmed)frm.add_custom_button(__("Request Feedback"),()=>request_feedback(frm),__("Actions"));
  if(manager)frm.add_custom_button(__("Reopen for Correction"),()=>frappe.prompt([{fieldname:"reason",fieldtype:"Small Text",label:__("Correction Reason"),reqd:1}],v=>call(frm,"reopen_trip",v)),__("Actions"));
 }
 if(frappe.model.can_create("Task")&&(d.incidents||[]).some(x=>x.action_required&&!x.task))frm.add_custom_button(__("Incident Tasks"),()=>call(frm,"make_incident_actions"),__("Create"));
}});
function call(frm,m,args={},route=null){return frappe.call({method:`qorg.qorg.employee_mobility.fleet_api.${m}`,args:{name:frm.doc.name,...args},freeze:true,callback:r=>{if(route&&r.message)frappe.set_route("Form",route,r.message);else frm.reload_doc();}});}
function return_trip(frm){const d=new frappe.ui.Dialog({title:__("Vehicle Return"),fields:[{fieldname:"closing_odometer",label:__("Closing Odometer"),fieldtype:"Int",reqd:1},{fieldname:"closing_fuel",label:__("Closing Fuel"),fieldtype:"Float",reqd:1},{fieldname:"end_location",label:__("End Location"),fieldtype:"Data"}],primary_action_label:__("Record Return"),primary_action(v){call(frm,"return_trip",v).then(()=>d.hide());}});d.show();}

function confirm_passengers(frm){
 const passengers=frm.doc.passengers||[];
 if(!passengers.length){frappe.confirm(__("Confirm that no passengers travelled?"),()=>frappe.call({method:"qorg.qorg.employee_mobility.fleet_api.confirm_passengers",type:"POST",args:{name:frm.doc.name,passenger_rows:[]},freeze:true}).then(()=>frm.reload_doc()));return;}
 const fields=passengers.map((row,i)=>({fieldname:"passenger_"+i,fieldtype:"Check",
  label:row.full_name||row.employee||row.external_person,
  default:row.attended_trip?1:0}));
 frappe.prompt(fields,values=>{
  const selected=passengers.filter((row,i)=>values["passenger_"+i]).map(row=>row.name);
  frappe.call({method:"qorg.qorg.employee_mobility.fleet_api.confirm_passengers",type:"POST",
   args:{name:frm.doc.name,passenger_rows:selected},freeze:true}).then(()=>frm.reload_doc());
 },__("Confirm the actual passengers who travelled"),__("Confirm"));
}
function request_feedback(frm){
 frappe.call({method:"qorg.qorg.employee_mobility.fleet_api.request_feedback",type:"POST",
  args:{name:frm.doc.name},freeze:true}).then(r=>{
   const m=r.message||{};
   frappe.msgprint(__("Created {0}; existing {1}; employee passengers without a user {2}; external passengers not supported {3}; ambiguous user accounts {4}.",
    [m.created||0,m.existing||0,m.without_user||0,m.external_passengers||0,m.ambiguous_user||0]));
   frm.reload_doc();
  });
}
