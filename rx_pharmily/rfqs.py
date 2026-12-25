"""Get from RxPharmily: copy an RxRFQ into a draft Quotation, or an award this
facility won into a draft Sales Order.

Products are RxPharmily's; items are the pharmacy's. Each RFQ line gets a
suggested Item (never a stored link): the item quoted for that product last
time, else the best match by ATC code, generic name, strength and form. The
person reviews every line before the draft is made, and nothing is sent back.
"""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.contacts.doctype.contact.contact import get_default_contact
from frappe.utils import flt, getdate, nowdate

from rx_pharmily import client, config

KINDS = {"open": ("erp_open_rfqs", "Quotation"), "awarded": ("erp_awarded_quotes", "Sales Order")}

STRENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)(?:\s*/\s*(\d*(?:\.\d+)?)\s*(ml|g))?", re.IGNORECASE)
FORMS = [
	(re.compile(r"\b(tab|tabs|tablets?|caplets?)\b", re.IGNORECASE), "tablet"),
	(re.compile(r"\b(cap|caps|capsules?)\b", re.IGNORECASE), "capsule"),
	(re.compile(r"\b(syr|syrup|susp|suspension|elixir)\b", re.IGNORECASE), "syrup"),
	(re.compile(r"\b(inj|injection|vial|ampoule|amp)\b", re.IGNORECASE), "injection"),
	(re.compile(r"\b(cream|crm)\b", re.IGNORECASE), "cream"),
	(re.compile(r"\b(oint|ointment)\b", re.IGNORECASE), "ointment"),
	(re.compile(r"\b(drops?)\b", re.IGNORECASE), "drops"),
	(re.compile(r"\b(inhaler|puff)\b", re.IGNORECASE), "inhaler"),
]


def _strength(text):
	m = STRENGTH.search(text or "")
	if not m:
		return None
	base = f"{m[1]}{m[2].lower().replace('µg', 'mcg')}"
	return f"{base}/{m[3] or '1'}{m[4].lower()}" if m[4] else base


def _form(text):
	return next((f for rx, f in FORMS if rx.search(text or "")), None)


def _norm(s):
	return " ".join((s or "").lower().split())


def _words(text):
	return {w for w in re.split(r"[^a-z]+", STRENGTH.sub(" ", _norm(text))) if len(w) > 2 and not _form(w)}


def _fetch(kind: str) -> list[dict]:
	if kind not in KINDS:
		frappe.throw(_("Unknown list."))
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	if client.settings().status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))
	return client.rpc(KINDS[kind][0]) or []


def _imported(doctype: str, rfq_id: str) -> str | None:
	return frappe.db.get_value(doctype, {"rx_pharmily_rfq_id": rfq_id, "docstatus": ("<", 2)}, "name")


@frappe.whitelist()
def list_rfqs(kind: str) -> list[dict]:
	"""The RFQs (or awards) to choose from, newest deadline first."""
	doctype = KINDS.get(kind, (None, None))[1]
	frappe.has_permission(doctype, "create", throw=True)
	out = []
	for r in _fetch(kind):
		out.append(
			{
				"id": r["id"],
				"code": r["code"],
				"requester": r["requester"]["name"],
				"description": r.get("description"),
				"lines": len(r.get("items") or []),
				"deadline": r.get("submission_deadline"),
				"award_date": r.get("award_date"),
				"imported": _imported(doctype, r["id"]),
			}
		)
	return out


def _items_index():
	meta = frappe.get_meta("Item")
	extra = [f for f in ("rx_generic_name", "rx_atc_code") if meta.has_field(f)]
	return frappe.get_all(
		"Item",
		{"disabled": 0, "is_sales_item": 1, "has_variants": 0},
		["name", "item_name", "stock_uom", *extra],
		limit_page_length=0,
	)


def _remembered(product_id: str) -> str | None:
	"""The item quoted for this product last time (on an earlier copied RFQ)."""
	for dt in ("Sales Order Item", "Quotation Item"):
		code = frappe.db.get_value(
			dt, {"rx_pharmily_product_id": product_id, "docstatus": ("<", 2)}, "item_code", order_by="creation desc"
		)
		if code:
			return code
	return None


