// RxPharmily's waits use RxPharm's spinner (rx_setup: window.rx_loader). Without rx_setup:
// plain "Loading…" text and Frappe's freeze.
(() => {
	const rx = (window.rx_pharmily = window.rx_pharmily || {});
	const L = () => window.rx_loader;
	const t = (s) => (typeof __ === "function" ? __(s) : s);
	const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
	const none = { done() {} };
	rx.spinner = (text) => (L() ? L().spinner(text) : `<div style="text-align:center;padding:56px 0;opacity:.6">${esc(text || t("Loading…"))}</div>`);
	rx.cover = (el, text) => (L() ? L().cover(el, text) : none);
	rx.busy = (text) => (L() ? L().busy(text) : none);
	rx.load = (opts, text) => (L() ? L().load(opts, text) : frappe.call({ freeze: true, freeze_message: text, ...opts }));
})();
