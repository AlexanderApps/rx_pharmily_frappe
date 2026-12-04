// Rx Customer Request (rx_stock): ask the other facilities on MediScope for a line still waiting.
frappe.ui.form.on("Rx Customer Request", {
	refresh(frm) {
		const waiting = ["Open", "Partly Fulfilled"].includes(frm.doc.status) && (frm.doc.items || []).some((r) => ["Pending", "Partly", "", undefined, null].includes(r.line_status));
		rx_pharmily.mediscope_button(frm, waiting);
	},
});
