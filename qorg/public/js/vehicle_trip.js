frappe.ui.form.on("Vehicle Trip",{refresh(frm){if(frm.doc.docstatus!==1)return;
 if(!frm.doc.pretrip_inspection)frm.add_custom_button(__("Pre-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Pre-trip"}),__("Create"));
 if(frm.doc.trip_status==="Prepared"&&frm.doc.pretrip_inspection)frm.add_custom_button(__("Start Trip"),()=>call(frm,"start_trip"),__("Actions"));
 if(frm.doc.trip_status==="In Progress")frm.add_custom_button(__("Record Return"),()=>return_trip(frm),__("Actions"));
 if(frm.doc.trip_status==="Returned"&&!frm.doc.posttrip_inspection)frm.add_custom_button(__("Post-trip Inspection"),()=>call(frm,"make_inspection",{inspection_type:"Post-trip"}),__("Create"));
 if(frm.doc.trip_status==="Returned"&&frm.doc.posttrip_inspection&&!frm.doc.vehicle_log)frm.add_custom_button(__("Vehicle Log"),()=>call(frm,"make_log"),__("Create"));
 if(frm.doc.trip_status==="Closed")frm.add_custom_button(__("Request Feedback"),()=>call(frm,"request_feedback"),__("Actions"));
 if((frm.doc.incidents||[]).some(x=>x.action_required&&!x.task))frm.add_custom_button(__("Incident Tasks"),()=>call(frm,"make_incident_actions"),__("Create"));
}});
function call(frm,m,args={}){frappe.call({method:`qorg.qorg.employee_mobility.fleet_api.${m}`,args:{name:frm.doc.name,...args},freeze:true,callback:()=>frm.reload_doc()});}
function return_trip(frm){const d=new frappe.ui.Dialog({title:__("Vehicle Return"),fields:[{fieldname:"closing_odometer",label:__("Closing Odometer"),fieldtype:"Int",reqd:1},{fieldname:"closing_fuel",label:__("Closing Fuel"),fieldtype:"Float"},{fieldname:"end_location",label:__("End Location"),fieldtype:"Data"}],primary_action_label:__("Record Return"),primary_action(v){call(frm,"return_trip",v);d.hide();}});d.show();}
