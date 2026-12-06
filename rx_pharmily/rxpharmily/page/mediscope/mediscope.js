// MediScope: other facilities asking "does anyone have this?". Each request shows your
// suggested item, where you have it and your price; Respond sends availability, where,
// cost and a note (never quantities) to RxPharmily.
frappe.pages["mediscope"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("MediScope"), single_column: true });
	wrapper.mediscope = new RxMediScope(page);
};

frappe.pages["mediscope"].on_page_show = function (wrapper) {
	wrapper.mediscope && wrapper.mediscope.load();
};

frappe.pages["mediscope"].on_page_hide = function (wrapper) {
	wrapper.mediscope && wrapper.mediscope.close_photo();
};

class RxMediScope {
	constructor(page) {
		this.page = page;
		this.filter = "all";
		this.query = "";
		this.rows = [];
		this.page.set_secondary_action(__("Refresh"), () => this.load(), "refresh");
		this.page.add_menu_item(__("Sent Responses"), () => frappe.set_route("List", "RxPharmily MediScope Response"));
		this.page.add_menu_item(__("Asked by Us"), () => frappe.set_route("List", "RxPharmily MediScope Request"));
		this.page.add_inner_button(__("Ask on MediScope"), () => rx_pharmily.ask_mediscope());
		this.$root = $(`<div class="rxms">
			<div class="rxms-bar">
				<input class="form-control rxms-search" type="search" placeholder="${__("Search product or facility")}">
				<div class="rxms-seg">
					<button data-f="all" class="active">${__("All")}</button>
					<button data-f="have">${__("I have it")}</button>
					<button data-f="answered">${__("Answered")}</button>
				</div>
			</div>
			<div class="rxms-list"></div>
		</div>`).appendTo(page.main);
		this.$list = this.$root.find(".rxms-list");
		this.$root.find(".rxms-search").on("input", frappe.utils.debounce((e) => {
			this.query = e.target.value.trim().toLowerCase();
			this.render();
		}, 200));
		this.$root.find(".rxms-seg button").on("click", (e) => {
			this.filter = e.currentTarget.dataset.f;
			this.$root.find(".rxms-seg button").removeClass("active");
			$(e.currentTarget).addClass("active");
			this.render();
		});
		this.$list.on("click", ".rxms-respond", (e) => this.respond(this.rows.find((r) => r.id === e.currentTarget.dataset.id)));
		// a photo opens docked on the right, beside the list (another photo swaps it; again closes it)
		this.$list.on("click", "img.rxms-img", (e) => {
			const r = this.rows.find((x) => x.id === e.currentTarget.dataset.id);
			r && this.shown === r.id ? this.close_photo() : r && this.show_photo(r);
		});
		// a block, not an expression: a jQuery handler returning false blocks the key everywhere
		$(document).off("keydown.rxms").on("keydown.rxms", (e) => {
			if (e.key === "Escape" && this.shown) this.close_photo();
		});
	}

	show_photo(r) {
		const esc = frappe.utils.escape_html, src = esc(r.image_url);
		this.close_photo();
		this.shown = r.id;
		$(`<aside class="rxms-photo">
			<header>
				<div><b>${esc(r.product)}</b><small>${[r.code, r.requester && r.requester.name].filter(Boolean).map(esc).join(" · ")}</small></div>
				<a href="${src}" target="_blank" title="${__("Open in a new tab")}">${frappe.utils.icon("external-link", "sm")}</a>
				<button class="btn btn-xs btn-default" title="${__("Close")}">${frappe.utils.icon("x", "sm")}</button>
			</header>
			<div class="rxms-photo-img"><img src="${src}" alt=""></div>
		</aside>`)
			.appendTo(document.body)
			.on("click", "button", () => this.close_photo());
		document.body.classList.add("rxms-split");
		this.$list.find(".rxms-card").removeClass("rxms-on");
		this.$list.find(`img.rxms-img[data-id="${CSS.escape(r.id)}"]`).closest(".rxms-card").addClass("rxms-on");
	}

	close_photo() {
		this.shown = null;
		document.querySelector(".rxms-photo")?.remove();
		document.body.classList.remove("rxms-split");
		this.$list && this.$list.find(".rxms-card").removeClass("rxms-on");
	}