def suggest_item(product: dict, items: list[dict]) -> tuple[str | None, int]:
	"""Best Item for an RxPharmily product: (item_code, confidence 0-100)."""
	code = _remembered(product["id"])
	if code and frappe.db.exists("Item", {"name": code, "disabled": 0}):
		return code, 99
	p_strength = _norm(product.get("strength")) or _strength(product.get("name"))
	p_form = _norm(product.get("dosage_form")) or _form(product.get("name"))
	p_generic = _norm(product.get("generic_name"))
	p_atc = _norm(product.get("atc_code")).split("/")[0].replace(" ", "")
	best, score = None, 0
	for it in items:
		name = it.item_name or it.name
		s_ = _strength(name)
		f_ = _form(name)
		if (p_strength and s_ and s_ != p_strength) or (p_form and f_ and f_ != p_form):
			continue  # a different strength or form is a different medicine
		atc = _norm(it.get("rx_atc_code")).replace(" ", "")
		generic = _norm(it.get("rx_generic_name"))
		same = (p_atc and len(p_atc) >= 5 and atc == p_atc) or (
			p_generic and (generic == p_generic or p_generic in _norm(name))
		)
		strength_ok = bool(p_strength and s_ == p_strength)
		if same and strength_ok:
			c = 95 if atc and atc == p_atc else 90
		elif same and not s_:
			c = 70
		else:
			wa, wb = _words(product.get("generic_name") or product.get("name")), _words(name)
			sim = len(wa & wb) / max(len(wa), len(wb)) if wa and wb else 0
			c = round(sim * (75 if strength_ok else 50))
		if c > score:
			best, score = it.name, c
	return (best, score) if score >= 50 else (None, 0)


def _uom_for(item_code: str, rfq_uom: str) -> tuple[str, bool]:
	"""The Item's UOM that is the RFQ's unit, if it has one (ERPNext then converts)."""
	stock = frappe.db.get_value("Item", item_code, "stock_uom")
	if _norm(stock) == _norm(rfq_uom):
		return stock, True
	for row in frappe.get_all("UOM Conversion Detail", {"parent": item_code, "parenttype": "Item"}, ["uom"]):
		if _norm(row.uom) == _norm(rfq_uom):
			return row.uom, True
	return stock, False


def _price(item_code: str, uom: str) -> float:
	"""Rate for one `uom` of the item from the shared selling price list."""
	pl = client.settings().price_list
	if not pl:
		return 0
	prices = frappe.get_all(
		"Item Price",
		{"item_code": item_code, "price_list": pl, "customer": ("is", "not set")},
		["price_list_rate", "uom"],
		order_by="valid_from desc",
	)
	if not prices:
		return 0

	def cf(u):
		if u == frappe.db.get_value("Item", item_code, "stock_uom"):
			return 1
		return (
			flt(frappe.db.get_value("UOM Conversion Detail", {"parent": item_code, "uom": u}, "conversion_factor")) or 0
		)

	for p in prices:
		if p.uom == uom:
			return flt(p.price_list_rate)
	p = prices[0]
	have, want = cf(p.uom or uom), cf(uom)
	return flt(p.price_list_rate) / have * want if have and want else 0


@frappe.whitelist()
def preview(kind: str, rfq_id: str) -> dict:
	"""Every RFQ line with a suggested Item, unit, quantity and rate, for review."""
	doctype = KINDS[kind][1]
	frappe.has_permission(doctype, "create", throw=True)
	rfq = next((r for r in _fetch(kind) if r["id"] == rfq_id), None)
	if not rfq:
		frappe.throw(_("That RFQ is no longer available."))
	offered = {i["rfq_item_id"]: i for i in (rfq.get("response") or {}).get("items") or []}
	index = None
	lines = []
	for li in rfq["items"]:
		o = offered.get(li["id"])
		if kind == "awarded" and not o:
			continue  # not part of the awarded response
		code, conf, note = None, 0, None
		if o and o.get("facility_item_code") and frappe.db.exists("Item", o["facility_item_code"]):
			code, conf = o["facility_item_code"], 100
		else:
			index = index if index is not None else _items_index()
			code, conf = suggest_item(li["product"], index)
		qty = flt(o["quantity"] if o else li["quantity"])
		uom, rate = li["uom"], 0
		if code:
			uom, same_unit = _uom_for(code, li["uom"])
			if not same_unit:
				note = _("{0} has no '{1}' unit: check the quantity.").format(code, li["uom"])
			rate = flt(o["rate"]) if o and same_unit else _price(code, uom)
		lines.append(
			{
				"rfq_item_id": li["id"],
				"product_id": li["product"]["id"],
				"product": li["product"]["name"],
				"rfq_qty": li["quantity"],
				"rfq_uom": li["uom"],
				"item_code": code,
				"item_name": frappe.db.get_value("Item", code, "item_name") if code else None,
				"confidence": conf,
				"qty": qty,
				"uom": uom,
				"rate": rate,
				"note": note or (o or {}).get("alternative_product_details"),
			}
		)
	return {
		"rfq": {
			k: rfq.get(k) for k in ("id", "code", "description", "currency", "submission_deadline", "delivery_date")
		},
		"requester": rfq["requester"],
		"doctype": doctype,
		"imported": _imported(doctype, rfq_id),
		"lines": lines,
	}


