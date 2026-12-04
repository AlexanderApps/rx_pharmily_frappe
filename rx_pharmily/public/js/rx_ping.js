// Rx Ping (rx_stock): ask the other facilities on MediScope while it's still wanted.
frappe.ui.form.on("Rx Ping", {
	refresh(frm) {
		rx_pharmily.mediscope_button(frm, frm.doc.status === "Open");
	},
});
