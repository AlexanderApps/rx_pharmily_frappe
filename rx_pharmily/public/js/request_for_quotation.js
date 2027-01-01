// Send to RxPharmily: publish a submitted Request for Quotation as an RxRFQ (rfq_send.py).
// Each line is matched to an RxPharmily product; a line without one isn't sent, and can be
// put forward for the RxPharmily catalogue instead.
frappe.provide("rx_pharmily");

rx_pharmily.rfq_badge = function (confidence, m) {
	const c = +confidence || 0;
	const [cls, word] = c >= m.sure ? ["green", __("sure")] : c >= m.check ? ["yellow", __("check")] : ["gray", __("unsure")];
	return `<span class="indicator-pill ${cls}" style="margin-left:6px">${word} ${c}</span>`;
};

rx_pharmily.send_rfq = function (frm) {
	frappe.call({ method: "rx_pharmily.rfq_send.defaults", args: { name: frm.doc.name }, freeze: true }).then(({ message: m }) => {
		const esc = frappe.utils.escape_html;
		const qty = (l) => `${+parseFloat(l.qty).toFixed(3)} ${esc(l.uom || "")}`;
		// the chosen one's score shows in the badge beside it
		const option = (c) => `<option value="${esc(c.id)}">${esc(c.name)}${c.strength && !c.name.includes(c.strength) ? " " + esc(c.strength) : ""}</option>`;

		const d = new frappe.ui.Dialog({
			title: __("Send to RxPharmily"),
			size: "extra-large",
			fields: [
				{ fieldtype: "HTML", fieldname: "lines_html" },
				{ fieldtype: "Section Break" },
				{ fieldtype: "Datetime", fieldname: "deadline", label: __("Responses By"), default: m.deadline, reqd: 1 },
				{ fieldtype: "Date", fieldname: "delivery_date", label: __("Delivery By"), default: m.delivery_date, reqd: 1 },
				{ fieldtype: "Column Break" },
				{
					fieldtype: "Select",
					fieldname: "scope",
					label: __("Visible To"),
					default: "All",
					options: [
						{ value: "All", label: __("All facilities") },
						{ value: "Region", label: __("Facilities in our region") },
						{ value: "Facility Type", label: __("A type of facility") },
						...(m.suppliers.length ? [{ value: "Facilities", label: __("Only suppliers I invite") }] : []),
					],
				},
				{
					fieldtype: "MultiCheck",
					fieldname: "facility_types",
					label: __("Types"),
					depends_on: "eval:doc.scope=='Facility Type'",
					options: m.facility_types.map((t) => ({ label: __(t), value: t })),
					columns: 2,
				},
				{
					fieldtype: "MultiCheck",
					fieldname: "suppliers",
					label: __("Invite"),
					depends_on: "eval:doc.scope=='Facilities'",
					options: m.suppliers.map((s) => ({ label: s.supplier_name || s.supplier, value: s.supplier, checked: 1 })),
					columns: 2,
				},
				{ fieldtype: "Column Break" },
				{ fieldtype: "Int", fieldname: "min_shelf_life_months", label: __("Minimum Shelf Life (Months)"), default: 0 },
				{ fieldtype: "Check", fieldname: "strict_min_shelf_life", label: __("Refuse Shorter Shelf Life"), depends_on: "eval:doc.min_shelf_life_months>0" },
				{
					fieldtype: "Check",
					fieldname: "alternatives",
					label: __("Alternatives Allowed"),
					description: __("A supplier may offer another brand of the same medicine."),
					onchange: () => root.querySelectorAll(".rxs-alt").forEach((c) => (c.checked = !!d.get_value("alternatives"))),
				},
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "note_html", options: m.comment ? `<div class="text-muted small">${__("Message to suppliers")}: ${esc(m.comment)}</div>` : "" },
			],
			primary_action_label: __("Send"),
			primary_action: (v) => {
				const lines = m.lines.map((l) => {
					const row = root.querySelector(`[data-row="${CSS.escape(l.row)}"]`);
					return {
						row: l.row,
						product_id: row.querySelector(".rxs-product").value || null,
						allow_alternatives: row.querySelector(".rxs-alt").checked ? 1 : 0,
						request_formulary: row.querySelector(".rxs-ask").checked ? 1 : 0,
					};
				});
				if (!lines.some((l) => l.product_id || l.request_formulary)) {
					frappe.msgprint(__("Choose a product for at least one line."));
					return;
				}
				frappe
					.call({ method: "rx_pharmily.rfq_send.send", args: { name: frm.doc.name, options: { ...v, lines } }, freeze: true, freeze_message: __("Sending to RxPharmily…") })
					.then(({ message: r }) => {
						d.hide();
						const bits = [];
						if (r.code) bits.push(__("Published as {0}: {1} line(s).", [`<b>${esc(r.code)}</b>`, r.sent]));
						if (r.formulary) bits.push(__("{0} product(s) put forward for the RxPharmily catalogue.", [r.formulary]));
						if (r.not_sent) bits.push(__("{0} line(s) not sent.", [r.not_sent]));
						frappe.msgprint({ title: __("RxPharmily"), message: bits.join("<br>"), indicator: r.code ? "green" : "blue" });
						frm.reload_doc();
					});
			},
		});

		// the lines: product picker (candidates, "not sent", search), alternatives, ask-to-add
		const root = d.fields_dict.lines_html.$wrapper[0];
		root.innerHTML = `
			<div class="text-muted small" style="margin-bottom:6px">${__("Each line goes out as the RxPharmily product chosen for it. A line without one isn't sent.")}</div>
			<table class="table table-bordered" style="margin-bottom:0">
				<thead><tr><th style="width:32%">${__("Item")}</th><th>${__("RxPharmily Product")}</th><th style="width:11%">${__("Alternatives")}</th></tr></thead>
				<tbody>${m.lines
					.map(
						(l) => `
					<tr data-row="${esc(l.row)}">
						<td><div>${esc(l.item_name || l.item_code)}</div><div class="text-muted small">${esc(l.item_code)} · ${qty(l)}</div></td>
						<td>
							<div style="display:flex;align-items:center;gap:6px">
								<select class="form-control input-xs rxs-product" style="flex:1">
									<option value="">${__("Not sent")}</option>
									${l.candidates.map(option).join("")}
								</select>
								<span class="rxs-badge"></span>
							</div>
							<div style="display:flex;gap:6px;margin-top:4px">
								<input class="form-control input-xs rxs-search" placeholder="${__("Search RxPharmily…")}" style="flex:1">
							</div>
							<label class="small rxs-ask-wrap" style="margin:4px 0 0;font-weight:normal"><input type="checkbox" class="rxs-ask" checked> ${__("Ask RxPharmily to add it")}</label>
						</td>
						<td style="text-align:center"><input type="checkbox" class="rxs-alt"></td>
					</tr>`,
					)
					.join("")}</tbody>
			</table>`;

		m.lines.forEach((l) => {
			const row = root.querySelector(`[data-row="${CSS.escape(l.row)}"]`);
			const select = row.querySelector(".rxs-product");
			const found = Object.fromEntries(l.candidates.map((c) => [c.id, c]));
			const refresh = () => {
				const c = found[select.value];
				row.querySelector(".rxs-badge").innerHTML = c ? rx_pharmily.rfq_badge(c.confidence, m) : "";
				row.querySelector(".rxs-ask-wrap").style.display = select.value ? "none" : "";
				select.title = c && c.why ? c.why.join(", ") : "";
			};
			select.value = l.chosen || "";
			select.addEventListener("change", refresh);
			refresh();

			let timer;
			row.querySelector(".rxs-search").addEventListener("input", (e) => {
				clearTimeout(timer);
				const q = e.target.value.trim();
				if (q.length < 3) return;
				timer = setTimeout(() => {
					frappe.call({ method: "rx_pharmily.rfq_send.search_products", args: { query: q } }).then(({ message: list }) => {
						(list || []).forEach((c) => {
							if (found[c.id]) return;
							found[c.id] = c;
							select.insertAdjacentHTML("beforeend", option(c));
						});
						if (list && list.length) {
							select.value = list[0].id;
							refresh();
						}
					});
				}, 350);
			});
		});
		d.show();
	});
};

