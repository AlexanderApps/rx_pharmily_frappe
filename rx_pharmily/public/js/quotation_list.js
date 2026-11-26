frappe.listview_settings["Quotation"] = frappe.listview_settings["Quotation"] || {};
(function (s) {
	const prev = s.onload;
	s.onload = function (list) {
		if (prev) prev(list);
		if (frappe.model.can_create("Quotation")) list.page.add_inner_button(__("Get from RxPharmily"), () => rx_pharmily.get_from("open"));
	};
})(frappe.listview_settings["Quotation"]);
