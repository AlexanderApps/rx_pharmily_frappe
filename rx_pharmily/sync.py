"""Push the facility's selling price list to RxPharmily (sync_price_lines).

What goes: each Item Price on the chosen price list, for enabled sales items
with "Share with RxPharmily" ticked, keyed by the pharmacy's own item code.
Generic name and ATC code ride along when rx_setup's Item fields exist, so
RxPharmily can suggest matches. No stock levels.

When: a price or item change queues a push of that item a few seconds later
(deduplicated); every night the whole list goes, and codes no longer on sale
are switched off there. Never during a document save; ERPNext never waits on
RxPharmily.
"""

from __future__ import annotations

import frappe
from frappe.utils import cint, flt, now_datetime

from rx_pharmily import client, config
from rx_pharmily.install import SHARE

BATCH = 1000


def _ready():
	if not config.switched_on():
		return None  # switched off in Rx Setup: prices aren't shared
	s = client.settings()
	return s if (s.status == "Connected" and s.enabled and s.price_list and s.facility_id) else None


def lines(price_list: str, item_codes: list[str] | None = None) -> list[dict]:
	"""Price lines as RxPharmily expects them. With item_codes: just those items
	(an item no longer shared or priced comes back with active = False)."""
	item = frappe.get_meta("Item")
	extra = [f for f in ("rx_generic_name", "rx_atc_code") if item.has_field(f)]
	cond, args = "", {"pl": price_list}
	if item_codes:
		cond, args["codes"] = "and ip.item_code in %(codes)s", tuple(item_codes)
	rows = frappe.db.sql(
		f"""select ip.item_code, i.item_name, ip.price_list_rate as rate, ip.uom, i.stock_uom,
			ip.currency, ip.valid_from, ip.valid_upto, i.disabled, i.is_sales_item,
			i.`{SHARE}` as shared {"".join(f", i.`{f}`" for f in extra)}
		from `tabItem Price` ip join `tabItem` i on i.name = ip.item_code
		where ip.price_list = %(pl)s and ifnull(ip.customer, '') = '' {cond}
		order by ip.item_code, ip.valid_from desc""",
		args,
		as_dict=True,
	)
	today = now_datetime().date()
	out, seen = {}, set()
	for r in rows:
		if r.item_code in seen:  # newest valid_from per item wins
			continue
		if r.valid_from and r.valid_from > today:
			continue
		seen.add(r.item_code)
		uom = r.uom or r.stock_uom
		pack = None
		if uom != r.stock_uom:
			pack = frappe.db.get_value(
				"UOM Conversion Detail", {"parent": r.item_code, "uom": uom}, "conversion_factor"
			)
		active = (
			bool(r.shared) and not r.disabled and bool(r.is_sales_item) and not (r.valid_upto and r.valid_upto < today)
		)
		out[r.item_code] = {
			"item_code": r.item_code,
			"item_name": r.item_name,
			"rate": flt(r.rate, 2),
			"unit": uom,
			"pack_size": cint(pack) if pack and flt(pack) >= 1 and flt(pack) == cint(pack) else None,
			"currency": r.currency,
			"valid_from": str(r.valid_from) if r.valid_from else None,
			"generic_name": r.get("rx_generic_name"),
			"atc_code": r.get("rx_atc_code"),
			"active": active,
		}
	for code in item_codes or []:  # no price left on the list: switch it off
		if code not in out:
			out[code] = {"item_code": code, "item_name": code, "rate": 0, "active": False}
	return list(out.values())


def _push(s, batch: list[dict], full: bool = False, all_codes: list[str] | None = None) -> dict:
	args = {"p_facility_id": s.facility_id, "p_lines": batch, "p_full": full}
	if all_codes is not None:
		args["p_all_codes"] = all_codes
	return client.rpc("sync_price_lines", args) or {}


def _record(result: str | None = None, error: str | None = None) -> None:
	client.set_values(
		{"last_sync": now_datetime(), "last_result": result, "last_error": None} if not error else {"last_error": error}
	)


def push_items(item_codes: list[str]) -> None:
	"""Background: send these items' current prices."""
	s = _ready()
	if not s or not item_codes:
		return
	try:
		_push(s, lines(s.price_list, item_codes))
		_record(f"{len(item_codes)} item(s) updated")
	except client.NotLinked:
		return
	except client.Offline as e:  # no internet: tonight's full sync sends it
		_record(error=str(e))
		return
	except Exception as e:
		frappe.log_error(title="RxPharmily: price push failed")
		_record(error=str(e)[:500])
		raise  # the job retries are visible in RQ


def full_sync() -> str | None:
	"""Nightly, and Sync Prices Now: the whole list; codes not in it are switched off there."""
	s = _ready()
	if not s:
		return None
	try:
		all_lines = lines(s.price_list)
		shared = [l for l in all_lines if l["active"]]
		codes = [l["item_code"] for l in shared]
		upserted = 0
		for i in range(0, len(shared), BATCH):
			upserted += cint(_push(s, shared[i : i + BATCH]).get("upserted"))
		got = _push(s, [], full=True, all_codes=codes)
		msg = f"{len(shared)} prices sent, {cint(got.get('deactivated'))} switched off"
		_record(msg)
		return msg
	except client.NotLinked as e:
		_record(error=str(e))
		return None
	except client.Offline as e:  # no internet: next night (or Sync Prices Now) catches up
		_record(error=str(e))
		raise
	except Exception as e:
		frappe.log_error(title="RxPharmily: full price sync failed")
		_record(error=str(e)[:500])
		raise


def stop_sharing() -> None:
	"""Switch off every line of this facility's list on RxPharmily."""
	s = client.settings()
	if s.facility_id:
		_push(s, [], full=True, all_codes=[])


def forget() -> None:
	"""Drop the sign-in and facility (the connection itself is RxPharmily's)."""
	frappe.cache.delete_value(client.CACHE_KEY)
	client.store_refresh_token(None)
	client.set_values({"facility_id": None, "facility_name": None, "linked_on": None})


def _queue(item_code: str) -> None:
	if not _ready() or frappe.flags.in_import or frappe.flags.in_patch:
		return
	frappe.enqueue(
		"rx_pharmily.sync.push_items",
		queue="short",
		item_codes=[item_code],
		job_id=f"rx_pharmily_price::{item_code}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def on_price_change(doc, method=None) -> None:
	s = _ready()
	if s and doc.price_list == s.price_list:
		_queue(doc.item_code)


def on_item_change(doc, method=None) -> None:
	"""Sharing, enabled/disabled, name, generic or ATC changed: resend that item."""
	before = doc.get_doc_before_save()
	watched = (SHARE, "disabled", "is_sales_item", "item_name", "rx_generic_name", "rx_atc_code")
	if before and any(before.get(f) != doc.get(f) for f in watched):
		_queue(doc.name)
