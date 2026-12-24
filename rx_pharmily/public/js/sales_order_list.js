frappe.listview_settings["Sales Order"] = frappe.listview_settings["Sales Order"] || {};
(function (s) {
	const prev = s.onload;
	s.onload = function (list) {
		if (prev) prev(list);
		if (!frappe.boot.rx_pharmily_on) return; // switched off in Rx Setup
		if (frappe.model.can_create("Sales Order")) list.page.add_inner_button(__("Get from RxPharmily"), () => rx_pharmily.get_from("awarded"));
	};
})(frappe.listview_settings["Sales Order"]);