	load() {
		// first load: the spinner in place of the list; Refresh: over the list shown, blurred
		const cover = this.rows.length && this.$list.find(".rxms-card").length ? rx_pharmily.cover(this.$list, __("Loading requests…")) : null;
		if (!cover) this.$list.html(rx_pharmily.spinner(__("Loading requests…")));
		frappe
			.call({ method: "rx_pharmily.mediscope.requests", always: () => cover && cover.done() })
			.then(({ message }) => {
				this.rows = message.requests;
				this.currency = message.currency;
				this.render();
			})
			.catch(() => {
				// the dialog already said why (e.g. no internet): offer to try again
				this.$list.html(`<div class="rxms-empty text-muted">${__("Couldn't load MediScope requests.")}
					<div style="margin-top:12px"><button class="btn btn-default btn-sm rxms-retry">${__("Try Again")}</button></div></div>`);
				this.$list.find(".rxms-retry").on("click", () => this.load());
			});
	}

	visible() {
		return this.rows.filter((r) => {
			if (this.filter === "have" && !(r.match && r.match.in_stock && !r.my_response)) return false;
			if (this.filter === "answered" && !r.my_response) return false;
			if (!this.query) return true;
			return [r.product, r.code, r.requester.name, r.requester.region, r.match && r.match.item_name]
				.filter(Boolean)
				.some((s) => s.toLowerCase().includes(this.query));
		});
	}

	render() {
		const esc = frappe.utils.escape_html;
		const rows = this.visible();
		if (!rows.length) {
			const msg = this.rows.length ? __("Nothing matches.") : __("No open MediScope requests for your facility right now.");
			return this.$list.html(`<div class="rxms-empty text-muted">${msg}</div>`);
		}
		this.$list.html(rows.map((r) => this.card(r, esc)).join(""));
		if (this.shown) this.$list.find(`img.rxms-img[data-id="${CSS.escape(this.shown)}"]`).closest(".rxms-card").addClass("rxms-on");
	}

	card(r, esc) {
		const m = r.match;
		const left = this.time_left(r.deadline);
		const where = [r.requester.name, r.requester.region].filter(Boolean).map(esc).join(" · ");
		let yours;
		if (!m) {
			yours = `<span class="rxms-pill grey">${__("Not stocked")}</span><span class="text-muted small">${__("No matching item")}</span>`;
		} else {
			const stock = m.in_stock
				? m.stock.map((s) => `<span class="rxms-chip">${esc(s.place)} <b>${this.qty(s.qty)}</b></span>`).join("")
				: `<span class="text-muted small">${__("None in stock")}</span>`;
			yours = `<span class="rxms-pill ${m.in_stock ? "green" : "orange"}">${m.in_stock ? __("In stock") : __("Out of stock")}</span>
				<span class="rxms-item">${esc(m.item_code)}: ${esc(m.item_name || "")}${m.confidence && m.confidence < 99 ? ` <span class="text-muted small">${m.confidence}%</span>` : ""}</span>
				${m.price ? `<span class="rxms-price">${format_currency(m.price, this.currency)} / ${esc(m.uom)}</span>` : ""}
				<div class="rxms-stock">${stock}</div>`;
		}
		const sent = r.my_response
			? `<div class="rxms-sent">${__("You answered")}: ${__(r.my_response.availability === "full" ? "Full" : "Partial")} · ${esc(r.my_response.facility_where_available)} · ${format_currency(r.my_response.cost, r.my_response.currency)}</div>`
			: "";
		return `<div class="rxms-card">
			${r.image_url ? `<img class="rxms-img" src="${esc(r.image_url)}" data-id="${esc(r.id)}" alt="">` : `<div class="rxms-img rxms-noimg">${esc((r.product || "?").slice(0, 1).toUpperCase())}</div>`}
			<div class="rxms-body">
				<div class="rxms-head">
					<div>
						<div class="rxms-product">${esc(r.product)}</div>
						<div class="text-muted small">${esc(r.code)} · ${where} · ${left}${r.response_count ? ` · ${__("{0} response(s)", [r.response_count])}` : ""}</div>
					</div>
					<button class="btn btn-sm ${r.my_response ? "btn-default" : "btn-primary"} rxms-respond" data-id="${esc(r.id)}">${r.my_response ? __("Update") : __("Respond")}</button>
				</div>
				${r.comment ? `<div class="rxms-comment">${esc(r.comment)}</div>` : ""}
				<div class="rxms-yours">${yours}</div>
				${sent}
			</div>
		</div>`;
	}

