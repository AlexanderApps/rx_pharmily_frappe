// RxPharmily Settings: connect this facility to RxPharmily, then share prices.
// Connect: facility email + Terms → emailed code → request → RxPharmily admin approves.
frappe.ui.form.on("RxPharmily Settings", {
	refresh(frm) {
		const api = "rx_pharmily.api.";
		const known = ["Not connected", "Code sent", "Waiting for approval", "Rejected", "Connected"];
		const st = known.includes(frm.doc.status) ? frm.doc.status : "Not connected";
		const esc = frappe.utils.escape_html;
		const msg = {
			"Not connected": __("Not connected. Connect with your facility's email address."),
			"Code sent": __("We emailed a code to {0}. Enter it to send the connection request.", [esc(frm.doc.connection_email || "")]),
			"Waiting for approval": __("Request sent from {0}. A RxPharmily admin is reviewing it; this page updates when they decide.", [esc(frm.doc.connection_email || "")]),
			Rejected: __("RxPharmily declined the request: {0}", [esc(frm.doc.request_message || "")]),
			Connected: __("Connected to {0}.", [esc(frm.doc.facility_name || "")]),
		}[st];
		const colour = { Connected: "green", Rejected: "red", "Waiting for approval": "blue", "Code sent": "blue" }[st] || "gray";
		frm.dashboard.set_headline_alert(
			msg + (frm.doc.request_message && st === "Not connected" ? " " + esc(frm.doc.request_message) : ""),
			colour
		);
		const call = (method, args, freeze) =>
			frappe.call({ method: api + method, args, freeze: true, freeze_message: freeze }).then((r) => {
				frm.reload_doc();
				return r.message;
			});

		if (["Not connected", "Rejected", "Code sent"].includes(st)) {
			frm.add_custom_button(st === "Code sent" ? __("Send a New Code") : __("Connect"), () => connect_dialog(frm, call));
		}
		if (st === "Code sent") {
			frm.add_custom_button(__("Enter Code"), () => code_dialog(frm, call)).addClass("btn-primary");
		}
		if (st === "Waiting for approval") {
			frm.add_custom_button(__("Check Now"), () => call("refresh_status", {}, __("Checking…")));
			frm.add_custom_button(__("Cancel Request"), () =>
				frappe.confirm(__("Withdraw the connection request?"), () => call("cancel_request", {}, __("Cancelling…")))
			);
		}
		if (st === "Connected") {
			frm.add_custom_button(__("Sync Prices Now"), () =>
				call("sync_now", {}, __("Sending prices…")).then((m) => frappe.show_alert({ message: m, indicator: "green" }))
			);
			frm.add_custom_button(__("Disconnect"), () =>
				frappe.confirm(__("Disconnect from RxPharmily? Your prices there are switched off."), () =>
					call("disconnect", {}, __("Disconnecting…"))
				)
			);
		}
	},
});

function connect_dialog(frm, call) {
	frappe.call("rx_pharmily.api.info").then(({ message: info }) => {
		const terms = info.terms_url
			? `<a href="${encodeURI(info.terms_url)}" target="_blank" rel="noopener">${__("Terms of Service and Privacy Policy")}</a>`
			: __("Terms of Service and Privacy Policy");
		const d = new frappe.ui.Dialog({
			title: __("Connect to RxPharmily"),
			fields: [
				{
					fieldname: "help",
					fieldtype: "HTML",
					options: `<p class="text-muted small">${__(
						"Use your facility's email address. It must not be anyone's RxPharmily sign-in: if it is, use another address (e.g. erp@… or name+erp@…). We email it a code; after that a RxPharmily admin approves the connection."
					)}</p>`,
				},
				{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Facility Email"), reqd: 1, default: frm.doc.connection_email },
				{ fieldname: "accept_terms", fieldtype: "Check", label: __("I accept RxPharmily's {0} (version {1})", [terms, info.terms_version]) },
			],
			primary_action_label: __("Send Code"),
			primary_action(v) {
				if (!v.accept_terms) return frappe.msgprint(__("Accept the Terms of Service to continue."));
				call("send_code", v, __("Sending the code…")).then(() => {
					d.hide();
					code_dialog(frm, call);
				});
			},
		});
		d.show();
	});
}

function code_dialog(frm, call) {
	const d = new frappe.ui.Dialog({
		title: __("Enter the code"),
		fields: [
			{ fieldname: "help", fieldtype: "HTML", options: `<p class="text-muted small">${__("Check {0} for the code from RxPharmily.", [frappe.utils.escape_html(frm.doc.connection_email || "")])}</p>` },
			{ fieldname: "code", fieldtype: "Data", label: __("Code"), reqd: 1 },
		],
		primary_action_label: __("Verify and Send Request"),
		primary_action(v) {
			call("verify_code", v, __("Verifying…")).then((r) => {
				d.hide();
				frappe.show_alert({
					message: r.status === "Connected" ? __("Connected to {0}", [r.facility_name]) : __("Request sent. A RxPharmily admin will review it."),
					indicator: "green",
				});
			});
		},
	});
	d.show();
}
