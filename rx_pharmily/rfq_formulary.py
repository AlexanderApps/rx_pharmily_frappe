"""Lines that weren't on RxPharmily, followed up (rfq_send asked for them to be added).

Every hour, and on the RFQ's Refresh, the formulary requests of submitted RFQs still waiting
are read (erp_formulary_status). An approved one links its RFQ line to the new product and
remembers it for that item, so the next RFQ matches it by itself; a rejected one says why.
Whoever made the RFQ is told either way.

While its RxRFQ is open and nobody has responded yet, Add to RxRFQ puts the approved lines on
it (erp_add_rfq_items). After that, they go out with the next RFQ.

Reading never changes anything on RxPharmily.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

from rx_pharmily import client
from rx_pharmily.rfq_send import LINE_FORMULARY, LINE_SENT, RFQ, RFQ_ITEM, _check, _remember

LINE_ADDED = "Product added"  # approved: the line has its product, not yet on the RxRFQ
LINE_REJECTED = "Formulary rejected"
CHUNK = 100


def _waiting(names: list[str] | None = None) -> list[dict]:
	filters = {"rx_pharmily_line_status": LINE_FORMULARY, "rx_pharmily_formulary_id": ("is", "set"), "docstatus": 1}
	if names:
		filters["parent"] = ("in", names)
	return frappe.get_all(RFQ_ITEM, filters, ["name", "parent", "item_code", "item_name", "rx_pharmily_formulary_id"])


def sync(names: list[str] | None = None) -> int:
	"""Read the waiting requests; returns how many were decided."""
	rows = _waiting(names)
	by_id: dict[str, list] = {}
	for r in rows:
		by_id.setdefault(r.rx_pharmily_formulary_id, []).append(r)
	ids = list(by_id)
	decided: dict[str, list[str]] = {}  # RFQ → lines of news
	remember: dict[str, str] = {}
	for i in range(0, len(ids), CHUNK):
		for got in client.rpc("erp_formulary_status", {"p_ids": ids[i : i + CHUNK]}) or []:
			product = got.get("product") or {}
			status = got.get("status")
			for r in by_id.get(got.get("id"), []):
				if status in ("approved", "merged") and product.get("id"):
					frappe.db.set_value(RFQ_ITEM, r.name, {"rx_pharmily_line_status": LINE_ADDED, "rx_pharmily_product_id": product["id"]})
					remember[product["id"]] = r.item_code
					decided.setdefault(r.parent, []).append(_("{0}: added to RxPharmily as {1}").format(r.item_name or r.item_code, product.get("name")))
				elif status == "rejected":
					frappe.db.set_value(RFQ_ITEM, r.name, "rx_pharmily_line_status", LINE_REJECTED)
					why = got.get("review_comment")
					decided.setdefault(r.parent, []).append(
						_("{0}: not added to RxPharmily").format(r.item_name or r.item_code) + (f" ({why})" if why else "")
					)
	_remember(remember)
	for name, news in decided.items():
		rfq = frappe.get_doc(RFQ, name)
		text = _("Formulary requests for {0}: {1}").format(name, "; ".join(news))
		rfq.add_comment("Info", text)
		from rx_pharmily.rfq_responses import _notify

		_notify(rfq, text)
	return sum(len(v) for v in decided.values())


def addable(doc) -> list:
	"""Lines with a product now, not on the RxRFQ yet."""
	return [r for r in doc.items if r.get("rx_pharmily_line_status") == LINE_ADDED and r.get("rx_pharmily_product_id")]


def can_add(doc) -> bool:
	return bool(
		doc.get("rx_pharmily_rxrfq_status") == "Published" and not doc.get("rx_pharmily_response_count") and addable(doc)
	)


@frappe.whitelist()
def add_to_rxrfq(name: str) -> int:
	"""Put the approved lines on the open RxRFQ (nobody has responded yet)."""
	doc = frappe.get_doc(RFQ, name)
	doc.check_permission("read")
	_check()
	rows = addable(doc)
	if not rows:
		frappe.throw(_("No lines are waiting to be added."))
	if doc.get("rx_pharmily_rxrfq_status") != "Published":
		frappe.throw(_("The RxRFQ isn't open. Send the RFQ again, or put these lines on a new one."))
	if doc.get("rx_pharmily_response_count"):
		frappe.throw(_("A facility has already responded, so lines can't be added. Put them on a new RFQ."))
	from rx_pharmily.rfq_send import _text

	got = client.rpc(
		"erp_add_rfq_items",
		{
			"p_rfq_id": doc.rx_pharmily_rxrfq_id,
			"p_items": [
				{
					"product_id": r.rx_pharmily_product_id,
					"quantity": flt(r.qty),
					"uom": r.uom,
					"comment": _text(r.description, 500) if r.description and _text(r.description, 500) != r.item_name else None,
				}
				for r in rows
			],
		},
	) or {}
	ids = got.get("item_ids") or []
	for i, r in enumerate(rows):
		frappe.db.set_value(RFQ_ITEM, r.name, {"rx_pharmily_line_status": LINE_SENT, "rx_pharmily_formulary_id": None,
			"rx_pharmily_rfq_item_id": ids[i] if i < len(ids) else None})
	doc.add_comment("Info", _("{0} line(s) added to {1} on RxPharmily: {2}").format(len(rows), doc.rx_pharmily_rxrfq_code,
		", ".join(r.item_name or r.item_code for r in rows)))
	return len(rows)