def _customer(requester: dict) -> str:
	name = frappe.db.get_value("Customer", {"rx_pharmily_facility_id": requester["facility_id"]}, "name")
	if name:
		_fill_contact(name, requester)
		return name
	group = frappe.db.get_single_value("Selling Settings", "customer_group") or frappe.db.get_value(
		"Customer Group", {"is_group": 0}, "name"
	)
	territory = frappe.db.get_single_value("Selling Settings", "territory") or frappe.db.get_value(
		"Territory", {"is_group": 0}, "name"
	)
	c = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": requester["name"],
			"customer_type": "Company",
			"customer_group": group,
			"territory": territory,
			"rx_pharmily_facility_id": requester["facility_id"],
			"email_id": requester.get("email"),
			"mobile_no": requester.get("phone"),
		}
	)
	c.insert()
	return c.name


def _fill_contact(customer: str, requester: dict) -> None:
	"""Add the email and phone the customer is still missing. RxPharmily only sends them once the
	facility shows them or its RFQ is awarded to us, often after the customer was made.
	What's already there is never changed, and a problem here never stops the draft."""
	email, phone = requester.get("email"), requester.get("phone")
	if not (email or phone):
		return
	messages = len(frappe.local.message_log)
	frappe.db.savepoint("rx_fill_contact")
	try:
		c = frappe.get_doc("Customer", customer)
		if not c.has_permission("write"):
			return
		contact = c.customer_primary_contact or get_default_contact("Customer", customer)
		if not contact:
			c.update({"email_id": email, "mobile_no": phone})
			c.save()  # ERPNext makes the primary contact from these
			return
		contact = frappe.get_doc("Contact", contact)
		add_email, add_phone = email and not contact.email_ids, phone and not contact.phone_nos
		if not (add_email or add_phone):
			return
		if add_email:
			contact.add_email(email, is_primary=1)
		if add_phone:
			contact.add_phone(phone, is_primary_mobile_no=1)
		contact.save()
		if c.customer_primary_contact:
			c.db_set({"email_id": contact.email_id, "mobile_no": contact.mobile_no})
	except Exception:  # noqa: BLE001 - the draft matters more than the contact
		frappe.db.rollback(save_point="rx_fill_contact")
		del frappe.local.message_log[messages:]
		frappe.log_error(title="RxPharmily: filling in the customer's contact failed")


@frappe.whitelist(methods=["POST"])
def create(kind: str, rfq_id: str, lines: str | list) -> str:
	"""Make the draft Quotation / Sales Order from the reviewed lines."""
	data = preview(kind, rfq_id)
	if data["imported"]:
		frappe.throw(_("Already copied: {0}").format(data["imported"]))
	lines = frappe.parse_json(lines) if isinstance(lines, str) else lines
	by_id = {li["rfq_item_id"]: li for li in data["lines"]}
	rows = []
	for li in lines:
		src = by_id.get(li.get("rfq_item_id"))
		if not src or not li.get("item_code"):
			continue  # left out by the person
		rows.append(
			{
				"item_code": li["item_code"],
				"qty": flt(li.get("qty")) or src["qty"],
				"uom": li.get("uom") or src["uom"],
				"rate": flt(li.get("rate")),
				"rx_pharmily_rfq_item_id": src["rfq_item_id"],
				"rx_pharmily_product_id": src["product_id"],
				"rx_pharmily_rfq_uom": src["rfq_uom"],
			}
		)
	if not rows:
		frappe.throw(_("Choose an item for at least one line."))
	rfq, s = data["rfq"], client.settings()
	customer = _customer(data["requester"])
	common = {
		"rx_pharmily_rfq": rfq["code"],
		"rx_pharmily_rfq_id": rfq["id"],
		"currency": rfq.get("currency"),
		"selling_price_list": s.price_list,
		"items": rows,
	}
	if kind == "open":
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Customer",
				"party_name": customer,
				"transaction_date": nowdate(),
				"valid_till": getdate(rfq["submission_deadline"]) if rfq.get("submission_deadline") else None,
				"rx_pharmily_delivery_date": getdate(rfq["delivery_date"]) if rfq.get("delivery_date") else None,
				**common,
			}
		)
	else:
		delivery = rfq.get("delivery_date")
		doc = frappe.get_doc(
			{
				"doctype": "Sales Order",
				"customer": customer,
				"po_no": rfq["code"],
				"transaction_date": nowdate(),
				"delivery_date": max(getdate(delivery), getdate(nowdate())) if delivery else getdate(nowdate()),
				**common,
			}
		)
	for r in doc.items:
		r.price_list_rate = r.rate  # keep the reviewed rate when ERPNext fills prices
	doc.flags.ignore_permissions = False
	doc.insert()
	return doc.name
