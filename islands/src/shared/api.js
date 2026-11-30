export async function callMethod(method, args = {}) {
  const frappe = window.frappe;
  if (!frappe?.xcall) throw new Error("Frappe API client is unavailable.");
  return frappe.xcall(method, args);
}
