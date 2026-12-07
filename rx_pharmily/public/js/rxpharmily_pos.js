// RxPharmily on the POS Next screen (/pos): a sidebar button (and Alt+M) opening a panel
// like POS Next's Invoice Management, with what the desk has:
//   Requests     other facilities' MediScope requests, your match, Respond
//   Asked by Us  your MediScope requests and their answers; Ask, Fulfilled, Close, Cancel
//   RxRFQs       open RxRFQs; Quote opens the desk's review on a new tab
// Loaded through rx_setup's rx_pos_include_js (Rx Setup Settings → POS Screen →
// RxPharmily on the POS). Tabs follow the person's permissions (rx_pharmily.pos.state).
(() => {
	if (window.__rx_pharmily_pos_loaded) return;
	window.__rx_pharmily_pos_loaded = true;

	const __ = (s, a) => (window.__ ? window.__(s, a) : s.replace(/\{(\d+)\}/g, (_, i) => a?.[i] ?? ""));
	const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
	const store = (name) => document.querySelector("#app")?.__vue_app__?.config.globalProperties.$pinia?._s.get(name);
	const till = () => store("posShift")?.profileName || null;
	const num = (q) => (+parseFloat(q || 0).toFixed(2)).toLocaleString();
	const money = (v, cur) => `${cur === "GHS" || !cur ? "GH₵" : esc(cur)} ${Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
	const ICON =
		'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19.07 4.93A10 10 0 0 0 6.99 3.34"/><path d="M4 6h.01"/><path d="M2.29 9.62A10 10 0 1 0 21.31 8.35"/><path d="M16.24 7.76A6 6 0 1 0 8.23 16.67"/><path d="M12 18h.01"/><path d="M17.99 11.66A6 6 0 0 1 15.77 16.67"/><circle cx="12" cy="12" r="2"/><path d="m13.41 10.59 5.66-5.66"/></svg>';

	async function call(method, args = {}) {
		let r;
		try {
			r = await fetch(`/api/method/${method}`, {
				method: "POST",
				headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": window.csrf_token || "" },
				body: JSON.stringify(args),
			});
		} catch (e) {
			const err = new Error(__("Can't reach the server. Check the connection and try again."));
			err.offline = true;
			throw err;
		}
		const body = await r.json().catch(() => ({}));
		if (!r.ok) {
			let msg = __("Something went wrong.");
			try {
				msg = JSON.parse(JSON.parse(body._server_messages)[0]).message || msg;
			} catch (e) {
				msg = body.exception?.split(":").slice(1).join(":").trim() || msg;
			}
			const err = new Error(msg.replace(/<[^>]+>/g, ""));
			err.offline = /Offline/.test(body.exc_type || "") || /reach RxPharmily|isn't responding/.test(err.message);
			throw err;
		}
		return body.message;
	}

	function toast(text, ok = true) {
		const t = document.createElement("div");
		t.className = "rxp-toast" + (ok ? "" : " rxp-toast-bad");
		t.textContent = text;
		document.body.appendChild(t);
		setTimeout(() => t.remove(), 3000);
	}

	function timeLeft(deadline) {
		const ms = new Date(deadline) - new Date();
		if (!(ms > 0)) return __("closed");
		const h = Math.floor(ms / 3.6e6);
		if (h < 1) return __("under an hour");
		return h < 48 ? __("{0} h", [h]) : __("{0} days", [Math.floor(h / 24)]);
	}

	let st = null; // rx_pharmily.pos.state
	let modal = null;

	// ---- sidebar button ----------------------------------------------------------------
	function decorate() {
		if (!st?.show) return;
		const inv = document.querySelector('button[title="Invoice Management"], button[title="' + __("Invoice Management") + '"]');
		const bar = inv?.parentElement;
		if (bar && !bar.querySelector(".rxp-side")) {
			const b = document.createElement("button");
			b.type = "button";
			b.className = "rxp-side";
			b.title = __("RxPharmily (Alt+M)");
			b.innerHTML = `${ICON}<span class="rxp-side-badge" hidden></span><span class="rxp-side-tip">${esc(__("RxPharmily"))}</span>`;
			b.addEventListener("click", () => open());
			inv.after(b);
		}
		// small screens (no sidebar): beside rx_setup's theme button
		const theme = document.querySelector(".rx-theme");
		if (theme && !document.querySelector(".rxp-head-btn")) {
			const b = document.createElement("button");
			b.type = "button";
			b.className = "rx-theme-btn rxp-head-btn";
			b.title = __("RxPharmily (Alt+M)");
			b.innerHTML = ICON;
			b.addEventListener("click", () => open());
			theme.parentNode.insertBefore(b, theme);
		}
		badge();
	}

	function badge() {
		const n = (st?.fillable || 0) + (st?.answered || 0);
		for (const el of document.querySelectorAll(".rxp-side-badge")) {
			el.hidden = !n;
			el.textContent = n > 9 ? "9+" : String(n);
			el.title = __("{0} request(s) you can fill, {1} of yours answered", [st?.fillable || 0, st?.answered || 0]);
		}
	}

	// ---- the panel -------------------------------------------------------------------------
	const TABS = [
		{ key: "answer", label: () => __("Requests"), count: () => st.fillable, icon: '<path d="M21 21l-4.3-4.3"/><circle cx="11" cy="11" r="7"/>' },
		{ key: "ask", label: () => __("Asked by Us"), count: () => st.answered, icon: '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>' },
		{ key: "rfqs", label: () => __("RxRFQs"), count: () => null, icon: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M9 13h6M9 17h6"/>' },
	];

	async function open(tab) {
		if (modal) return;
		try {
			st = await call("rx_pharmily.pos.state");
		} catch (e) {
			return toast(e.message, false);
		}
		if (!st.connected) return toast(__("RxPharmily isn't connected (RxPharmily Settings)."), false);
		const tabs = TABS.filter((t) => st[t.key]);
		if (!tabs.length) return toast(__("You don't have access to RxPharmily here."), false);
		modal = document.createElement("div");
		modal.className = "rxp-ov";
		modal.innerHTML = `<div class="rxp-modal" role="dialog" aria-modal="true">
			<div class="rxp-head">
				<div class="rxp-title"><span class="rxp-title-icon">${ICON}</span><div><b>RxPharmily</b><small>${esc(st.facility || __("The pharmacy network"))}</small></div></div>
				<div class="rxp-head-actions">
					<button type="button" class="rxp-link" data-act="refresh">${esc(__("Refresh"))}</button>
					<button type="button" class="rxp-x" data-act="close" aria-label="${esc(__("Close"))}">✕</button>
				</div>
			</div>
			<div class="rxp-tabs">${tabs
				.map((t) => `<button type="button" data-tab="${t.key}"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${t.icon}</svg>${esc(t.label())}<span class="rxp-count" data-count="${t.key}"></span></button>`)
				.join("")}</div>
			<div class="rxp-main"><div class="rxp-body"></div><aside class="rxp-photo" hidden></aside></div>
		</div>`;
		document.body.appendChild(modal);
		modal.addEventListener("keydown", (e) => {
			e.stopPropagation(); // keep POS Next's and rx_setup's keys out
			if (e.key === "Escape") e.preventDefault(), photoOpen() ? closePhoto() : closeAsked();
		});
		// no click-away close: a stray click outside mustn't lose a response or a request
		// being written. Close with × or Esc (which ask first while a form has changes).
		modal.querySelector('[data-act="close"]').onclick = closeAsked;
		modal.querySelector('[data-act="refresh"]').onclick = guard(() => show(modal.dataset.tab, true));
		modal.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = guard(() => show(b.dataset.tab))));
		counts();
		show(tab && st[tab] ? tab : tabs[0].key);
	}

	// a Respond or Ask form with something typed in it
	function editing() {
		const form = modal?.querySelector(".rxp-form");
		if (!form) return false;
		return [...form.querySelectorAll("input, textarea")].some((el) => el.value !== el.defaultValue);
	}

	// leaving a form (close, another tab, Refresh, Back) asks first if something was typed
	const guard = (fn) => () => {
		if (editing() && !confirm(__("Discard what you've entered?"))) return;
		fn();
	};
	const closeAsked = guard(() => close());

	function close() {
		modal?.remove();
		modal = null;
		call("rx_pharmily.pos.state").then((s) => ((st = s), badge())).catch(() => {});
	}

	function counts() {
		for (const t of TABS) {
			const el = modal?.querySelector(`[data-count="${t.key}"]`);
			if (!el) continue;
			const n = t.count();
			el.textContent = n ? String(n) : "";
			el.hidden = !n;
		}
	}

	const body = () => modal.querySelector(".rxp-body");
	const loading = (text) => (body().innerHTML = rx_pharmily.spinner(text || __("Loading…")));
	// a failed load: what went wrong in a sentence, and Try Again (no tracebacks)
	function failed(e) {
		const off = e.offline;
		body().innerHTML = `<div class="rxp-fail">
			<svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${
				off
					? '<path d="M12 20h.01"/><path d="M8.5 16.43a5 5 0 0 1 7 0"/><path d="M2 8.82a15 15 0 0 1 4.17-2.65"/><path d="M10.66 5c4.01-.36 8.14.9 11.34 3.76"/><path d="M16.85 11.25a10 10 0 0 1 2.22 1.68"/><path d="M5 13a10 10 0 0 1 5.24-2.76"/><path d="m2 2 20 20"/>'
					: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>'
			}</svg>
			<b>${esc(off ? __("RxPharmily can't be reached") : __("Couldn't load this"))}</b>
			<p>${esc(e.message)}</p>
			<button type="button" class="rxp-btn rxp-btn-2 rxp-retry">${esc(__("Try Again"))}</button>
		</div>`;
		body().querySelector(".rxp-retry").onclick = () => show(modal.dataset.tab, true);
	}

	// what's on screen: a load that finishes after you moved on (another tab, a form) doesn't
	// draw over it
	let view = 0;
	const stale = (my) => my !== view;

	function show(tab, fresh) {
		view++;
		closePhoto();
		modal.dataset.tab = tab;
		modal.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
		({ answer: showRequests, ask: showAsked, rfqs: showRfqs })[tab](fresh);
	}

	// ---- a request's photo, docked beside the list (over it on a small screen) -------------
	// r: { id, product, image_url, and a subtitle: sub, or code and requester (Requests) }
	const photoOpen = () => !!modal && !modal.querySelector(".rxp-photo").hidden;
	function showPhoto(r) {
		const aside = modal.querySelector(".rxp-photo");
		if (photoOpen() && aside.dataset.id === r.id) return closePhoto();
		aside.dataset.id = r.id;
		aside.innerHTML = `<header>
				<div><b>${esc(r.product)}</b><small>${esc(r.sub || [r.code, r.requester && r.requester.name].filter(Boolean).join(" · "))}</small></div>
				<a href="${esc(r.image_url)}" target="_blank" rel="noopener" title="${esc(__("Open in a new tab"))}">↗</a>
				<button type="button" class="rxp-x" aria-label="${esc(__("Close"))}">✕</button>
			</header>
			<div class="rxp-photo-img"><img src="${esc(r.image_url)}" alt=""></div>`;
		aside.querySelector(".rxp-x").onclick = closePhoto;
		aside.hidden = false;
		modal.classList.add("rxp-split");
		markPhoto();
	}
	function closePhoto() {
		const aside = modal?.querySelector(".rxp-photo");
		if (!aside) return;
		aside.hidden = true;
		aside.dataset.id = "";
		aside.innerHTML = "";
		modal.classList.remove("rxp-split");
		markPhoto();
	}
	function markPhoto() {
		const id = photoOpen() ? modal.querySelector(".rxp-photo").dataset.id : null;
		modal.querySelectorAll(".rxp-rq, .rxp-card[data-id]").forEach((c) => c.classList.toggle("on", c.dataset.id === id));
	}

	// ---- Requests: answer other facilities --------------------------------------------------
	let reqs = null;
	let reqFilter = "all";
	let reqInput = ""; // the search box, as typed

	async function showRequests(fresh) {
		const my = view;
		if (!reqs || fresh) {
			loading(__("Loading requests…"));
			try {
				const r = await call("rx_pharmily.mediscope.requests");
				reqs = r;
				st.fillable = r.fillable;
				counts();
				badge();
			} catch (e) {
				return stale(my) || failed(e);
			}
			if (stale(my)) return;
		}
		const all = reqs.requests;
		const have = all.filter((r) => r.match?.in_stock && !r.my_response);
		const answered = all.filter((r) => r.my_response);
		// the bar (filters, search box) is drawn once; typing redraws only the list, so the
		// box keeps its text and cursor
		body().innerHTML = `<div class="rxp-bar">
				${[["all", __("All"), all.length], ["have", __("I have it"), have.length], ["answered", __("Answered"), answered.length]]
					.map(([k, l, n]) => `<button type="button" class="rxp-chip${reqFilter === k ? " active" : ""}" data-f="${k}">${esc(l)} (${n})</button>`)
					.join("")}
				<input class="rxp-search" type="search" placeholder="${esc(__("Search product or facility"))}" value="${esc(reqInput)}">
			</div>
			<div class="rxp-req-list"></div>`;
		const list = () => {
			const q = reqInput.trim().toLowerCase();
			const pick = { all, have, answered }[reqFilter].filter((r) =>
				!q ? true : [r.product, r.code, r.requester.name, r.requester.region, r.match?.item_name].some((x) => (x || "").toLowerCase().includes(q))
			);
			const el = body().querySelector(".rxp-req-list");
			el.innerHTML = pick.length
				? `<div class="rxp-list">${pick.map(reqRow).join("")}</div>`
				: `<div class="rxp-empty">${esc(all.length ? __("Nothing matches.") : __("No open MediScope requests for you right now."))}</div>`;
			el.querySelectorAll("[data-respond]").forEach((b) => (b.onclick = guard(() => (closePhoto(), respondForm(all.find((r) => r.id === b.dataset.respond))))));
			el.querySelectorAll("[data-photo]").forEach((b) => (b.onclick = () => showPhoto(all.find((r) => r.id === b.dataset.photo))));
			markPhoto();
		};
		list();
		body().querySelectorAll("[data-f]").forEach((b) => (b.onclick = () => ((reqFilter = b.dataset.f), showRequests())));
		const s = body().querySelector(".rxp-search");
		s.oninput = () => {
			reqInput = s.value;
			clearTimeout(s._t);
			s._t = setTimeout(list, 150);
		};
	}

	function stockChips(m) {
		if (!m?.stock?.length) return `<span class="rxp-muted">${esc(__("None in stock"))}</span>`;
		return m.stock.map((s) => `<span class="rxp-tag">${esc(s.place)} <b>${num(s.qty)}</b></span>`).join("");
	}

	function reqRow(r) {
		const m = r.match;
		const you = !m
			? `<span class="rxp-pill grey">${esc(__("Not stocked"))}</span><span class="rxp-small rxp-muted">${esc(__("No matching item"))}</span>`
			: `<span class="rxp-pill ${m.in_stock ? "green" : "orange"}">${esc(m.in_stock ? __("In stock") : __("Out of stock"))}</span>
				<span class="rxp-small"><b>${esc(m.item_code)}</b> ${esc(m.item_name || "")}${m.price ? ` · ${money(m.price, reqs.currency)} / ${esc(m.uom)}` : ""}</span>
				<div class="rxp-tags">${stockChips(m)}</div>`;
		const sent = r.my_response ? `<div class="rxp-sent">${esc(__("You answered"))}: ${esc(r.my_response.availability === "full" ? __("Full") : __("Partial"))} · ${esc(r.my_response.facility_where_available)} · ${money(r.my_response.cost, r.my_response.currency)}</div>` : "";
		const thumb = r.image_url
			? `<button type="button" class="rxp-thumb" data-photo="${esc(r.id)}" title="${esc(__("View photo"))}"><img src="${esc(r.image_url)}" alt=""></button>`
			: `<div class="rxp-thumb rxp-thumb-none">${esc((r.product || "?").slice(0, 1).toUpperCase())}</div>`;
		const meta = [r.code, r.requester.name, r.requester.region].filter(Boolean).map(esc).join(" · ");
		const left = `${esc(__("Closes in"))} ${esc(timeLeft(r.deadline))}${r.response_count ? ` · ${esc(__("{0} answer(s)", [r.response_count]))}` : ""}`;
		return `<div class="rxp-rq" data-id="${esc(r.id)}">
			${thumb}
			<div class="rxp-rq-body">
				<div><b class="rxp-rq-title">${esc(r.product)}</b><div class="rxp-small rxp-muted">${meta}</div><div class="rxp-small rxp-muted">${left}</div></div>
				${r.comment ? `<div class="rxp-note">${esc(r.comment)}</div>` : ""}
				<div class="rxp-rq-you">${you}</div>
				${sent}
			</div>
			<div class="rxp-rq-act"><button type="button" class="rxp-btn ${r.my_response ? "rxp-btn-2" : ""}" data-respond="${esc(r.id)}">${esc(r.my_response ? __("Update") : __("Respond"))}</button></div>
		</div>`;
	}

	function respondForm(r) {
		view++;
		const m = r.match || {};
		const mine = r.my_response;
		const places = (o) => (o?.stock || []).map((s) => s.place).join(", ");
		const note = (o) => (o?.uom ? __("Price per {0}", [o.uom]) : "");
		let item = m.item_code || null;
		body().innerHTML = `<button type="button" class="rxp-link rxp-back">← ${esc(__("Back to requests"))}</button>
			<div class="rxp-form">
				<div class="rxp-ask"><b>${esc(r.product)}</b><div class="rxp-small rxp-muted">${esc(r.code)} · ${esc(r.requester.name)}${r.comment ? " · " + esc(r.comment) : ""}</div></div>
				<label class="rxp-field rxp-full"><span>${esc(__("Your item"))}</span>
					<div class="rxp-combo"><input class="rxp-item" value="${esc(m.item_code ? `${m.item_code}: ${m.item_name || ""}` : "")}" placeholder="${esc(__("Search your items"))}" autocomplete="off"><div class="rxp-sug" hidden></div></div>
					<small class="rxp-muted">${esc(__("Kept for next time this product is asked for. Not sent."))}</small>
				</label>
				<div class="rxp-tags rxp-full rxp-stock">${m.item_code ? stockChips(m) : ""}</div>
				<label class="rxp-field"><span>${esc(__("Availability"))}</span>
					<div class="rxp-seg"><button type="button" data-av="full">${esc(__("Full"))}</button><button type="button" data-av="partial">${esc(__("Partial"))}</button></div></label>
				<label class="rxp-field"><span>${esc(__("Cost"))} (${esc(reqs.currency)})</span><input class="rxp-cost" type="number" min="0" step="0.01" value="${esc(mine ? mine.cost : m.price || "")}"></label>
				<label class="rxp-field rxp-full"><span>${esc(__("Where"))}</span><input class="rxp-where" value="${esc(mine ? mine.facility_where_available : places(m))}"><small class="rxp-muted">${esc(__("Branches they can get it from. Quantities aren't sent."))}</small></label>
				<label class="rxp-field rxp-full"><span>${esc(__("Comment"))}</span><textarea class="rxp-comment" rows="2">${esc(mine ? (mine.comment || "").replace(/\n?Sent from ERPNext.*$/s, "") : note(m))}</textarea></label>
				<div class="rxp-full rxp-actions"><button type="button" class="rxp-btn rxp-send">${esc(mine ? __("Update Response") : __("Send Response"))}</button></div>
			</div>`;
		const $ = (s) => body().querySelector(s);
		let av = mine ? mine.availability : m.in_stock === false ? "partial" : "full";
		const setAv = (v) => ((av = v), body().querySelectorAll("[data-av]").forEach((b) => b.classList.toggle("active", b.dataset.av === v)));
		setAv(av);
		body().querySelectorAll("[data-av]").forEach((b) => (b.onclick = () => setAv(b.dataset.av)));
		$(".rxp-back").onclick = guard(() => showRequests());
		itemSearch($(".rxp-item"), $(".rxp-sug"), async (code) => {
			item = code;
			try {
				const o = await call("rx_pharmily.mediscope.offer", { item_code: code });
				$(".rxp-stock").innerHTML = stockChips(o);
				$(".rxp-where").value = places(o);
				if (o.price) $(".rxp-cost").value = o.price;
				$(".rxp-comment").value = note(o);
				setAv(o.in_stock ? "full" : "partial");
			} catch (e) {
				toast(e.message, false);
			}
		});
		$(".rxp-send").onclick = async (e) => {
			e.target.disabled = true;
			try {
				const out = await call("rx_pharmily.mediscope.respond", {
					request_id: r.id,
					availability: av,
					where: $(".rxp-where").value,
					cost: $(".rxp-cost").value,
					comment: $(".rxp-comment").value,
					item_code: item,
					code: r.code,
					product: r.product,
					requester: r.requester.name,
					deadline: r.deadline,
				});
				toast(out.replaced ? __("Response updated") : __("Response sent"));
				showRequests(true);
			} catch (err) {
				e.target.disabled = false;
				toast(err.message, false);
			}
		};
	}

	function itemSearch(input, box, onPick) {
		let t = null;
		input.addEventListener("input", () => {
			clearTimeout(t);
			const txt = input.value.trim();
			if (txt.length < 2) return (box.hidden = true);
			t = setTimeout(async () => {
				let rows = [];
				try {
					rows = await call("frappe.desk.search.search_link", { doctype: "Item", txt, filters: { disabled: 0, is_sales_item: 1 }, page_length: 8 });
				} catch (e) {}
				box.innerHTML = rows.map((r) => `<button type="button" data-code="${esc(r.value)}"><b>${esc(r.value)}</b> <span>${esc(r.description || r.label || "")}</span></button>`).join("") || `<div class="rxp-muted rxp-small">${esc(__("No items"))}</div>`;
				box.hidden = false;
			}, 220);
		});
		box.addEventListener("click", (e) => {
			const b = e.target.closest("[data-code]");
			if (!b) return;
			input.value = b.innerText.replace(/\s+/, ": ");
			box.hidden = true;
			onPick(b.dataset.code);
		});
	}

	// ---- Asked by Us -------------------------------------------------------------------------
	const STATUS = { Published: "blue", Fulfilled: "green", Expired: "orange", Closed: "grey", Cancelled: "red", Removed: "red" };

	async function showAsked() {
		const my = view;
		loading(__("Loading your requests…"));
		let rows;
		try {
			rows = await call("rx_pharmily.mediscope_ask.mine");
		} catch (e) {
			return stale(my) || failed(e);
		}
		st.answered = rows.filter((r) => ["Published", "Expired"].includes(r.status) && r.response_count).length;
		counts();
		badge();
		if (stale(my)) return;
		body().innerHTML = `<div class="rxp-bar"><span class="rxp-muted rxp-small">${esc(__("Answers are fetched every hour. Refresh on a request to check now."))}</span>
				<button type="button" class="rxp-btn rxp-ask-new">${esc(__("Ask on MediScope"))}</button></div>
			${rows.length ? rows.map(askCard).join("") : `<div class="rxp-empty">${esc(__("You haven't asked on MediScope yet."))}</div>`}`;
		body().querySelector(".rxp-ask-new").onclick = guard(() => (closePhoto(), askForm()));
		// a request's photo: the same viewer as the Requests tab
		body().querySelectorAll("[data-photo]").forEach((b) => {
			const a = rows.find((x) => x.name === b.dataset.photo);
			b.onclick = () =>
				a && showPhoto({ id: a.name, product: a.product, image_url: a.image_url, sub: [a.code, a.branch, a.asked_by_name && __("asked by {0}", [a.asked_by_name])].filter(Boolean).join(" · ") });
		});
		markPhoto();
		body().querySelectorAll("[data-act]").forEach(
			(b) =>
				(b.onclick = async () => {
					const { act, name, response } = b.dataset;
					if ((act === "close" || act === "cancel") && !confirm(act === "close" ? __("Close this request? Facilities can't answer it any more.") : __("Cancel this request?"))) return;
					b.disabled = true;
					try {
						if (act === "refresh") {
							const n = await call("rx_pharmily.mediscope_ask.refresh", { name });
							toast(n ? __("{0} new answer(s)", [n]) : __("No new answers"));
						} else {
							await call("rx_pharmily.mediscope_ask.act", { name, action: act, response_id: response || null });
							toast(__("Updated on RxPharmily"));
						}
						showAsked();
					} catch (e) {
						b.disabled = false;
						toast(e.message, false);
					}
				})
		);
	}

	function askCard(a) {
		const open = ["Published", "Expired"].includes(a.status);
		const answers = a.answers.length
			? a.answers
					.map(
						(x) => `<div class="rxp-answer${x.chosen ? " chosen" : ""}">
						<div><b>${esc(x.facility)}</b> <span class="rxp-muted rxp-small">${esc(x.region || "")}</span>${x.chosen ? ` <span class="rxp-pill green">${esc(__("Chosen"))}</span>` : ""}
							<div class="rxp-small">${esc(__(x.availability))} · ${esc(x.facility_where_available || "")}${x.address ? ` · <span class="rxp-muted">${esc(x.address)}</span>` : ""}</div>
							${x.comment ? `<div class="rxp-small rxp-muted rxp-pre">${esc(x.comment)}</div>` : ""}</div>
						<div class="rxp-right"><b>${money(x.cost, x.currency)}</b>${x.phone ? `<a class="rxp-small" href="tel:${esc(x.phone)}">${esc(x.phone)}</a>` : ""}
							${open ? `<button type="button" class="rxp-btn rxp-btn-sm" data-act="fulfil" data-name="${esc(a.name)}" data-response="${esc(x.response_id)}">${esc(__("Went with this"))}</button>` : ""}</div>
					</div>`
					)
					.join("")
			: `<div class="rxp-muted rxp-small">${esc(__("No answers yet."))}</div>`;
		return `<div class="rxp-card" data-id="${esc(a.name)}">
			<div class="rxp-card-head">
				${a.image_url ? `<button type="button" class="rxp-thumb rxp-ask-thumb" data-photo="${esc(a.name)}" title="${esc(__("View photo"))}"><img src="${esc(a.image_url)}" alt=""></button>` : ""}
				<div class="rxp-ask-main"><b class="rxp-rq-title rxp-inline">${esc(a.product)}</b> <span class="rxp-pill ${STATUS[a.status] || "grey"}">${esc(__(a.status))}</span>
					<div class="rxp-small rxp-muted">${esc(a.code || "")}${open && a.deadline ? " · " + esc(__("closes in {0}", [timeLeft(a.deadline.replace(" ", "T"))])) : ""}${a.branch ? " · " + esc(a.branch) : ""}${a.asked_by_name ? " · " + esc(__("asked by {0}", [a.asked_by_name])) : ""}</div>
					${a.comment ? `<div class="rxp-note">${esc(a.comment)}</div>` : ""}</div>
				${open ? `<div class="rxp-card-acts"><button type="button" class="rxp-btn rxp-btn-2 rxp-btn-sm" data-act="refresh" data-name="${esc(a.name)}">${esc(__("Refresh"))}</button><button type="button" class="rxp-btn rxp-btn-2 rxp-btn-sm" data-act="close" data-name="${esc(a.name)}">${esc(__("Close"))}</button><button type="button" class="rxp-btn rxp-btn-ghost rxp-btn-sm rxp-bad" data-act="cancel" data-name="${esc(a.name)}">${esc(__("Cancel"))}</button></div>` : ""}
			</div>
			<div class="rxp-answers">${answers}</div>
		</div>`;
	}

	function askForm() {
		view++;
		const d = new Date(Date.now() + 3 * 864e5);
		const pad = (n) => String(n).padStart(2, "0");
		const local = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
		body().innerHTML = `<button type="button" class="rxp-link rxp-back">← ${esc(__("Back to your requests"))}</button>
			<div class="rxp-form">
				<label class="rxp-field rxp-full"><span>${esc(__("Looking for"))}</span><input class="rxp-product" placeholder="${esc(__("Name, strength and form, e.g. Insulin Mixtard 30 vial"))}"></label>
				<label class="rxp-field rxp-full"><span>${esc(__("Note"))}</span><textarea class="rxp-comment" rows="2" placeholder="${esc(__("Quantity, pack, how soon. Every facility you ask sees it."))}"></textarea></label>
				<div class="rxp-field rxp-full"><span>${esc(__("Photo"))}</span><div class="rxp-photo-in"></div></div>
				<label class="rxp-field"><span>${esc(__("Answers by"))}</span><input class="rxp-deadline" type="datetime-local" value="${local}"></label>
				<label class="rxp-field"><span>${esc(__("Ask"))}</span><div class="rxp-seg"><button type="button" data-vis="All" class="active">${esc(__("Every facility"))}</button><button type="button" data-vis="Region">${esc(__("My region"))}</button></div></label>
				<div class="rxp-full rxp-actions"><button type="button" class="rxp-btn rxp-send">${esc(__("Ask"))}</button></div>
			</div>`;
		const $ = (s) => body().querySelector(s);
		let vis = "All";
		body().querySelectorAll("[data-vis]").forEach((b) => (b.onclick = () => ((vis = b.dataset.vis), body().querySelectorAll("[data-vis]").forEach((x) => x.classList.toggle("active", x === b)))));
		$(".rxp-back").onclick = guard(() => showAsked());
		const photo = window.rx_pharmily && rx_pharmily.photo_input ? rx_pharmily.photo_input($(".rxp-photo-in")) : null;
		$(".rxp-product").focus();
		$(".rxp-send").onclick = async (e) => {
			const product = $(".rxp-product").value.trim();
			if (!product) return toast(__("Say what you're looking for."), false);
			e.target.disabled = true;
			try {
				await call("rx_pharmily.mediscope_ask.ask", {
					product,
					comment: $(".rxp-comment").value,
					deadline: $(".rxp-deadline").value ? $(".rxp-deadline").value.replace("T", " ") + ":00" : null,
					visibility: vis,
					pos_profile: till(),
					image: photo ? photo.value() : null,
				});
				toast(__("Asked on MediScope"));
				showAsked();
			} catch (err) {
				e.target.disabled = false;
				toast(err.message, false);
			}
		};
	}

	// ---- RxRFQs ------------------------------------------------------------------------------
	const DOC_ICON = `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/></svg>`;

	async function showRfqs() {
		const my = view;
		loading(__("Loading RxRFQs…"));
		let rows;
		try {
			rows = await call("rx_pharmily.rfqs.list_rfqs", { kind: "open" });
		} catch (e) {
			return stale(my) || failed(e);
		}
		if (stale(my)) return;
		body().innerHTML = rows.length
			? `<div class="rxp-bar"><span class="rxp-muted rxp-small">${esc(__("Quote opens the desk on a new tab, with your item suggested for each line."))}</span></div>
				<div class="rxp-list">${rows
					.map(
						(r) => `<div class="rxp-rq rxp-rfq">
						<div class="rxp-thumb rxp-thumb-none rxp-doc">${DOC_ICON}</div>
						<div class="rxp-rq-body">
							<div><b class="rxp-rq-title">${esc(r.description || r.code)}</b>
								<div class="rxp-small rxp-muted">${esc([r.description ? r.code : "", r.requester].filter(Boolean).join(" · "))}</div></div>
							<div class="rxp-meta">
								<span class="rxp-tag">${esc(r.lines == 1 ? __("1 line") : __("{0} lines", [r.lines]))}</span>
								<span class="rxp-tag">${esc(__("Closes in"))} ${esc(timeLeft(r.deadline))}</span>
								${r.imported ? `<span class="rxp-pill green">${esc(__("Quoted"))}</span>` : ""}
							</div>
						</div>
						<div class="rxp-rq-act">${
							r.imported
								? `<button type="button" class="rxp-btn rxp-btn-2" data-open="${esc(r.imported)}" title="${esc(__("Open the quotation"))}">${esc(r.imported)} ↗</button>`
								: `<button type="button" class="rxp-btn" data-quote="${esc(r.id)}">${esc(__("Quote"))}</button>`
						}</div>
					</div>`
					)
					.join("")}</div>`
			: `<div class="rxp-empty">${esc(__("No open RxRFQs for your facility right now."))}</div>`;
		body().querySelectorAll("[data-quote]").forEach(
			(b) =>
				(b.onclick = () => {
					localStorage.setItem("rx_pharmily_quote", JSON.stringify({ id: b.dataset.quote, at: Date.now() }));
					window.open("/app/quotation", "_blank");
				})
		);
		body().querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => window.open(`/app/quotation/${encodeURIComponent(b.dataset.open)}`, "_blank")));
	}

	// ---- start ---------------------------------------------------------------------------
	(window.rx_pos_keys_extra = window.rx_pos_keys_extra || []).push(["Alt+M", "RxPharmily: MediScope and RxRFQs"]);
	document.addEventListener(
		"keydown",
		(e) => {
			if (st?.show && e.altKey && !e.ctrlKey && (e.key || "").toLowerCase() === "m") {
				e.preventDefault();
				e.stopPropagation();
				modal ? close() : open();
			}
		},
		true
	);

	// the POS may not have its CSRF token yet when this runs: try again for a while
	function boot(tries) {
		call("rx_pharmily.pos.state")
			.then((s) => {
				st = s;
				if (!st.show) return;
				let queued = false;
				new MutationObserver(() => {
					if (queued) return;
					queued = true;
					requestAnimationFrame(() => ((queued = false), decorate()));
				}).observe(document.documentElement, { childList: true, subtree: true });
				decorate();
			})
			.catch(() => tries < 6 && setTimeout(() => boot(tries + 1), 2500));
	}
	boot(0);

	const css = document.createElement("style");
	css.textContent = `
.rxp-side { position: relative; width: 3rem; height: 3rem; border-radius: .5rem; display: flex; align-items: center; justify-content: center; color: #4b5563; background: transparent; border: 0; cursor: pointer; transition: background .15s, color .15s; }
.rxp-side:hover { background: #f3f4f6; color: #111827; }
.rxp-side-badge { position: absolute; top: .3rem; right: .3rem; min-width: 1.05rem; height: 1.05rem; padding: 0 .25rem; border-radius: 999px; background: #ea580c; color: #fff; font-size: .65rem; font-weight: 700; line-height: 1.05rem; text-align: center; }
.rxp-side-tip { position: absolute; left: 100%; margin-left: .5rem; padding: .25rem .5rem; background: #111827; color: #fff; font-size: .75rem; border-radius: .25rem; white-space: nowrap; opacity: 0; pointer-events: none; transition: opacity .15s; z-index: 50; }
.rxp-side:hover .rxp-side-tip { opacity: 1; }
@media (min-width: 1024px) { .rxp-head-btn { display: none !important; } }
.rxp-ov { position: fixed; inset: 0; z-index: 9000; background: rgba(17,24,39,.45); display: flex; align-items: center; justify-content: center; padding: 1.5rem; }
.rxp-modal { width: min(1180px, 100%); height: min(860px, 100%); display: flex; flex-direction: column; background: #fff; color: #111827; border-radius: 1rem; box-shadow: 0 20px 50px rgba(0,0,0,.25); overflow: hidden; font-size: .9rem; }
.rxp-head { display: flex; align-items: center; justify-content: space-between; padding: 1.1rem 1.5rem; border-bottom: 1px solid #e5e7eb; }
.rxp-title { display: flex; align-items: center; gap: .85rem; }
.rxp-title b { display: block; font-size: 1.15rem; }
.rxp-title small { color: #6b7280; font-size: .85rem; }
.rxp-title-icon { width: 2.4rem; height: 2.4rem; border-radius: .6rem; display: flex; align-items: center; justify-content: center; background: #eff6ff; color: #2563eb; }
.rxp-head-actions { display: flex; align-items: center; gap: 1rem; }
.rxp-x { border: 0; background: none; font-size: 1.1rem; color: #6b7280; cursor: pointer; }
.rxp-tabs { display: flex; gap: .25rem; padding: 0 1.25rem; border-bottom: 1px solid #e5e7eb; background: #f9fafb; }
.rxp-tabs button { display: inline-flex; align-items: center; gap: .45rem; padding: .8rem .9rem; border: 0; border-bottom: 2px solid transparent; background: none; color: #4b5563; font-weight: 600; cursor: pointer; }
.rxp-tabs button.active { color: #ea580c; border-bottom-color: #ea580c; }
.rxp-count { min-width: 1.3rem; padding: 0 .4rem; border-radius: 999px; background: #fee2e2; color: #b91c1c; font-size: .72rem; line-height: 1.3rem; text-align: center; }
.rxp-tabs button:not(.active) .rxp-count { background: #e5e7eb; color: #374151; }
.rxp-body { flex: 1; overflow: auto; padding: 1.25rem 1.5rem; background: #f9fafb; }
.rxp-bar { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin-bottom: 1rem; }
.rxp-bar .rxp-btn { margin-left: auto; }
.rxp-chip { padding: .5rem .9rem; border-radius: .6rem; border: 1px solid #e5e7eb; background: #fff; color: #374151; font-weight: 500; cursor: pointer; }
.rxp-chip.active { border-color: #3b82f6; background: #eff6ff; color: #1d4ed8; }
.rxp-search { margin-left: auto; min-width: 240px; padding: .5rem .75rem; border: 1px solid #e5e7eb; border-radius: .6rem; background: #fff; color: inherit; }
.rxp-table { border: 1px solid #e5e7eb; border-radius: .75rem; overflow: hidden; background: #fff; }
.rxp-tr { display: grid; grid-template-columns: 2.2fr 1.3fr .8fr 2.4fr 7rem; gap: 1rem; align-items: start; padding: .85rem 1rem; border-top: 1px solid #f3f4f6; }
.rxp-rfq .rxp-tr { grid-template-columns: 2.4fr 1.6fr .6fr .9fr 9rem; }
.rxp-th { border-top: 0; background: #f9fafb; color: #374151; font-weight: 600; font-size: .8rem; padding: .65rem 1rem; }
.rxp-right { text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: .25rem; }
.rxp-main { flex: 1; min-height: 0; display: flex; position: relative; }
.rxp-main .rxp-body { min-width: 0; }
.rxp-req-list { display: flex; flex-direction: column; gap: .75rem; }
.rxp-rq { display: flex; gap: 1rem; padding: 1rem 1.1rem; background: #fff; border: 1px solid #e5e7eb; border-radius: .85rem; transition: border-color .15s, box-shadow .15s; }
.rxp-rq:hover { box-shadow: 0 2px 10px rgba(0,0,0,.05); }
.rxp-rq.on { border-color: #3b82f6; box-shadow: 0 0 0 3px rgba(59,130,246,.15); }
.rxp-thumb { flex: none; width: 4.25rem; height: 4.25rem; padding: 0; border: 1px solid #e5e7eb; border-radius: .6rem; overflow: hidden; background: #f3f4f6; cursor: zoom-in; }
.rxp-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; transition: transform .2s; }
.rxp-thumb:hover img { transform: scale(1.06); }
.rxp-thumb-none { display: flex; align-items: center; justify-content: center; color: #6b7280; font-size: 1.4rem; font-weight: 700; cursor: default; }
.rxp-rq-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: .55rem; }
.rxp-rq-act { flex: none; }
.rxp-rq-title { display: block; font-size: 1rem; margin-bottom: .15rem; }
.rxp-rq-you { display: flex; flex-wrap: wrap; align-items: center; gap: .35rem .6rem; padding-top: .55rem; border-top: 1px dashed #e5e7eb; }
.rxp-rq-you .rxp-tags { width: 100%; margin-top: 0; }
.rxp-rq .rxp-note { margin-top: 0; }
.rxp-photo { flex: none; width: 42%; display: flex; flex-direction: column; border-left: 1px solid #e5e7eb; background: #fff; }
.rxp-photo[hidden] { display: none; }
.rxp-photo header { display: flex; align-items: center; gap: .75rem; padding: .8rem 1.1rem; border-bottom: 1px solid #e5e7eb; }
.rxp-photo header div { flex: 1; min-width: 0; }
.rxp-photo header b, .rxp-photo header small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rxp-photo header small { color: #6b7280; }
.rxp-photo header a { color: #6b7280; text-decoration: none; font-size: 1.05rem; }
.rxp-photo-img { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; padding: 1.5rem; overflow: auto; }
.rxp-photo-img img { max-width: 100%; max-height: 100%; object-fit: contain; border-radius: .6rem; }
@media (max-width: 900px) { .rxp-photo { position: absolute; inset: 0; width: auto; z-index: 6; border-left: 0; } }
@media (max-width: 640px) {
	.rxp-body { padding: 1rem; }
	.rxp-search { min-width: 0; width: 100%; margin-left: 0; }
	.rxp-rq { padding: .85rem; gap: .75rem; }
	.rxp-thumb { width: 3.25rem; height: 3.25rem; }
	.rxp-rq { flex-wrap: wrap; }
	.rxp-rq-body { flex-basis: calc(100% - 4rem); }
	.rxp-rq-act { width: 100%; }
	.rxp-rq-act .rxp-btn { width: 100%; }
	.rxp-head { padding: .9rem 1rem; }
	.rxp-tabs { overflow-x: auto; padding: 0 .5rem; }
	.rxp-tabs button { white-space: nowrap; }
}
.rxp-small { font-size: .8rem; }
.rxp-muted { color: #6b7280; }
.rxp-bad { color: #dc2626 !important; }
.rxp-pre { white-space: pre-line; }
.rxp-note { margin-top: .35rem; padding: .3rem .55rem; border-radius: .4rem; background: #f3f4f6; font-size: .82rem; }
.rxp-sent { margin-top: .35rem; font-size: .8rem; color: #15803d; }
.rxp-tags { display: flex; flex-wrap: wrap; gap: .3rem; margin-top: .3rem; }
.rxp-tag { padding: .1rem .5rem; border-radius: 999px; background: #f3f4f6; font-size: .75rem; }
.rxp-pill { display: inline-block; padding: .1rem .55rem; border-radius: 999px; font-size: .72rem; font-weight: 600; }
.rxp-pill.green { background: #dcfce7; color: #15803d; }
.rxp-pill.orange { background: #ffedd5; color: #c2410c; }
.rxp-pill.blue { background: #dbeafe; color: #1d4ed8; }
.rxp-pill.red { background: #fee2e2; color: #b91c1c; }
.rxp-pill.grey { background: #f3f4f6; color: #4b5563; }
.rxp-btn { padding: .55rem 1rem; border-radius: .55rem; border: 0; background: #2563eb; color: #fff; font-weight: 600; cursor: pointer; white-space: nowrap; }
.rxp-btn:hover { background: #1d4ed8; }
.rxp-btn:disabled { opacity: .6; cursor: default; }
.rxp-btn-2 { background: #fff; color: #1f2937; border: 1px solid #d1d5db; }
.rxp-btn-2:hover { background: #f3f4f6; }
.rxp-btn-sm { padding: .3rem .65rem; font-size: .78rem; }
.rxp-link { border: 0; background: none; color: #2563eb; font-weight: 600; cursor: pointer; padding: 0; }
.rxp-back { margin-bottom: .9rem; }
.rxp-empty { padding: 4rem 0; text-align: center; color: #6b7280; }
.rxp-fail { display: flex; flex-direction: column; align-items: center; gap: .5rem; padding: 4rem 1rem; text-align: center; color: #6b7280; }
.rxp-fail b { color: #111827; font-size: 1rem; }
.rxp-fail p { max-width: 440px; margin: 0 0 .5rem; }
html.rx-dark .rxp-fail b { color: #f4f4f5; }
.rxp-card { background: #fff; border: 1px solid #e5e7eb; border-radius: .75rem; padding: .9rem 1rem; margin-bottom: .75rem; }
.rxp-card-head { display: flex; justify-content: space-between; gap: 1rem; }
.rxp-card-acts { display: flex; gap: 1rem; align-items: flex-start; }
.rxp-answers { margin-top: .7rem; display: flex; flex-direction: column; gap: .5rem; }
.rxp-answer { display: flex; justify-content: space-between; gap: 1rem; padding: .6rem .75rem; border: 1px solid #f3f4f6; border-radius: .55rem; background: #fafafa; }
.rxp-answer.chosen { border-color: #16a34a; }
.rxp-form { display: grid; grid-template-columns: 1fr 1fr; gap: .9rem 1.2rem; max-width: 760px; background: #fff; border: 1px solid #e5e7eb; border-radius: .75rem; padding: 1.1rem 1.2rem; }
.rxp-full { grid-column: 1 / -1; }
.rxp-ask { grid-column: 1 / -1; padding: .6rem .8rem; border-radius: .5rem; background: #f3f4f6; }
.rxp-field { display: flex; flex-direction: column; gap: .3rem; font-size: .82rem; font-weight: 500; }
.rxp-field input, .rxp-field textarea { padding: .5rem .7rem; border: 1px solid #d1d5db; border-radius: .5rem; background: #fff; color: inherit; font: inherit; font-weight: 400; }
.rxp-field small { font-weight: 400; }
.rxp-seg { display: inline-flex; padding: .15rem; border-radius: .55rem; background: #f3f4f6; align-self: flex-start; }
.rxp-seg button { padding: .4rem .9rem; border: 0; border-radius: .45rem; background: none; color: #4b5563; font-weight: 500; cursor: pointer; }
.rxp-seg button.active { background: #fff; color: #111827; box-shadow: 0 1px 2px rgba(0,0,0,.12); }
.rxp-actions { display: flex; justify-content: flex-end; }
.rxp-combo { position: relative; }
.rxp-combo input { width: 100%; }
.rxp-sug { position: absolute; z-index: 5; top: 100%; left: 0; right: 0; margin-top: .2rem; background: #fff; border: 1px solid #e5e7eb; border-radius: .5rem; box-shadow: 0 8px 20px rgba(0,0,0,.12); max-height: 240px; overflow: auto; }
.rxp-sug button { display: block; width: 100%; text-align: left; padding: .45rem .7rem; border: 0; background: none; color: inherit; cursor: pointer; font-weight: 400; }
.rxp-sug button span { color: #6b7280; font-size: .8rem; }
.rxp-sug button:hover { background: #f3f4f6; }
.rxp-toast { position: fixed; bottom: 1.5rem; left: 50%; transform: translateX(-50%); z-index: 10001; background: #16a34a; color: #fff; padding: .6rem 1rem; border-radius: .5rem; font-weight: 500; box-shadow: 0 4px 14px rgba(0,0,0,.2); }
.rxp-toast-bad { background: #dc2626; }
/* cards: one look across the tabs */
.rxp-list { display: flex; flex-direction: column; gap: .75rem; }
.rxp-rq, .rxp-card { transition: border-color .15s, box-shadow .15s, transform .15s; }
.rxp-rq:hover, .rxp-card:hover { border-color: #d1d5db; box-shadow: 0 4px 14px rgba(17,24,39,.06); }
.rxp-card { padding: 1rem 1.1rem; border-radius: .85rem; }
.rxp-doc { cursor: default; color: #2563eb; background: #eff6ff; border-color: #dbeafe; }
.rxp-meta { display: flex; flex-wrap: wrap; align-items: center; gap: .35rem; }
.rxp-inline { display: inline; }
.rxp-ask-thumb { width: 3.5rem; height: 3.5rem; display: block; }
.rxp-card.on { border-color: #3b82f6; box-shadow: 0 0 0 3px rgba(59,130,246,.15); }
.rxp-ask-main { flex: 1; min-width: 0; }
.rxp-rq-act { display: flex; align-items: flex-start; }
.rxp-answer { transition: border-color .15s, background .15s; }
.rxp-answer:hover { border-color: #e5e7eb; background: #fff; }
/* buttons, tabs, chips: hover, press, keyboard focus */
.rxp-btn, .rxp-btn-2, .rxp-chip, .rxp-tabs button, .rxp-seg button, .rxp-link, .rxp-x, .rxp-sug button { transition: background .15s, color .15s, border-color .15s, box-shadow .15s, transform .08s; }
.rxp-btn:hover:not(:disabled) { background: #1d4ed8; box-shadow: 0 4px 12px rgba(37,99,235,.28); }
.rxp-btn:active:not(:disabled) { transform: translateY(1px) scale(.98); box-shadow: none; }
.rxp-btn-2:hover:not(:disabled) { background: #f3f4f6; border-color: #9ca3af; box-shadow: 0 2px 8px rgba(17,24,39,.08); }
.rxp-btn-ghost { background: transparent; color: #374151; border: 1px solid transparent; }
.rxp-btn-ghost:hover:not(:disabled) { background: #fef2f2; box-shadow: none; }
.rxp-btn:focus-visible, .rxp-chip:focus-visible, .rxp-tabs button:focus-visible, .rxp-seg button:focus-visible, .rxp-link:focus-visible, .rxp-x:focus-visible, .rxp-thumb:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; }
.rxp-chip:hover:not(.active) { border-color: #9ca3af; background: #f9fafb; color: #111827; }
.rxp-tabs button:hover:not(.active) { color: #111827; background: rgba(17,24,39,.04); }
.rxp-tabs button { border-radius: .5rem .5rem 0 0; }
.rxp-seg button:hover:not(.active) { color: #111827; background: rgba(255,255,255,.6); }
.rxp-link { border-radius: .35rem; padding: .15rem .35rem; margin: -.15rem -.35rem; }
.rxp-link:hover { background: #eff6ff; color: #1d4ed8; }
.rxp-x { width: 2.1rem; height: 2.1rem; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; }
.rxp-x:hover { background: #f3f4f6; color: #111827; }
.rxp-search:focus, .rxp-field input:focus, .rxp-field textarea:focus { outline: none; border-color: #3b82f6; box-shadow: 0 0 0 3px rgba(59,130,246,.18); }
@media (max-width: 640px) {
	.rxp-bar .rxp-btn { width: 100%; margin-left: 0; }
	.rxp-card-head { flex-wrap: wrap; gap: .6rem .75rem; }
	.rxp-card-acts { width: 100%; }
	.rxp-card-acts .rxp-btn { flex: 1; }
	.rxp-answer { flex-direction: column; gap: .5rem; }
	.rxp-answer .rxp-right { align-items: flex-start; text-align: left; flex-direction: row; flex-wrap: wrap; align-items: center; gap: .5rem; }
	.rxp-chip { padding: .45rem .7rem; font-size: .85rem; }
	.rxp-form { padding: .9rem; }
	.rxp-actions .rxp-btn { width: 100%; }
	.rxp-title b { font-size: 1rem; }
	.rxp-head-actions { gap: .5rem; }
}
@media (max-width: 900px) { .rxp-tr, .rxp-rfq .rxp-tr { grid-template-columns: 1fr 1fr; } .rxp-th { display: none; } .rxp-form { grid-template-columns: 1fr; } .rxp-ov { padding: 0; } .rxp-modal { border-radius: 0; height: 100%; } }
html.rx-dark .rxp-side { color: #d1d5db; }
html.rx-dark .rxp-side:hover { background: #27272a; color: #fff; }
html.rx-dark .rxp-modal { background: #18181b; color: #f4f4f5; }
html.rx-dark .rxp-head, html.rx-dark .rxp-tabs { border-color: #27272a; }
html.rx-dark .rxp-tabs, html.rx-dark .rxp-body, html.rx-dark .rxp-th { background: #111113; }
html.rx-dark .rxp-tabs button { color: #a1a1aa; }
html.rx-dark .rxp-tabs button.active { color: #fb923c; border-bottom-color: #fb923c; }
html.rx-dark .rxp-title-icon { background: #1e293b; color: #93c5fd; }
html.rx-dark .rxp-rq, html.rx-dark .rxp-photo, html.rx-dark .rxp-table, html.rx-dark .rxp-card, html.rx-dark .rxp-form, html.rx-dark .rxp-chip, html.rx-dark .rxp-search, html.rx-dark .rxp-sug { background: #18181b; border-color: #27272a; color: #e4e4e7; }
html.rx-dark .rxp-tr, html.rx-dark .rxp-photo header, html.rx-dark .rxp-rq-you, html.rx-dark .rxp-thumb { border-color: #27272a; }
html.rx-dark .rxp-thumb { background: #27272a; }
html.rx-dark .rxp-rq.on, html.rx-dark .rxp-card.on { border-color: #3b82f6; }
html.rx-dark .rxp-th { color: #d4d4d8; }
html.rx-dark .rxp-chip.active { background: #1e3a8a; border-color: #3b82f6; color: #dbeafe; }
html.rx-dark .rxp-note, html.rx-dark .rxp-tag, html.rx-dark .rxp-ask, html.rx-dark .rxp-seg, html.rx-dark .rxp-answer { background: #27272a; border-color: #3f3f46; }
html.rx-dark .rxp-seg button { color: #a1a1aa; }
html.rx-dark .rxp-seg button.active { background: #3f3f46; color: #fff; }
html.rx-dark .rxp-field input, html.rx-dark .rxp-field textarea { background: #111113; border-color: #3f3f46; }
html.rx-dark .rxp-muted, html.rx-dark .rxp-title small, html.rx-dark .rxp-sug button span { color: #a1a1aa; }
html.rx-dark .rxp-btn-2 { background: #27272a; color: #e4e4e7; border-color: #3f3f46; }
html.rx-dark .rxp-link { color: #60a5fa; }
html.rx-dark .rxp-sug button:hover { background: #27272a; }
html.rx-dark .rxp-pill.green { background: #052e16; color: #86efac; }
html.rx-dark .rxp-pill.orange { background: #431407; color: #fdba74; }
html.rx-dark .rxp-pill.blue { background: #172554; color: #93c5fd; }
html.rx-dark .rxp-pill.red { background: #450a0a; color: #fca5a5; }
html.rx-dark .rxp-pill.grey { background: #27272a; color: #d4d4d8; }
html.rx-dark .rxp-sent { color: #86efac; }
html.rx-dark .rxp-tabs button:not(.active) .rxp-count { background: #27272a; color: #d4d4d8; }
html.rx-dark .rxp-rq:hover, html.rx-dark .rxp-card:hover { border-color: #3f3f46; box-shadow: 0 4px 14px rgba(0,0,0,.35); }
html.rx-dark .rxp-doc { background: #172554; border-color: #1e3a8a; color: #93c5fd; }
html.rx-dark .rxp-btn-2:hover:not(:disabled) { background: #3f3f46; border-color: #52525b; }
html.rx-dark .rxp-btn-ghost { background: transparent; color: #e4e4e7; }
html.rx-dark .rxp-btn-ghost:hover:not(:disabled) { background: #450a0a; }
html.rx-dark .rxp-chip:hover:not(.active) { border-color: #52525b; background: #27272a; color: #fff; }
html.rx-dark .rxp-tabs button:hover:not(.active) { color: #fff; background: rgba(255,255,255,.05); }
html.rx-dark .rxp-seg button:hover:not(.active) { color: #fff; background: rgba(255,255,255,.06); }
html.rx-dark .rxp-link:hover { background: #172554; color: #93c5fd; }
html.rx-dark .rxp-x:hover { background: #27272a; color: #fff; }
html.rx-dark .rxp-answer:hover { background: #18181b; border-color: #3f3f46; }`;
	document.head.appendChild(css);
})();