// The responses on RxPharmily (rfq_responses.py): one row per facility, cheapest first; click to
// see its lines, with the lowest rate per line in green.
rx_pharmily.rfq_responses = function (frm) {
	const field = frm.get_field("rx_pharmily_responses_html");
	if (!field || !frm.doc.rx_pharmily_rxrfq_code) return;
	const esc = frappe.utils.escape_html;
	const money = (v, c) => format_currency(v || 0, c || frm.doc.currency || frappe.defaults.get_default("currency"));
	const date = (v) => (v ? frappe.datetime.str_to_user(v) : "—");
	const pill = { Submitted: "blue", "Under Review": "yellow", Accepted: "green", Rejected: "red", Withdrawn: "gray" };
	frappe.call({ method: "rx_pharmily.rfq_responses.responses", args: { name: frm.doc.name } }).then(({ message: m }) => {
		if (!m || !m.responses) return; // switched off
		const rows = m.responses || [];
		const checked = m.last_checked ? __("Checked {0}", [frappe.datetime.prettyDate(m.last_checked)]) : __("Not checked yet");
		let html = `<div class="rxr" style="margin-bottom:8px">
			<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
				<span class="text-muted small">${rows.length ? __("{0} response(s)", [rows.length]) : __("No responses yet")} · ${esc(checked)}</span>
				<button class="btn btn-xs btn-default rxr-refresh">${frappe.utils.icon("refresh", "xs")} ${__("Refresh")}</button>
			</div>`;
		if (rows.length) {
			html += `<table class="table table-bordered" style="margin:0"><thead><tr>
				<th>${__("Facility")}</th><th class="text-right">${__("Total")}</th><th>${__("Valid Until")}</th><th>${__("Delivery By")}</th>
				<th>${__("Lines")}</th><th>${__("Status")}</th><th>${__("In ERPNext")}</th></tr></thead><tbody>`;
			rows.forEach((r, i) => {
				const btn = (cls, icon, label) => `<button class="btn btn-xs btn-default ${cls}" data-name="${esc(r.name)}" style="margin:0 4px 4px 0">${frappe.utils.icon(icon, "xs")} ${label}</button>`;
				const won = m.awarded === r.name;
				const link = (dt, v) => `<a href="/app/${frappe.router.slug(dt)}/${encodeURIComponent(v)}">${esc(v)}</a>`;
				let sq = r.supplier_quotation
					? `${link("Supplier Quotation", r.supplier_quotation)}${r.changed_on_rxpharmily ? ` <span class="indicator-pill yellow">${__("changed")}</span>` : ""}`
					: "";
				if (r.purchase_order) sq += `<div>${link("Purchase Order", r.purchase_order)}</div>`;
				const live = r.status !== "Withdrawn";
				let acts = "";
				if (m.can_act && live) {
					if (!r.supplier_quotation && (!m.awarded || won)) acts += btn("rxr-make", "add", __("Quotation"));
					if (m.can_award) acts += btn("rxr-award", "check", __("Award"));
					if (won && !r.purchase_order) acts += btn("rxr-po btn-primary", "add", __("Purchase Order"));
				}
				sq = [sq, acts ? `<div style="margin-top:${sq ? 4 : 0}px">${acts}</div>` : ""].filter(Boolean).join("") || "—";
				html += `<tr class="rxr-row" data-i="${i}" style="cursor:pointer">
					<td><a href="/app/rxrfq-response/${encodeURIComponent(r.name)}">${esc(r.facility_name)}</a>${won ? ` <span class="indicator-pill green">${__("awarded")}</span>` : i === 0 && live && !m.awarded ? ` <span class="indicator-pill blue">${__("lowest total")}</span>` : ""}</td>
					<td class="text-right" style="white-space:nowrap">${money(r.grand_total, r.currency)}</td><td style="white-space:nowrap">${date(r.quote_valid_until)}</td><td style="white-space:nowrap">${date(r.estimated_delivery_date)}</td>
					<td>${r.lines_quoted} / ${r.lines_asked}</td><td><span class="indicator-pill ${pill[r.status] || "gray"}">${__(r.status)}</span></td><td>${sq}</td></tr>
					<tr class="rxr-detail" data-i="${i}" style="display:none"><td colspan="7" style="background:var(--subtle-fg)">${rx_pharmily.rfq_response_detail(r, money)}</td></tr>`;
			});
			html += "</tbody></table>";
		}
		html += "</div>";
		field.$wrapper.html(html);
		field.$wrapper.find(".rxr-refresh").on("click", () =>
			frappe.call({ method: "rx_pharmily.rfq_responses.refresh", args: { name: frm.doc.name }, freeze: true, freeze_message: __("Checking RxPharmily...") }).then(
				({ message: r }) => {
					const news = [r.new ? __("{0} new response(s)", [r.new]) : "", r.decided ? __("{0} formulary request(s) decided", [r.decided]) : ""].filter(Boolean);
					frappe.show_alert({ message: news.join(", ") || __("Up to date"), indicator: news.length ? "green" : "blue" });
					frm.reload_doc();
				}
			)
		);
		field.$wrapper.find(".rxr-row").on("click", function (e) {
			if ($(e.target).closest("a,button").length) return;
			field.$wrapper.find(`.rxr-detail[data-i="${this.dataset.i}"]`).toggle();
		});
		field.$wrapper.find(".rxr-award").on("click", function () {
			const r = rows.find((x) => x.name === this.dataset.name);
			frappe.confirm(
				__("Award this RxRFQ to {0} for {1}? RxPharmily tells every facility that responded: {0} is accepted, the others are not. This can't be undone.", [
					`<b>${esc(r.facility_name)}</b>`,
					money(r.grand_total, r.currency),
				]),
				() =>
					frappe.call({ method: "rx_pharmily.rfq_actions.award", args: { response: r.name }, freeze: true }).then(() => {
						frappe.show_alert({ message: __("Awarded to {0}", [r.facility_name]), indicator: "green" });
						frm.reload_doc();
					})
			);
		});
		field.$wrapper.find(".rxr-po").on("click", function () {
			frappe.call({ method: "rx_pharmily.rfq_actions.make_purchase_order", args: { response: this.dataset.name }, freeze: true }).then(
				({ message: po }) => po && frappe.set_route("Form", "Purchase Order", po)
			);
		});
		field.$wrapper.find(".rxr-make").on("click", function () {
			frappe.call({ method: "rx_pharmily.rfq_responses.make_supplier_quotation", args: { response: this.dataset.name }, freeze: true }).then(
				({ message: sq }) => sq && frappe.set_route("Form", "Supplier Quotation", sq)
			);
		});
	});
};

