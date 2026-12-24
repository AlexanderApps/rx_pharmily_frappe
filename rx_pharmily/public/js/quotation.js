// Quotation: send a submitted quote made from an RxRFQ back to RxPharmily.
frappe.ui.form.on("Quotation", {
	refresh(frm) {
		if (!frappe.boot.rx_pharmily_on || !frm.doc.rx_pharmily_rfq_id || frm.doc.docstatus !== 1) return;
		const sent = !!frm.doc.rx_pharmily_sent_on;
		if (sent) {
			frm.dashboard.add_comment(
				__("Sent to RxPharmily for {0} on {1}.", [frappe.utils.escape_html(frm.doc.rx_pharmily_rfq), frappe.datetime.str_to_user(frm.doc.rx_pharmily_sent_on)]),
				"green",
				true
			);
		}
		frm.add_custom_button(sent ? __("Send to RxPharmily Again") : __("Send to RxPharmily"), () => {
			const msg = sent
				? __("Replace your quote for {0} on RxPharmily with this Quotation?", [frm.doc.rx_pharmily_rfq])
				: __("Send this Quotation to RxPharmily as your quote for {0}? Quantities and rates go in the RFQ's units; taxes and charges as additional costs.", [frm.doc.rx_pharmily_rfq]);
			frappe.confirm(msg, () =>
				frappe
					.call({ method: "rx_pharmily.respond.send_quotation", args: { name: frm.doc.name }, freeze: true, freeze_message: __("Sending to RxPharmily…") })
					.then((r) => {
						frappe.show_alert({ message: r.message.replaced ? __("Quote replaced on RxPharmily") : __("Quote sent to RxPharmily"), indicator: "green" });
						frm.reload_doc();
					})
			);
		});
	},
});
