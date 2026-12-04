frappe.listview_settings["RxPharmily MediScope Request"] = {
	add_fields: ["status", "response_count"],
	get_indicator(doc) {
		const c = { Published: doc.response_count ? "green" : "blue", Fulfilled: "green", Expired: "orange", Closed: "grey", Cancelled: "red", Removed: "red" }[doc.status];
		return [doc.status === "Published" && doc.response_count ? __("Answered") : __(doc.status), c, "status,=," + doc.status];
	},
	onload(list) {
		list.page.add_inner_button(__("Ask on MediScope"), () => rx_pharmily.ask_mediscope());
	},
};
