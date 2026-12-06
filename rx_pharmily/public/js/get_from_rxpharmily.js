// "Get from RxPharmily" on the Quotation and Sales Order lists: pick an open
// RxRFQ (→ draft Quotation) or an award you won (→ draft Sales Order), review
// the suggested item for every line, then create the draft.
frappe.provide("rx_pharmily");

rx_pharmily.get_from = function (kind, rfq_id) {
	const api = "rx_pharmily.rfqs.";
	const esc = frappe.utils.escape_html;
	if (rfq_id) return review(kind, rfq_id); // straight to one RFQ (e.g. "Quote" on the POS)
	rx_pharmily.load({ method: api + "list_rfqs", args: { kind } }, kind === "open" ? __("Loading RxRFQs…") : __("Loading awards…")).then(({ message: rows }) => {
		if (!rows.length) {
			return frappe.msgprint(kind === "open" ? __("No open RxRFQs for your facility right now.") : __("No awards in the last 180 days."));
		}
		const d = new frappe.ui.Dialog({
			title: kind === "open" ? __("Open RxRFQs") : __("Awards you won"),
			size: "large",
			fields: [{ fieldname: "list", fieldtype: "HTML" }],
		});
		const when = (v) => (v ? frappe.datetime.str_to_user(v.slice(0, 10)) : "");
		d.fields_dict.list.$wrapper.html(`<div class="rxp-list">${rows
			.map(
				(r) => `<div class="rxp-row" data-id="${esc(r.id)}">
					<div><b>${esc(r.code)}</b> · ${esc(r.requester)}<div class="text-muted small">${esc(r.description || "")}</div></div>
					<div class="text-muted small text-right">${r.lines} ${__("lines")}<br>${kind === "open" ? __("deadline") + " " + when(r.deadline) : __("awarded") + " " + when(r.award_date)}</div>
					${r.imported ? `<span class="indicator-pill green">${esc(r.imported)}</span>` : ""}
				</div>`
			)
			.join("")}</div>`);
		d.$wrapper.on("click", ".rxp-row", function () {
			const row = rows.find((r) => r.id === this.dataset.id);
			if (row.imported) return frappe.set_route("Form", kind === "open" ? "Quotation" : "Sales Order", row.imported);
			d.hide();
			review(kind, row.id);
		});
		d.show();
	});

	function review(kind, rfq_id) {
		rx_pharmily.load({ method: api + "preview", args: { kind, rfq_id } }, __("Loading RxRFQ…")).then(({ message: p }) => {
			const d = new frappe.ui.Dialog({
				title: __("{0} from {1}", [p.rfq.code, p.requester.name]),
				size: "extra-large",
				fields: [
					{ fieldname: "help", fieldtype: "HTML", options: `<p class="text-muted small">${__("Check the item for each line. Lines without an item are left out. Nothing is sent to RxPharmily.")}</p>` },
					{
						fieldname: "lines",
						fieldtype: "Table",
						cannot_add_rows: true,
						in_place_edit: true,
						data: p.lines.map((l) => ({ ...l, match: l.confidence ? `${l.confidence}%` : "", requested: `${l.rfq_qty} ${l.rfq_uom}` })),
						fields: [
							{ fieldname: "product", fieldtype: "Data", label: __("Requested"), read_only: 1, in_list_view: 1, columns: 2 },
							{ fieldname: "requested", fieldtype: "Data", label: __("Qty"), read_only: 1, in_list_view: 1, columns: 1 },
							{
								fieldname: "item_code",
								fieldtype: "Link",
								options: "Item",
								label: __("Your Item"),
								in_list_view: 1,
								columns: 3,
								// shown as "CODE: Item Name", like Material Request
								onchange() {
									const row = this.doc;
									const done = (name) => {
										row.item_name = name || "";
										d.fields_dict.lines.grid.refresh();
									};
									if (!row.item_code) return done("");
									frappe.db.get_value("Item", row.item_code, "item_name").then((r) => done(r.message && r.message.item_name));
								},
							},
							{ fieldname: "item_name", fieldtype: "Data", hidden: 1 },
							{ fieldname: "match", fieldtype: "Data", label: __("Match"), read_only: 1, in_list_view: 1, columns: 1 },
							{ fieldname: "qty", fieldtype: "Float", label: __("Qty"), in_list_view: 1, columns: 1 },
							{ fieldname: "uom", fieldtype: "Link", options: "UOM", label: __("UOM"), in_list_view: 1, columns: 1 },
							{ fieldname: "rate", fieldtype: "Currency", label: __("Rate"), in_list_view: 1, columns: 1 },
							{ fieldname: "note", fieldtype: "Data", label: __("Note"), read_only: 1 },
							{ fieldname: "rfq_item_id", fieldtype: "Data", hidden: 1 },
						],
					},
				],
				primary_action_label: p.doctype === "Quotation" ? __("Create Quotation") : __("Create Sales Order"),
				primary_action(v) {
					frappe.call({ method: api + "create", args: { kind, rfq_id, lines: v.lines }, freeze: true, freeze_message: __("Creating…") }).then((r) => {
						d.hide();
						frappe.set_route("Form", p.doctype, r.message);
					});
				},
			});
			d.show();
			const missing = p.lines.filter((l) => !l.item_code).length;
			if (missing) frappe.show_alert({ message: __("{0} line(s) need an item.", [missing]), indicator: "orange" });
		});
	}
};

if (!document.getElementById("rxp-style")) {
	$(`<style id="rxp-style">
		.rxp-list { max-height: 60vh; overflow: auto; }
		.rxp-row { display: flex; gap: 12px; align-items: center; padding: 10px 8px; border-bottom: 1px solid var(--border-color); cursor: pointer; }
		.rxp-row > div:first-child { flex: 1; }
		.rxp-row:hover { background: var(--fg-hover-color); }
	</style>`).appendTo(document.head);
}
