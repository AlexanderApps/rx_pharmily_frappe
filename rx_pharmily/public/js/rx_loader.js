// RxPharmily's loading spinner: three thin arcs, bright to dim, each turning its own way over a soft glow,
// "LOADING…" beneath. For waits on RxPharmily (MediScope requests, RxRFQs), on the desk and
// the POS (no jQuery, no desk helpers needed).
//   rx_pharmily.spinner(text)         → HTML, for a list or panel that is still empty
//   rx_pharmily.cover(el, text)       → over a list already shown (it blurs behind); → done()
//   rx_pharmily.busy(text)            → over the whole page; → done()
//   rx_pharmily.load(call_opts, text) → frappe.call with busy() until it finishes (desk)
(() => {
	const rx = (window.rx_pharmily = window.rx_pharmily || {});
	if (rx.spinner) return;
	const t = (s) => (typeof __ === "function" ? __(s) : s);
	const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

	rx.spinner = (text) => `<div class="rxl" role="status" aria-live="polite">
		<svg class="rxl-mark" viewBox="0 0 48 48" aria-hidden="true">
			<circle class="rxl-outer" cx="24" cy="24" r="21" pathLength="360"/>
			<circle class="rxl-middle" cx="24" cy="24" r="16.5" pathLength="360"/>
			<circle class="rxl-inner" cx="24" cy="24" r="12" pathLength="360"/>
		</svg>
		<div class="rxl-text">${esc(text || t("Loading…"))}</div>
	</div>`;

	function veil(parent, text, page) {
		const el = document.createElement("div");
		el.className = "rxl-veil" + (page ? " rxl-page" : "");
		el.innerHTML = rx.spinner(text);
		parent.appendChild(el);
		requestAnimationFrame(() => el.classList.add("in"));
		let gone = false;
		return {
			done() {
				if (gone) return;
				gone = true;
				el.classList.remove("in");
				setTimeout(() => el.remove(), 180);
			},
		};
	}

	rx.cover = (target, text) => {
		const el = target && target.jquery ? target[0] : target;
		if (getComputedStyle(el).position === "static") el.style.position = "relative";
		return veil(el, text, false);
	};

	rx.busy = (text) => veil(document.body, text, true);

	rx.load = (opts, text) => {
		const b = rx.busy(text);
		return frappe.call({
			...opts,
			freeze: false,
			always: (r) => {
				b.done();
				opts.always && opts.always(r);
			},
		});
	};

	const style = document.createElement("style");
	style.id = "rxl-style";
	style.textContent = `
.rxl { --rxl-fg: var(--text-color, #111827); --rxl-muted: var(--text-muted, #6b7280);
	display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; padding: 56px 0; }
html.rx-dark .rxl { --rxl-fg: #f4f4f5; --rxl-muted: #a1a1aa; }
.rxl-mark { width: 48px; height: 48px; overflow: visible; fill: none; stroke-linecap: round; border-radius: 50%;
	background: radial-gradient(circle, color-mix(in srgb, var(--rxl-fg) 7%, transparent) 0 55%, transparent 72%); }
.rxl-mark circle { transform-origin: 24px 24px; }
.rxl-outer { stroke: var(--rxl-fg); stroke-width: 2.2; stroke-dasharray: 235 125; animation: rxl-spin 1.2s linear infinite; }
.rxl-middle { stroke: var(--rxl-fg); stroke-opacity: .55; stroke-width: 1.9; stroke-dasharray: 200 160; animation: rxl-spin 1.6s linear infinite reverse; }
.rxl-inner { stroke: var(--rxl-fg); stroke-opacity: .38; stroke-width: 1.7; stroke-dasharray: 105 255; animation: rxl-spin .95s linear infinite; }
.rxl-text { font-size: 11px; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase; color: var(--rxl-muted); }
@keyframes rxl-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .rxl-mark circle { animation-duration: 3s; } }
.rxl-veil { position: absolute; inset: 0; z-index: 5; display: flex; align-items: center; justify-content: center;
	background: color-mix(in srgb, var(--bg-color, #fff) 55%, transparent); backdrop-filter: blur(3px); -webkit-backdrop-filter: blur(3px);
	border-radius: inherit; opacity: 0; transition: opacity .18s ease; }
html.rx-dark .rxl-veil { background: rgba(24, 24, 27, .55); }
.rxl-veil.in { opacity: 1; }
.rxl-veil.rxl-page { position: fixed; z-index: 1060; }
.rxl-veil .rxl { padding: 0; }`;
	document.head.appendChild(style);
})();