	respond(r) {
		const m = r.match || {};
		const mine = r.my_response;
		const places = (o) => (o.stock || []).map((s) => s.place).join(", ");
		const note = (o) => (o.uom ? __("Price per {0}", [o.uom]) : "");
		const d = new frappe.ui.Dialog({
			title: __("Respond to {0}", [r.code]),
			fields: [
				{ fieldtype: "HTML", fieldname: "ask", options: `<div class="rxms-ask"><b>${frappe.utils.escape_html(r.product)}</b><div class="text-muted small">${frappe.utils.escape_html(r.requester.name)}${r.comment ? " · " + frappe.utils.escape_html(r.comment) : ""}</div></div>` },
				{
					fieldtype: "Link",
					fieldname: "item_code",
					label: __("Your Item"),
					options: "Item",
					default: m.item_code,
					description: __("Kept for next time this product is asked for. Not sent."),
					onchange: () => {
						const code = d.get_value("item_code");
						if (!code) return;
						frappe.call({ method: "rx_pharmily.mediscope.offer", args: { item_code: code } }).then(({ message: o }) => {
							d.set_value("availability", o.in_stock ? "full" : "partial");
							d.set_value("where", places(o));
							if (o.price) d.set_value("cost", o.price);
							d.set_value("comment", note(o));
							d.fields_dict.stock.$wrapper.html(this.stock_html(o));
						});
					},
				},
				{ fieldtype: "HTML", fieldname: "stock", options: this.stock_html(m) },
				{ fieldtype: "Section Break" },
				{
					fieldtype: "Select",
					fieldname: "availability",
					label: __("Availability"),
					options: [
						{ value: "full", label: __("Full") },
						{ value: "partial", label: __("Partial") },
					],
					default: mine ? mine.availability : "full",
					reqd: 1,
				},
				{ fieldtype: "Data", fieldname: "where", label: __("Where"), default: mine ? mine.facility_where_available : places(m), reqd: 1, description: __("Branches they can get it from. Quantities aren't sent.") },
				{ fieldtype: "Column Break" },
				{ fieldtype: "Currency", fieldname: "cost", label: __("Cost") + ` (${this.currency})`, default: mine ? mine.cost : m.price, reqd: 1 },
				{ fieldtype: "Small Text", fieldname: "comment", label: __("Comment"), default: mine ? (mine.comment || "").replace(/\n?Sent from ERPNext.*$/s, "") : note(m) },
			],
			primary_action_label: mine ? __("Update Response") : __("Send Response"),
			primary_action: (v) => {
				frappe
					.call({
						method: "rx_pharmily.mediscope.respond",
						args: {
							request_id: r.id,
							availability: v.availability,
							where: v.where,
							cost: v.cost,
							comment: v.comment,
							item_code: v.item_code,
							code: r.code,
							product: r.product,
							requester: r.requester.name,
							deadline: r.deadline,
						},
						freeze: true,
						freeze_message: __("Sending to RxPharmily…"),
					})
					.then(({ message }) => {
						d.hide();
						frappe.show_alert({ message: message.replaced ? __("Response updated") : __("Response sent"), indicator: "green" });
						this.load();
					});
			},
		});
		d.show();
	}

	qty(q) {
		return (+parseFloat(q).toFixed(2)).toLocaleString();
	}

	time_left(deadline) {
		const ms = new Date(deadline) - new Date();
		if (!(ms > 0)) return __("closing");
		const h = Math.floor(ms / 3.6e6);
		if (h < 1) return __("closes in under an hour");
		if (h < 48) return __("closes in {0} h", [h]);
		return __("closes in {0} days", [Math.floor(h / 24)]);
	}

	stock_html(o) {
		if (!o || !o.item_code) return "";
		const esc = frappe.utils.escape_html;
		const rows = (o.stock || []).map((s) => `<span class="rxms-chip">${esc(s.place)} <b>${this.qty(s.qty)}</b></span>`).join("");
		return `<div class="rxms-stock">${rows || `<span class="text-muted small">${__("None in stock")}</span>`}</div>`;
	}
}

