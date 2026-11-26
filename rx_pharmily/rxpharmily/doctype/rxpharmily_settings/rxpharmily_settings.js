// RxPharmily Settings: link the facility's connector account, then share prices.
frappe.ui.form.on("RxPharmily Settings", {
	refresh(frm) {
		const api = "rx_pharmily.api.";
		const linked = frm.doc.status === "Linked";
		const colour = { Linked: "green", "Re-link needed": "red" }[frm.doc.status] || "gray";
		frm.dashboard.set_headline_alert(
			linked
				? __("Linked to {0} as {1}.", [frappe.utils.escape_html(frm.doc.facility_name), frappe.utils.escape_html(frm.doc.connector_email)])
				: frm.doc.status === "Re-link needed"
					? __("RxPharmily no longer accepts the link. Link again with the connector account.")
					: __("Not linked. A RxPharmily admin creates your facility's connector account; link with it here."),
			colour
		);
		frm.add_custom_button(linked ? __("Re-link") : __("Link"), () => {
			if (frm.is_dirty()) return frappe.msgprint(__("Save first."));
			const d = new frappe.ui.Dialog({
				title: __("Link RxPharmily"),
				fields: [
					{ fieldname: "help", fieldtype: "HTML", options: `<p class="text-muted small">${__("Sign in with your facility's connector account (from the RxPharmily admin), not a person's. The password isn't stored.")}</p>` },
					{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Connector Email"), reqd: 1, default: frm.doc.connector_email },
					{ fieldname: "password", fieldtype: "Password", label: __("Password"), reqd: 1 },
				],
				primary_action_label: __("Link"),
				primary_action(v) {
					frappe.call({ method: api + "link", args: v, freeze: true, freeze_message: __("Signing in…") }).then((r) => {
						d.hide();
						frappe.show_alert({ message: __("Linked to {0}", [r.message.facility_name]), indicator: "green" });
						frm.reload_doc();
					});
				},
			});
			d.show();
		});
		if (linked) {
			frm.add_custom_button(__("Sync Prices Now"), () =>
				frappe.call({ method: api + "sync_now", freeze: true, freeze_message: __("Sending prices…") }).then((r) => {
					frappe.show_alert({ message: r.message, indicator: "green" });
					frm.reload_doc();
				})
			);
			frm.add_custom_button(__("Unlink"), () =>
				frappe.confirm(__("Stop sharing with RxPharmily? Your prices there are switched off and the link is removed."), () =>
					frappe.call({ method: api + "unlink" }).then(() => frm.reload_doc())
				)
			);
		}
	},
});
