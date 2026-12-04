// A MediScope request made from ERPNext: Refresh for new answers, then mark it fulfilled
// (pick the answer you went with), close it or cancel it. Those go to RxPharmily too.
frappe.ui.form.on("RxPharmily MediScope Request", {
	refresh(frm) {
		frm.disable_save();
		const open = ["Published", "Expired"].includes(frm.doc.status);
		const call = (method, args) => frappe.call({ method: "rx_pharmily.mediscope_ask." + method, args, freeze: true }).then(() => frm.reload_doc());
		if (open) {
			frm.add_custom_button(__("Refresh"), () => call("refresh", { name: frm.doc.name }));
			if ((frm.doc.responses || []).length) {
				frm.page.set_primary_action(__("Fulfilled"), () => {
					const d = new frappe.ui.Dialog({
						title: __("Which answer did you go with?"),
						fields: [
							{
								fieldtype: "Select",
								fieldname: "response",
								label: __("Answer"),
								reqd: 1,
								options: frm.doc.responses.map((r) => ({
									value: r.response_id,
									label: `${r.facility} · ${__(r.availability)} · ${r.facility_where_available} · ${format_currency(r.cost, r.currency)}`,
								})),
							},
						],
						primary_action_label: __("Mark Fulfilled"),
						primary_action: (v) => {
							d.hide();
							call("act", { name: frm.doc.name, action: "fulfil", response_id: v.response });
						},
					});
					d.show();
				});
			}
			frm.add_custom_button(__("Close"), () => frappe.confirm(__("Close this request? Facilities can't answer it any more."), () => call("act", { name: frm.doc.name, action: "close" })), __("More"));
			frm.add_custom_button(__("Cancel Request"), () => frappe.confirm(__("Cancel this request?"), () => call("act", { name: frm.doc.name, action: "cancel" })), __("More"));
		}
		if (frm.doc.source_doctype && frm.doc.source_name) {
			frm.add_custom_button(__(frm.doc.source_doctype), () => frappe.set_route("Form", frm.doc.source_doctype, frm.doc.source_name));
		}
		frm.get_field("responses_html").$wrapper.html(rx_pharmily_answers(frm.doc));
		const ind = { Published: "blue", Fulfilled: "green", Expired: "orange", Closed: "grey", Cancelled: "red", Removed: "red" }[frm.doc.status];
		frm.page.set_indicator(__(frm.doc.status), ind);
		if (open && !(frm.doc.responses || []).length) frm.set_intro(__("No answers yet. They're fetched every hour, or press Refresh."), "blue");
	},
});

function rx_pharmily_answers(doc) {
	const esc = frappe.utils.escape_html;
	const rows = doc.responses || [];
	if (!rows.length) return `<div class="text-muted small">${__("No answers yet.")}</div>`;
	return rows
		.map(
			(r) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:10px 12px;margin-bottom:8px;border:1px solid ${r.chosen ? "var(--green-500, var(--primary))" : "var(--border-color)"};border-radius:var(--border-radius-md)">
			<div>
				<div><b>${esc(r.facility || "")}</b> ${r.chosen ? `<span class="indicator-pill green">${__("Chosen")}</span>` : ""}
					<span class="text-muted small">${esc(r.region || "")}</span></div>
				<div class="small">${__(r.availability)} · ${esc(r.facility_where_available || "")}${r.address ? ` · <span class="text-muted">${esc(r.address)}</span>` : ""}</div>
				${r.comment ? `<div class="small text-muted" style="white-space:pre-line">${esc(r.comment)}</div>` : ""}
			</div>
			<div style="text-align:right;white-space:nowrap">
				<div><b>${format_currency(r.cost, r.currency)}</b></div>
				${r.phone ? `<a class="small" href="tel:${esc(r.phone)}">${esc(r.phone)}</a>` : ""}
				<div class="small text-muted">${r.received_on ? frappe.datetime.comment_when(r.received_on) : ""}</div>
			</div>
		</div>`,
		)
		.join("");
}
