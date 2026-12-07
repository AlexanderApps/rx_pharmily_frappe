// A photo for a MediScope request, as the app's "Attach a photo (optional)": pick a file (a
// phone offers its camera), shrunk to at most 1600px as a JPEG, previewed with a remove
// button. Desk and POS (no jQuery, no desk helpers needed).
//   const ph = rx_pharmily.photo_input(element);   ph.value() → data URL or null;  ph.clear()
(() => {
	const rx = (window.rx_pharmily = window.rx_pharmily || {});
	if (rx.photo_input) return;
	const t = (s) => (typeof __ === "function" ? __(s) : s);
	const MAX = 1600;
	const QUALITY = 0.85;

	async function shrink(file) {
		let src;
		try {
			src = await createImageBitmap(file, { imageOrientation: "from-image" });
		} catch (e) {
			src = await new Promise((ok, bad) => {
				const img = new Image();
				img.onload = () => ok(img);
				img.onerror = bad;
				img.src = URL.createObjectURL(file);
			});
		}
		const w = src.width, h = src.height;
		const k = Math.min(1, MAX / Math.max(w, h));
		const c = document.createElement("canvas");
		c.width = Math.round(w * k);
		c.height = Math.round(h * k);
		const g = c.getContext("2d");
		g.fillStyle = "#fff"; // a transparent PNG becomes a white-backed JPEG
		g.fillRect(0, 0, c.width, c.height);
		g.drawImage(src, 0, 0, c.width, c.height);
		return c.toDataURL("image/jpeg", QUALITY);
	}

	rx.photo_input = (el) => {
		let value = null;
		const input = document.createElement("input");
		input.type = "file";
		input.accept = "image/*";
		input.hidden = true;
		const draw = (busy) => {
			el.querySelectorAll(".rxph-pick, .rxph-prev").forEach((n) => n.remove());
			if (value) {
				const prev = document.createElement("div");
				prev.className = "rxph-prev";
				prev.innerHTML = `<img alt=""><button type="button" class="rxph-x" aria-label="${t("Remove photo")}">✕</button>`;
				prev.querySelector("img").src = value;
				prev.querySelector("button").onclick = () => ((value = null), draw());
				el.appendChild(prev);
				return;
			}
			const pick = document.createElement("button");
			pick.type = "button";
			pick.className = "rxph-pick";
			pick.disabled = !!busy;
			pick.innerHTML = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8a2 2 0 0 1 2-2h2l2-2h6l2 2h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><circle cx="12" cy="13" r="3.5"/></svg><span>${busy ? t("Preparing the photo…") : t("Attach a photo (optional)")}</span>`;
			pick.onclick = () => input.click();
			el.appendChild(pick);
		};
		input.onchange = async () => {
			const file = input.files && input.files[0];
			input.value = "";
			if (!file) return;
			if (!/^image\//.test(file.type)) return alert(t("Pick an image."));
			draw(true);
			try {
				value = await shrink(file);
			} catch (e) {
				value = null;
				alert(t("That photo couldn't be read. Try another."));
			}
			draw();
		};
		el.classList.add("rxph");
		el.appendChild(input);
		draw();
		return { value: () => value, clear: () => ((value = null), draw()) };
	};

	const style = document.createElement("style");
	style.textContent = `
.rxph { --rxph-bg: var(--control-bg, #f3f4f6); --rxph-border: var(--border-color, #d1d5db); --rxph-muted: var(--text-muted, #6b7280); }
html.rx-dark .rxph, [data-theme="dark"] .rxph { --rxph-bg: #27272a; --rxph-border: #3f3f46; --rxph-muted: #a1a1aa; }
.rxph-pick { width: 100%; display: flex; align-items: center; justify-content: center; gap: .5rem; padding: 1rem; border: 1px dashed var(--rxph-border);
	border-radius: .65rem; background: var(--rxph-bg); color: var(--rxph-muted); font: inherit; font-size: .85rem; font-weight: 500; cursor: pointer;
	transition: border-color .15s, color .15s, background .15s; }
.rxph-pick:hover:not(:disabled) { border-color: #3b82f6; color: #2563eb; }
.rxph-pick:disabled { opacity: .6; cursor: default; }
.rxph-pick:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; }
.rxph-prev { position: relative; width: 120px; height: 120px; }
.rxph-prev img { width: 100%; height: 100%; object-fit: cover; border-radius: .65rem; border: 1px solid var(--rxph-border); }
.rxph-x { position: absolute; top: -8px; right: -8px; width: 22px; height: 22px; border-radius: 999px; border: 0; background: #dc2626; color: #fff;
	font-size: 11px; line-height: 22px; text-align: center; cursor: pointer; box-shadow: 0 1px 4px rgba(0,0,0,.25); transition: transform .1s, background .15s; }
.rxph-x:hover { background: #b91c1c; transform: scale(1.08); }`;
	document.head.appendChild(style);
})();
