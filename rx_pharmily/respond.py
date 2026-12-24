"""Send to RxPharmily: a submitted Quotation made from an RxRFQ goes back as
this facility's response (erp_submit_response), in the RFQ's own units.

Each line already knows its RFQ line and unit (set by Get from RxPharmily),
so no mapping is needed: quantities go back through the Item's own UOM
conversions; the rate is the line's net amount divided by that quantity.
Taxes and charges go as required additional costs. Sending an amended
Quotation replaces the quote while the RFQ is open.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, get_datetime, now_datetime, strip_html_tags

from rx_pharmily import client, config

DOCTYPE = "Quotation"


def _cf(item_code: str, uom: str) -> float:
	"""How many stock units one `uom` of the item is (0: no such unit)."""
	if uom == frappe.db.get_value("Item", item_code, "stock_uom"):
		return 1
	return flt(
		frappe.db.get_value(
			"UOM Conversion Detail", {"parent": item_code, "parenttype": "Item", "uom": uom}, "conversion_factor"
		)
	)


def _line(row) -> dict:
	"""One Quotation Item in the RFQ's unit."""
	rfq_uom = row.rx_pharmily_rfq_uom or row.uom
	if row.uom == rfq_uom:
		qty, units_per_pack = flt(row.qty), None
	else:
		per_rfq_unit = _cf(row.item_code, rfq_uom)
		if not per_rfq_unit:
			frappe.throw(
				_(
					"Row {0}: {1} has no '{2}' unit, which the RFQ asks in. Add it to the Item's UOMs or quote in {2}."
				).format(row.idx, row.item_code, rfq_uom)
			)
		qty = flt(row.stock_qty) / per_rfq_unit
		units_per_pack = flt(row.conversion_factor) / per_rfq_unit
	if qty <= 0:
		frappe.throw(_("Row {0}: quantity must be above 0.").format(row.idx))
	return {
		"rfq_item_id": row.rx_pharmily_rfq_item_id,
		"quantity": flt(qty, 3),
		"rate": flt(flt(row.net_amount) / qty, 4),
		"facility_item_code": row.item_code,
		"facility_item_name": row.item_name,
		"units_per_pack": flt(units_per_pack, 3) if units_per_pack and units_per_pack != 1 else None,
	}


def _cost(tax) -> dict:
	text = (tax.description or tax.account_head or "").lower()
	kind = (
		"delivery"
		if any(w in text for w in ("deliver", "ship", "freight", "transport"))
		else ("insurance" if "insur" in text else "tax")
	)
	return {
		"cost_type": kind,
		"description": tax.description or tax.account_head,
		"amount": flt(tax.tax_amount_after_discount_amount),
		"is_required": True,
	}


def payload(doc) -> dict:
	lines = [_line(r) for r in doc.items if r.rx_pharmily_rfq_item_id]
	if not lines:
		frappe.throw(_("No line of this Quotation came from the RxRFQ."))
	terms = strip_html_tags(doc.terms or "").strip()
	return {
		"currency": doc.currency,
		"quote_valid_until": str(get_datetime(f"{doc.valid_till} 23:59:59")) if doc.valid_till else None,
		"estimated_delivery_date": str(doc.get("rx_pharmily_delivery_date")) if doc.get("rx_pharmily_delivery_date") else None,
		"payment_terms": doc.payment_terms_template or "",
		"vendor_comment": terms[:2000],
		"via_user": frappe.session.user,
		"items": lines,
		"costs": [_cost(t) for t in doc.get("taxes") or [] if flt(t.tax_amount_after_discount_amount)],
	}


@frappe.whitelist(methods=["POST"])
def send_quotation(name: str) -> dict:
	doc = frappe.get_doc(DOCTYPE, name)
	if not frappe.get_meta(DOCTYPE).has_field("rx_pharmily_delivery_date"):
		frappe.throw(_("RxPharmily fields are missing: run bench migrate for this site."))
	doc.check_permission("submit")
	if doc.docstatus != 1:
		frappe.throw(_("Submit the Quotation first."))
	if not doc.rx_pharmily_rfq_id:
		frappe.throw(_("This Quotation didn't come from an RxRFQ."))
	if not doc.get("rx_pharmily_delivery_date"):
		frappe.throw(_("Set the delivery date (RxPharmily) first."))
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	if client.settings().status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))
	try:
		got = client.rpc("erp_submit_response", {"p_rfq_id": doc.rx_pharmily_rfq_id, "p_response": payload(doc)}) or {}
	except (client.Offline, client.NotLinked):
		raise  # already says what to do
	except client.RxPharmilyError as e:  # RxPharmily refused it: show its reason
		client.handled()  # shown once, with this title
		frappe.throw(str(e), title=_("RxPharmily didn't accept the quote"))
	doc.db_set({"rx_pharmily_response_id": got.get("response_id"), "rx_pharmily_sent_on": now_datetime()})
	doc.add_comment(
		"Info",
		_("{0} to RxPharmily for {1}: {2} line(s), total {3}.").format(
			_("Quote replaced") if got.get("replaced") else _("Quote sent"),
			doc.rx_pharmily_rfq,
			got.get("lines"),
			frappe.format_value(got.get("grand_total"), {"fieldtype": "Currency", "options": "currency"}, doc),
		),
	)
	return got
