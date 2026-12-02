FLEET_FIELDS={
 "Vehicle":[
  {"fieldname":"qorg_fleet_section","label":"Fleet Operations","fieldtype":"Section Break","insert_after":"company"},
  {"fieldname":"qorg_branch","label":"Branch","fieldtype":"Link","options":"Branch","insert_after":"qorg_fleet_section","in_standard_filter":1},
  {"fieldname":"qorg_asset","label":"Asset","fieldtype":"Link","options":"Asset","insert_after":"qorg_branch"},
  {"fieldname":"qorg_capacity","label":"Passenger Capacity","fieldtype":"Int","insert_after":"qorg_asset"},
  {"fieldname":"qorg_fleet_column","fieldtype":"Column Break","insert_after":"qorg_capacity"},
  {"fieldname":"qorg_operational_status","label":"Operational Status","fieldtype":"Select","options":"Available\nAllocated\nIn Trip\nMaintenance\nOut of Service","default":"Available","insert_after":"qorg_fleet_column","in_list_view":1,"in_standard_filter":1},
  {"fieldname":"qorg_vehicle_type","label":"Vehicle Type","fieldtype":"Data","insert_after":"qorg_operational_status","in_standard_filter":1},
 ],
 "Vehicle Log":[
  {"fieldname":"qorg_vehicle_trip","label":"Vehicle Trip","fieldtype":"Link","options":"Vehicle Trip","insert_after":"employee","in_standard_filter":1},
  {"fieldname":"qorg_project","label":"Project","fieldtype":"Link","options":"Project","insert_after":"qorg_vehicle_trip"},
  {"fieldname":"qorg_budget_line","label":"Budget Line","fieldtype":"Link","options":"Budget Line","insert_after":"qorg_project"},
 ]
}