rx_pharmily.rfq_response_detail = function (r, money) {
	const esc = frappe.utils.escape_html;
	let h = `<table class="table table-condensed" style="margin:0;background:var(--card-bg)"><thead><tr><th>${__("Item")}</th><th class="text-right">${__("Qty")}</th>
		<th class="text-right">${__("Rate")}</th><th class="text-right">${__("Amount")}</th><th>${__("Note")}</th></tr></thead><tbody>`;
	r.lines.forEach((l) => {
		const note = [l.offered_alternative ? `<span class="indicator-pill yellow">${__("alternative")}</span> ${esc(l.alternative || "")}` : "", esc(l.comment || "")]
			.filter(Boolean)
			.join(" ");
		h += `<tr><td>${esc(l.item_name || l.product_name || l.item_code || "")}</td><td class="text-right">${+l.qty} ${esc(l.uom || "")}</td>
			<td class="text-right" style="${l.is_lowest ? "color:var(--green-600);font-weight:600" : ""}">${money(l.rate, r.currency)}</td>
			<td class="text-right">${money(l.amount, r.currency)}</td><td>${note}</td></tr>`;
	});
	h += "</tbody></table>";
	const extra = r.costs.map((c) => `${esc(c.cost_type)}: ${esc(c.description || "")} ${money(c.amount, r.currency)}${c.required ? "" : ` (${__("optional")})`}`);
	const more = [
		extra.length ? `<b>${__("Extra costs")}</b>: ${extra.join("; ")}` : "",
		r.payment_terms ? `<b>${__("Payment")}</b>: ${esc(r.payment_terms)}` : "",
		r.comment ? `<b>${__("Their note")}</b>: ${esc(r.comment)}` : "",
		r.facility_phone || r.facility_email ? `<b>${__("Contact")}</b>: ${esc([r.facility_phone, r.facility_email].filter(Boolean).join(", "))}` : "",
	].filter(Boolean);
	return h + (more.length ? `<div class="small" style="margin-top:6px">${more.join("<br>")}</div>` : "");
};

