// Ask on MediScope: "does anyone have this?" to the other facilities on RxPharmily.
// Used on Rx Ping and Rx Customer Request (and the MediScope page); answers come back to
// the RxPharmily MediScope Request it makes.
frappe.provide("rx_pharmily");

rx_pharmily.ask_mediscope = function ({ source_doctype, source_name, product, item } = {}) {
	frappe.call({ method: "rx_pharmily.mediscope_ask.defaults", args: { source_doctype, source_name } }).then(({ message: m }) => {
		const lines = m.lines.length ? m.lines : [{ product: product || "", item: item || null, qty: null }];
		const label = (l) => l.product + (l.qty ? ` × ${+parseFloat(l.qty).toFixed(2)}` : "");
		const note = (l) => (l.qty ? __("Need {0}.", [+parseFloat(l.qty).toFixed(2)]) : "");
		const d = new frappe.ui.Dialog({
			title: __("Ask on MediScope"),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "already",
					options: m.open.length
						? `<div class="alert alert-info small" style="margin-bottom:8px">${__("Already asked")}: ${m.open
								.map((a) => `<a href="/app/rxpharmily-mediscope-request/${encodeURIComponent(a.name)}">${frappe.utils.escape_html(a.product)}</a> (${__(a.status)}, ${a.response_count} ${__("answers")})`)
								.join(", ")}</div>`
						: "",
				},
				{
					fieldtype: "Select",
					fieldname: "line",
					label: __("Line"),
					options: lines.map((l, i) => ({ value: String(i), label: label(l) })),
					default: "0",
					hidden: lines.length < 2,
					onchange: () => {
						const l = lines[+d.get_value("line")];
						d.set_value("product", l.product);
						d.set_value("comment", note(l));
					},
				},
				{ fieldtype: "Data", fieldname: "product", label: __("Looking For"), reqd: 1, default: lines[0].product, description: __("Name, strength and form, as another pharmacy would search for it.") },
				{ fieldtype: "Small Text", fieldname: "comment", label: __("Note"), default: note(lines[0]), description: __("Quantity, pack, how soon. Seen by every facility you ask.") },
				{ fieldtype: "HTML", fieldname: "photo", label: __("Photo") },
				{ fieldtype: "Section Break" },
				{ fieldtype: "Datetime", fieldname: "deadline", label: __("Answers By"), default: m.deadline, reqd: 1 },
				{ fieldtype: "Column Break" },
				{
					fieldtype: "Select",
					fieldname: "visibility",
					label: __("Ask"),
					options: [
						{ value: "All", label: __("Every facility") },
						{ value: "Region", label: __("Facilities in my region") },
					],
					default: "All",
				},
			],
			primary_action_label: __("Ask"),
			primary_action: (v) => {
				const l = lines[+(v.line || 0)];
				frappe
					.call({
						method: "rx_pharmily.mediscope_ask.ask",
						args: { ...v, item: l.item, source_doctype, source_name, branch: m.branch, image: photo ? photo.value() : null },
						freeze: true,
						freeze_message: __("Asking on RxPharmily…"),
					})
					.then(({ message: name }) => {
						d.hide();
						frappe.show_alert({ message: __("Asked on MediScope. Answers show on {0}.", [`<a href="/app/rxpharmily-mediscope-request/${encodeURIComponent(name)}">${name}</a>`]), indicator: "green" }, 8);
						cur_frm && cur_frm.doctype === source_doctype && cur_frm.reload_doc();
					});
			},
		});
		d.show();
		// a photo of the pack, as the app allows (rx_photo.js)
		const photo = rx_pharmily.photo_input ? rx_pharmily.photo_input(d.fields_dict.photo.$wrapper[0]) : null;
	});
};

// The form button: "Ask on MediScope", or the request already made (with its answers).
rx_pharmily.mediscope_button = function (frm, can_ask) {
	if (frm.is_new() || !frappe.boot.rx_pharmily_mediscope) return;
	frappe.xcall("rx_pharmily.mediscope_ask.for_source", { source_doctype: frm.doctype, source_name: frm.doc.name }).then((asks) => {
		const open = asks.filter((a) => ["Published", "Expired"].includes(a.status));
		for (const a of open) {
			frm.add_custom_button(`${a.code} (${a.response_count})`, () => frappe.set_route("Form", "RxPharmily MediScope Request", a.name), __("MediScope"));
		}
		if (can_ask) frm.add_custom_button(__("Ask on MediScope"), () => rx_pharmily.ask_mediscope({ source_doctype: frm.doctype, source_name: frm.doc.name }), __("MediScope"));
	});
};
