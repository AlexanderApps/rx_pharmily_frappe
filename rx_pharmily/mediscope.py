"""MediScope from ERPNext: answer other facilities' "does anyone have this?" requests.

Requests are read live from RxPharmily (erp_open_mediscope), never stored. For each one
the page suggests your Item (the one you answered with for the same product before,
else the best match by name, strength and form), shows where you have it, branch by
branch, and its price on the shared selling price list. A person checks that and sends
the response (erp_submit_mediscope_response): availability, where, cost and a comment.
Quantities never leave ERPNext. What was sent is kept as an RxPharmily MediScope
Response, which is also how the item is remembered for the next request.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from rx_pharmily import client, config, rfqs

LOG = "RxPharmily MediScope Response"
DEFAULT_ROLES = ("Stock User", "Stock Manager")
BADGE_KEY = "rx_pharmily:mediscope_fillable"


# ---- who ---------------------------------------------------------------------------------


def responder_roles() -> set[str]:
	s = client.settings()
	return {r.role for r in s.get("mediscope_roles") or []} or set(DEFAULT_ROLES)


def can_respond(user: str | None = None) -> bool:
	"""Rx Home tile and every call here: the MediScope roles (RxPharmily Settings)."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return bool(roles & (responder_roles() | {"System Manager"}))


def _check() -> None:
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	if not can_respond():
		frappe.throw(_("You can't answer MediScope requests (RxPharmily Settings → MediScope)."), frappe.PermissionError)
	if client.settings().status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))


# ---- your stock and price ----------------------------------------------------------------


def _norm(text: str | None) -> str:
	return " ".join((text or "").lower().split())


def _locations() -> dict[str, set[str]]:
	"""Where stock can be offered from: each branch's selling warehouses (rx_stock), else
	every warehouse on its own."""
	try:
		from rx_stock.demand.history import branch_warehouses

		out = branch_warehouses()
		if out:
			return out
	except Exception:  # noqa: BLE001 -- rx_stock not installed (or no branches)
		pass
	return {
		w.warehouse_name or w.name: {w.name}
		for w in frappe.get_all("Warehouse", {"is_group": 0, "disabled": 0}, ["name", "warehouse_name"])
	}


def stock_by_location(item_code: str, locations: dict[str, set[str]] | None = None) -> dict[str, float]:
	"""{branch: quantity on hand} where there is some, most first."""
	locations = locations if locations is not None else _locations()
	qty = dict(
		frappe.get_all("Bin", {"item_code": item_code, "actual_qty": (">", 0)}, ["warehouse", "actual_qty"], as_list=True)
	)
	out = {}
	for place, whs in locations.items():
		q = sum(flt(qty.get(w)) for w in whs)
		if q > 0:
			out[place] = q
	return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _currency() -> str:
	pl = client.settings().price_list
	return (pl and frappe.db.get_value("Price List", pl, "currency")) or frappe.defaults.get_global_default("currency") or "GHS"


def item_offer(item_code: str, locations: dict[str, set[str]] | None = None) -> dict:
	"""What the page shows for one of your items: name, unit, stock by branch, price."""
	item = frappe.db.get_value("Item", item_code, ["item_name", "stock_uom"], as_dict=True)
	if not item:
		return {}
	stock = stock_by_location(item_code, locations)
	return {
		"item_code": item_code,
		"item_name": item.item_name,
		"uom": item.stock_uom,
		"stock": [{"place": p, "qty": q} for p, q in stock.items()],
		"in_stock": bool(stock),
		"price": rfqs._price(item_code, item.stock_uom),
	}


def _remembered(product: str) -> str | None:
	"""The item you answered with last time for the same product text."""
	code = frappe.db.get_value(LOG, {"product_key": _norm(product), "item_code": ("is", "set")}, "item_code", order_by="modified desc")
	return code if code and frappe.db.exists("Item", {"name": code, "disabled": 0}) else None


def suggest(product: str, index: list | None = None) -> tuple[str | None, int]:
	code = _remembered(product)
	if code:
		return code, 99
	index = index if index is not None else rfqs._items_index()
	# a MediScope product is plain text: no catalog id or ATC code. Its words without the
	# strength and form ("Amlodipine 10mg tablets" -> "amlodipine") stand in for the generic.
	words = rfqs._words(product)
	generic = " ".join(w for w in rfqs.STRENGTH.sub(" ", _norm(product)).replace("-", " ").split() if w in words)
	return rfqs.suggest_item({"id": "mediscope:" + _norm(product), "name": product, "generic_name": generic}, index)