// Close, Cancel and Extend on RxPharmily (rfq_actions.py); RxPharmily's status comes back.
rx_pharmily.rfq_actions = function (frm, status) {
	const call = (method, args, done) =>
		frappe.call({ method: `rx_pharmily.rfq_actions.${method}`, args: { name: frm.doc.name, ...args }, freeze: true }).then(() => {
			frappe.show_alert({ message: done, indicator: "green" });
			frm.reload_doc();
		});
	const group = __("RxPharmily");
	if (["Published", "Expired", "Closed"].includes(status))
		frm.add_custom_button(__("Extend Deadline"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Extend Deadline"),
				fields: [
					{ fieldname: "deadline", fieldtype: "Datetime", label: __("New Deadline"), reqd: 1, default: frm.doc.rx_pharmily_deadline,
						description: __("Must be before the delivery date you asked for. A closed or expired RxRFQ opens again.") },
				],
				primary_action_label: __("Extend"),
				primary_action: ({ deadline }) => {
					d.hide();
					call("extend", { deadline }, __("Deadline moved"));
				},
			});
			d.show();
		}, group);
	if (["Published", "Expired"].includes(status))
		frm.add_custom_button(__("Close to Responses"), () =>
			frappe.confirm(__("Stop taking responses? You can still award it, or extend the deadline to open it again."), () => call("close", {}, __("Closed"))), group);
	if (["Published", "Expired", "Closed"].includes(status) && !frm.doc.rx_pharmily_awarded_response)
		frm.add_custom_button(__("Cancel on RxPharmily"), () =>
			frappe.confirm(__("Cancel this RxRFQ on RxPharmily? Facilities can't respond or be awarded. You can send the RFQ again afterwards."),
				() => call("cancel", {}, __("Cancelled on RxPharmily"))), group);
};

