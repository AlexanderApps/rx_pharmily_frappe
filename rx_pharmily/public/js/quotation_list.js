frappe.listview_settings["Quotation"] = frappe.listview_settings["Quotation"] || {};
(function (s) {
	const prev = s.onload;
	s.onload = function (list) {
		if (prev) prev(list);
		if (!frappe.boot.rx_pharmily_on) return; // switched off in Rx Setup
		if (frappe.model.can_create("Quotation")) list.page.add_inner_button(__("Get from RxPharmily"), () => rx_pharmily.get_from("open"));
		// "Quote" on the POS's RxPharmily panel opens this list for one RFQ
		let want = null;
		try {
			want = JSON.parse(localStorage.getItem("rx_pharmily_quote") || "null");
			localStorage.removeItem("rx_pharmily_quote");
		} catch (e) {}
		if (want && want.id && Date.now() - want.at < 120000 && frappe.model.can_create("Quotation")) rx_pharmily.get_from("open", want.id);
	};
})(frappe.listview_settings["Quotation"]);