# ---- the page ----------------------------------------------------------------------------


@frappe.whitelist()
def requests() -> dict:
	"""Open requests for your facility, each with your suggested item and what you have."""
	_check()
	rows = client.rpc("erp_open_mediscope") or []
	index, locations = None, _locations()
	logs = {
		r.request_id: r
		for r in frappe.get_all(LOG, {"request_id": ("in", [r["id"] for r in rows] or [""])}, ["request_id", "item_code"])
	}
	out = []
	for r in rows:
		code = (logs.get(r["id"]) or {}).get("item_code")
		conf = 100 if code else 0
		if not code:
			index = index if index is not None else rfqs._items_index()
			code, conf = suggest(r["product"], index)
		out.append({**r, "match": {**item_offer(code, locations), "confidence": conf} if code else None})
	fillable = sum(1 for r in out if not r.get("my_response") and (r["match"] or {}).get("in_stock"))
	frappe.cache.set_value(BADGE_KEY, fillable, expires_in_sec=6 * 3600)
	return {"requests": out, "currency": _currency(), "fillable": fillable}


@frappe.whitelist()
def offer(item_code: str) -> dict:
	"""The respond dialog, after the item is changed."""
	_check()
	return item_offer(item_code)


@frappe.whitelist()
def respond(
	request_id: str,
	availability: str,
	where: str,
	cost: float,
	comment: str | None = None,
	item_code: str | None = None,
	code: str | None = None,
	product: str | None = None,
	requester: str | None = None,
	deadline: str | None = None,
) -> dict:
	"""Send (or replace) your response, then keep a record of it."""
	_check()
	if availability not in ("full", "partial"):
		frappe.throw(_("Availability is Full or Partial."))
	if not (where or "").strip():
		frappe.throw(_("Say where it's available."))
	if flt(cost) <= 0:
		frappe.throw(_("Give a cost above 0."))
	currency = _currency()
	got = client.rpc(
		"erp_submit_mediscope_response",
		{
			"p_request_id": request_id,
			"p_response": {
				"availability": availability,
				"facility_where_available": where.strip(),
				"cost": flt(cost, 2),
				"currency": currency,
				"comment": (comment or "").strip(),
				"via_user": frappe.utils.get_fullname(frappe.session.user),
			},
		},
	) or {}
	name = frappe.db.get_value(LOG, {"request_id": request_id})
	doc = frappe.get_doc(LOG, name) if name else frappe.new_doc(LOG)
	doc.update(
		{
			"request_id": request_id,
			"response_id": got.get("response_id"),
			"code": code,
			"product": product,
			"product_key": _norm(product),
			"requester": requester,
			"deadline": (deadline or "")[:19].replace("T", " ") or None,
			"item_code": item_code or None,
			"availability": availability.title(),
			"facility_where_available": where.strip(),
			"cost": flt(cost, 2),
			"currency": currency,
			"comment": comment,
			"sent_by": frappe.session.user,
			"sent_on": now_datetime(),
		}
	)
	doc.save(ignore_permissions=True)
	frappe.cache.delete_value(BADGE_KEY)
	return {"replaced": bool(got.get("replaced")), "log": doc.name}


# ---- Rx Home -----------------------------------------------------------------------------


def show_tile(user: str | None = None) -> bool:
	s = client.settings()
	return config.switched_on() and s.status == "Connected" and bool(cint(s.get("mediscope_enabled"))) and can_respond(user)


def badge(user: str | None = None) -> dict | None:
	"""Requests you have stock for and haven't answered (as of the last look)."""
	n = cint(frappe.cache.get_value(BADGE_KEY))
	return {"count": n, "tone": "blue", "title": _("{0} request(s) you can fill").format(n)} if n else None


def refresh_badge() -> None:
	"""scheduler (hourly): count the requests you can fill, for the Rx Home badge."""
	s = client.settings()
	if not config.switched_on() or s.status != "Connected" or not cint(s.get("mediscope_enabled")):
		return
	try:
		rows = client.rpc("erp_open_mediscope") or []
	except Exception:  # noqa: BLE001 -- RxPharmily down: keep the last count
		return
	index, locations, n = None, _locations(), 0
	for r in rows:
		if r.get("my_response"):
			continue
		index = index if index is not None else rfqs._items_index()
		code, _conf = suggest(r["product"], index)
		if code and stock_by_location(code, locations):
			n += 1
	frappe.cache.set_value(BADGE_KEY, n, expires_in_sec=6 * 3600)