frappe.ui.form.on("Request for Quotation", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		frappe.call({ method: "rx_pharmily.rfq_send.status", args: { name: frm.doc.name } }).then(({ message: s }) => {
			if (!s) return;
			if (s.needs_migrate) return frm.dashboard.add_indicator(__("RxPharmily: run bench migrate for this site to send RFQs"), "red");
			if (s.code) frm.dashboard.add_indicator(`${__("RxPharmily")}: ${s.code} (${__(s.status || "")})`, s.status === "Cancelled" ? "gray" : "blue");
			if (s.can_send && s.sendable) frm.add_custom_button(__(s.code ? "Send Again" : "Send to RxPharmily"), () => rx_pharmily.send_rfq(frm), __("RxPharmily"));
			if (s.can_send && s.code) rx_pharmily.rfq_actions(frm, s.status);
			if (s.can_send && s.addable)
				frm.add_custom_button(__("Add {0} New Product(s) to RxRFQ", [s.addable]), () =>
					frappe.call({ method: "rx_pharmily.rfq_formulary.add_to_rxrfq", args: { name: frm.doc.name }, freeze: true }).then(({ message: n }) => {
						frappe.show_alert({ message: __("{0} line(s) added on RxPharmily", [n]), indicator: "green" });
						frm.reload_doc();
					}), __("RxPharmily"));
			if (s.waiting) {
				frm.dashboard.add_indicator(__("{0} line(s) waiting to be added to RxPharmily", [s.waiting]), "yellow");
				if (!s.code)
					frm.add_custom_button(__("Check Formulary Requests"), () =>
						frappe.call({ method: "rx_pharmily.rfq_responses.refresh", args: { name: frm.doc.name }, freeze: true }).then(({ message: r }) => {
							frappe.show_alert({ message: r.decided ? __("{0} formulary request(s) decided", [r.decided]) : __("Still waiting"), indicator: r.decided ? "green" : "blue" });
							frm.reload_doc();
						}), __("RxPharmily"));
			}
		});
		rx_pharmily.rfq_responses(frm);
	},
});
