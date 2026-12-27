frappe.ui.form.on("Vehicle Trip",{refresh(frm){
 if(frm.is_new()||frm.doc.docstatus===2)return;
 const d=frm.doc, workflow=frappe.workflow.get_workflow_name(frm.doctype);
 if(!d.actual_departure)frm.add_custom_button(__("Pre-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Pre-trip"},"Vehicle Inspection"),__("Create"));
 if(d.docstatus!==1)return;
 if((!workflow||d.workflow_state==="Ready")&&d.trip_status==="Ready")frm.add_custom_button(__("Start Trip"),()=>call(frm,"start_trip"),__("Actions"));
 if((!workflow||d.workflow_state==="In Progress")&&d.trip_status==="In Progress")frm.add_custom_button(__("Record Return"),()=>return_trip(frm),__("Actions"));
 if(d.trip_status==="Returned"){
  frm.add_custom_button(__("Post-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Post-trip"},"Vehicle Inspection"),__("Create"));
  frm.add_custom_button(__("Vehicle Log"),()=>call(frm,"make_log",{},"Vehicle Log"),__("Create"));
  if(!workflow&&frappe.user.has_role("Fleet Manager"))frm.add_custom_button(__("Close Trip"),()=>call(frm,"close_trip"),__("Actions"));
 }
 if(d.trip_status==="Closed"){
  frm.add_custom_button(__("Request Feedback"),()=>call(frm,"request_feedback"),__("Actions"));
  if(frappe.user.has_role("Fleet Manager"))frm.add_custom_button(__("Reopen for Correction"),()=>frappe.prompt([{fieldname:"reason",fieldtype:"Small Text",label:__("Correction Reason"),reqd:1}],v=>call(frm,"reopen_trip",v)),__("Actions"));
 }
 if((d.incidents||[]).some(x=>x.action_required&&!x.task))frm.add_custom_button(__("Incident Tasks"),()=>call(frm,"make_incident_actions"),__("Create"));
}});
function call(frm,m,args={},route=null){return frappe.call({method:`qorg.qorg.employee_mobility.fleet_api.${m}`,args:{name:frm.doc.name,...args},freeze:true,callback:r=>{if(route&&r.message)frappe.set_route("Form",route,r.message);else frm.reload_doc();}});}
function return_trip(frm){const d=new frappe.ui.Dialog({title:__("Vehicle Return"),fields:[{fieldname:"closing_odometer",label:__("Closing Odometer"),fieldtype:"Int",reqd:1},{fieldname:"closing_fuel",label:__("Closing Fuel"),fieldtype:"Float",reqd:1},{fieldname:"end_location",label:__("End Location"),fieldtype:"Data"}],primary_action_label:__("Record Return"),primary_action(v){call(frm,"return_trip",v).then(()=>d.hide());}});d.show();}