frappe.dom.set_style(`
.rxms { max-width: 920px; margin: 0 auto; padding: 8px 0 40px; }
@media (max-width: 767px) { .rxms { padding-left: 12px; padding-right: 12px; } }
.rxms-bar { display: flex; gap: 10px; align-items: center; margin-bottom: 14px; flex-wrap: wrap; }
.rxms-search { flex: 1; min-width: 200px; }
.rxms-seg { display: inline-flex; background: var(--control-bg); border-radius: var(--border-radius-md); padding: 2px; }
.rxms-seg button { border: 0; background: none; padding: 4px 12px; border-radius: var(--border-radius-sm); color: var(--text-muted); font-size: var(--text-sm); }
.rxms-seg button.active { background: var(--card-bg); color: var(--text-color); box-shadow: var(--shadow-xs); }
.rxms-card { display: flex; gap: 14px; padding: 14px 16px; margin-bottom: 10px; background: var(--card-bg);
	border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); }
.rxms-img { width: 56px; height: 56px; border-radius: var(--border-radius-md); object-fit: cover; flex: none; cursor: zoom-in; }
.rxms-noimg { display: flex; align-items: center; justify-content: center; background: var(--control-bg); color: var(--text-muted);
	font-size: 20px; font-weight: 600; cursor: default; }
.rxms-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.rxms-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.rxms-product { font-weight: 600; font-size: var(--text-md); }
.rxms-comment { font-size: var(--text-sm); color: var(--text-color); background: var(--subtle-fg); padding: 6px 10px; border-radius: var(--border-radius-sm); }
.rxms-yours { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: var(--text-sm); }
.rxms-item { font-weight: 500; }
.rxms-price { color: var(--text-muted); }
.rxms-stock { display: flex; flex-wrap: wrap; gap: 6px; width: 100%; }
.rxms-chip { font-size: var(--text-xs); padding: 2px 8px; border-radius: 999px; background: var(--control-bg); }
.rxms-pill { font-size: var(--text-xs); font-weight: 500; padding: 2px 8px; border-radius: 999px; }
.rxms-pill.green { background: var(--green-highlight-color, var(--bg-green)); color: var(--green-600, var(--text-on-green)); }
.rxms-pill.orange { background: var(--bg-orange); color: var(--text-on-orange); }
.rxms-pill.grey { background: var(--control-bg); color: var(--text-muted); }
.rxms-sent { font-size: var(--text-sm); color: var(--text-muted); border-top: 1px dashed var(--border-color); padding-top: 6px; }
.rxms-empty { text-align: center; padding: 60px 0; }
.rxms-card.rxms-on { border-color: var(--text-muted); }
body.rxms-split .page-container { margin-right: 38vw; }
body.rxms-split .page-head { right: 38vw; }
body.rxms-split .rxms { padding-left: 24px; padding-right: 24px; }
body.rxms-split .page-head .page-head-content { padding-left: 24px; padding-right: 24px; }
.rxms-photo { position: fixed; top: var(--navbar-height, 48px); right: 0; bottom: 0; width: 38vw; z-index: 1019;
	display: flex; flex-direction: column; background: var(--card-bg); border-left: 1px solid var(--border-color); }
.rxms-photo header { display: flex; align-items: center; gap: 8px; padding: 12px 20px; border-bottom: 1px solid var(--border-color); font-size: var(--text-sm); }
.rxms-photo header div { flex: 1; min-width: 0; }
.rxms-photo header b, .rxms-photo header small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rxms-photo header small { color: var(--text-muted); }
.rxms-photo header a { color: var(--text-muted); }
.rxms-photo-img { flex: 1; overflow: auto; display: flex; align-items: center; justify-content: center; padding: 24px 28px; }
.rxms-photo-img img { max-width: 100%; max-height: 100%; object-fit: contain; border-radius: var(--border-radius-md); }
@media (max-width: 991px) { .rxms-photo { width: 100vw; } body.rxms-split .page-container { margin-right: 0; } body.rxms-split .page-head { right: 0; } }
.rxms-ask { padding: 8px 10px; background: var(--subtle-fg); border-radius: var(--border-radius-md); margin-bottom: 4px; }
`);
