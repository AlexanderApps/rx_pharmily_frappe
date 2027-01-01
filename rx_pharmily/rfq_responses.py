"""Responses to RxRFQs sent from ERPNext (rfq_send): read, listed, turned into quotes on request.

Every hour, and on the RFQ's Refresh, the RxRFQs still in play are read from RxPharmily
(erp_my_rfqs: their status and submitted responses). Each response is kept as an RxRFQ
Response, a copy that is never submitted; a new one notifies whoever sent the RFQ. Nothing
else is made: a Supplier Quotation comes only from Make Supplier Quotation, linked to the RFQ
and its lines so ERPNext's Supplier Quotation Comparison report works. A response edited on
RxPharmily afterwards updates its copy and a still-draft quote; a submitted quote gets a
comment and the response a "Changed on RxPharmily" flag.

Reading never changes anything on RxPharmily.
"""

from __future__ import annotations

import hashlib
import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

from rx_pharmily import client, config
from rx_pharmily.rfq_send import RFQ, RFQ_ITEM, can_send

RESPONSE = "RxRFQ Response"
RFQ_STATUS = {
	"published": "Published",
	"expired": "Expired",
	"closed": "Closed",
	"awarded": "Awarded",
	"cancelled": "Cancelled",
	"draft": "Published",
}
RESPONSE_STATUS = {"submitted": "Submitted", "underReview": "Under Review", "accepted": "Accepted", "rejected": "Rejected", "draft": "Submitted"}
WATCHED = ("Published", "Expired", "Closed", "Awarded")  # still read every hour
AWARDED_DAYS = 30  # an awarded one is still read this long (late edits, the winner's contacts)
CHUNK = 50


def _local(value):
	from rx_pharmily.mediscope_ask import _local

	return _local(value)


# ---- reading -------------------------------------------------------------------------------


def _watched(names: list[str] | None = None) -> dict[str, str]:
	"""RFQ name → RxRFQ id, for the RFQs to read."""
	filters = {"docstatus": 1, "rx_pharmily_rxrfq_id": ("is", "set")}
	if names:
		filters["name"] = ("in", names)
	else:
		filters["rx_pharmily_rxrfq_status"] = ("in", WATCHED)
	out = {}
	for r in frappe.get_all(RFQ, filters, ["name", "rx_pharmily_rxrfq_id", "rx_pharmily_rxrfq_status", "rx_pharmily_last_checked"]):
		if not names and r.rx_pharmily_rxrfq_status == "Awarded" and r.rx_pharmily_last_checked and getdate(r.rx_pharmily_last_checked) < getdate(
			add_days(nowdate(), -AWARDED_DAYS)
		):
			continue
		out[r.name] = r.rx_pharmily_rxrfq_id
	return out


def sync(names: list[str] | None = None) -> int:
	"""Read the RxRFQs from RxPharmily and bring their responses here. Returns how many are new."""
	watched = _watched(names)
	by_id = {v: k for k, v in watched.items()}
	ids = list(by_id)
	new = 0
	for i in range(0, len(ids), CHUNK):
		for row in client.rpc("erp_my_rfqs", {"p_ids": ids[i : i + CHUNK]}) or []:
			name = by_id.get(row.get("id"))
			if name:
				new += apply(name, row)
	return new


def _hash(resp: dict) -> str:
	"""'whole|quote': the whole response (refresh the copy), and the quote alone, without its
	status or the facility's contacts (those change with an award, not because it was edited)."""
	quote = {k: v for k, v in resp.items() if k not in ("status", "facility")}
	digest = lambda x: hashlib.sha1(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]
	return f"{digest(resp)}|{digest(quote)}"


def apply(rfq_name: str, row: dict) -> int:
	"""One RxRFQ as read: the RFQ's status, and its responses as RxRFQ Responses."""
	rfq = frappe.get_doc(RFQ, rfq_name)
	status = "Removed" if row.get("is_removed") else RFQ_STATUS.get(row.get("status"), rfq.get("rx_pharmily_rxrfq_status"))
	responses = row.get("responses") or []
	rfq.db_set(
		{
			"rx_pharmily_rxrfq_status": status,
			"rx_pharmily_deadline": _local(row.get("deadline")) or rfq.get("rx_pharmily_deadline"),
			"rx_pharmily_response_count": len(responses),
			"rx_pharmily_last_checked": now_datetime(),
		},
		update_modified=False,
	)

	rows = {r.get("rx_pharmily_rfq_item_id"): r for r in rfq.items if r.get("rx_pharmily_rfq_item_id")}
	by_product = {}
	for r in rfq.items:
		if r.get("rx_pharmily_product_id"):
			by_product.setdefault(r.rx_pharmily_product_id, r)
	names = {i["id"]: i.get("product_name") for i in row.get("items") or []}
	asked = len(row.get("items") or [])

	new, changed = [], []
	for resp in responses:
		h = _hash(resp)
		existing = frappe.db.get_value(RESPONSE, {"response_id": resp["id"]}, ["name", "content_hash", "supplier_quotation"], as_dict=True)
		if existing and existing.content_hash == h:
			continue
		doc = frappe.get_doc(RESPONSE, existing.name) if existing else frappe.new_doc(RESPONSE)
		_fill(doc, rfq, resp, rows, by_product, names, asked, h)
		if existing:
			doc.save(ignore_permissions=True)
			if (existing.content_hash or "|").split("|")[-1] != h.split("|")[-1]:
				changed.append(doc)
		else:
			doc.insert(ignore_permissions=True)
			new.append(doc)
	# responses gone from RxPharmily (withdrawn, or removed by its admins)
	seen = [r["id"] for r in responses]
	for gone in frappe.get_all(RESPONSE, {"request_for_quotation": rfq_name, "status": ("!=", "Withdrawn"), "response_id": ("not in", seen or [""])}, pluck="name"):
		frappe.db.set_value(RESPONSE, gone, "status", "Withdrawn", update_modified=False)

	_follow_award(rfq, row.get("awarded_response_id"))
	if new or changed:
		_mark_lowest(rfq_name)
	for doc in changed:
		_follow_quote(doc)
	if new:
		who = ", ".join(d.facility_name for d in new)
		text = _("{0} new response(s) on RxPharmily to {1} ({2}): {3}").format(len(new), rfq_name, rfq.get("rx_pharmily_rxrfq_code"), who)
		rfq.add_comment("Info", text)
		_notify(rfq, text)
	return len(new)


def _fill(doc, rfq, resp: dict, rows: dict, by_product: dict, names: dict, asked: int, h: str) -> None:
	f = resp.get("facility") or {}
	doc.update(
		{
			"request_for_quotation": rfq.name,
			"rxrfq_code": rfq.get("rx_pharmily_rxrfq_code"),
			"response_id": resp["id"],
			"facility_id": f.get("id"),
			"facility_name": f.get("name") or _("A facility"),
			"facility_phone": f.get("phone"),
			"facility_email": f.get("email"),
			"facility_region": f.get("region"),
			"facility_address": f.get("address"),
			"status": RESPONSE_STATUS.get(resp.get("status"), "Submitted"),
			"currency": (resp.get("currency") or "").upper() or None,
			"grand_total": flt(resp.get("grand_total")),
			"total_items_amount": flt(resp.get("total_items_amount")),
			"total_required_costs": flt(resp.get("total_required_costs")),
			"total_optional_costs": flt(resp.get("total_optional_costs")),
			"quote_valid_until": getdate(resp["quote_valid_until"]) if resp.get("quote_valid_until") else None,
			"estimated_delivery_date": getdate(resp["estimated_delivery_date"]) if resp.get("estimated_delivery_date") else None,
			"submitted_at": _local(resp.get("submitted_at")),
			"payment_terms": resp.get("payment_terms"),
			"incoterms": resp.get("incoterms"),
			"comment": resp.get("comment"),
			"lines_asked": asked,
			"lines_quoted": len(resp.get("lines") or []),
			"content_hash": h,
			"last_synced": now_datetime(),
		}
	)
	if doc.currency and not frappe.db.exists("Currency", doc.currency):
		doc.currency = None
	doc.set("lines", [])
	for line in resp.get("lines") or []:
		r = rows.get(line.get("rfq_item_id")) or by_product.get(line.get("product_id"))
		doc.append(
			"lines",
			{
				"rfq_item": r.name if r else None,
				"item_code": r.item_code if r else None,
				"item_name": r.item_name if r else None,
				"product_name": names.get(line.get("rfq_item_id")),
				"qty": flt(line.get("quantity")),
				"uom": r.uom if r else None,
				"rate": flt(line.get("rate")),
				"amount": flt(line.get("amount")),
				"offered_alternative": cint(bool(line.get("offered_alternative"))),
				"alternative": line.get("alternative_product_details"),
				"comment": line.get("comment"),
				"units_per_pack": flt(line.get("units_per_pack")) or None,
				"rxrfq_item_id": line.get("rfq_item_id"),
				"product_id": line.get("product_id"),
			},
		)
	doc.set("costs", [])
	for c in resp.get("costs") or []:
		doc.append("costs", {"cost_type": (c.get("type") or "other").title(), "description": c.get("description"), "amount": flt(c.get("amount")), "required": cint(bool(c.get("required")))})


def _follow_award(rfq, response_id: str | None) -> None:
	"""The RFQ's "Awarded To", whether the award was made here or in the RxPharmily app."""
	awarded = frappe.db.get_value(RESPONSE, {"response_id": response_id}, "name") if response_id else None
	if awarded == rfq.get("rx_pharmily_awarded_response"):
		return
	rfq.db_set("rx_pharmily_awarded_response", awarded, update_modified=False)
	if awarded:
		who = frappe.db.get_value(RESPONSE, awarded, "facility_name")
		rfq.add_comment("Info", _("Awarded on RxPharmily to {0} ({1}).").format(who, awarded))


def _mark_lowest(rfq_name: str) -> None:
	"""The lowest rate per RFQ line among the live responses (not withdrawn)."""
	live = frappe.get_all(RESPONSE, {"request_for_quotation": rfq_name, "status": ("!=", "Withdrawn")}, pluck="name")
	lines = frappe.get_all("RxRFQ Response Line", {"parent": ("in", live or [""]), "parenttype": RESPONSE}, ["name", "rfq_item", "rate"])
	best = {}
	for ln in lines:
		if ln.rfq_item and flt(ln.rate) > 0:
			best[ln.rfq_item] = min(best.get(ln.rfq_item, flt(ln.rate)), flt(ln.rate))
	for ln in lines:
		lowest = cint(bool(ln.rfq_item and flt(ln.rate) > 0 and flt(ln.rate) == best.get(ln.rfq_item)))
		frappe.db.set_value("RxRFQ Response Line", ln.name, "is_lowest", lowest, update_modified=False)


def _notify(rfq, text: str) -> None:
	for user in {rfq.owner}:
		if user and user not in ("Administrator", "Guest"):
			frappe.get_doc(
				{"doctype": "Notification Log", "for_user": user, "type": "Alert", "document_type": RFQ, "document_name": rfq.name, "subject": text}
			).insert(ignore_permissions=True)


def _follow_quote(resp) -> None:
	"""A response edited on RxPharmily: its draft quote follows; a submitted one is only told."""
	if not resp.supplier_quotation or not frappe.db.exists("Supplier Quotation", resp.supplier_quotation):
		return
	sq = frappe.get_doc("Supplier Quotation", resp.supplier_quotation)
	if sq.docstatus == 0:
		_fill_quote(sq, resp)
		sq.save(ignore_permissions=True)
		sq.add_comment("Info", _("Updated from RxPharmily: {0} changed the response.").format(resp.facility_name))
	else:
		frappe.db.set_value(RESPONSE, resp.name, "changed_on_rxpharmily", 1, update_modified=False)
		sq.add_comment("Info", _("{0} changed its response on RxPharmily after this quotation was submitted: see {1}.").format(resp.facility_name, resp.name))


def poll() -> None:
	"""scheduler (hourly): responses to the RxRFQs still in play, and the formulary requests
	still waiting (rfq_formulary)."""
	from rx_pharmily import rfq_formulary

	from rx_pharmily.rfq_send import ready

	if not config.switched_on() or client.settings().status != "Connected" or not ready():
		return
	for step, needed in ((sync, _watched), (rfq_formulary.sync, rfq_formulary._waiting)):
		if not needed():
			continue
		try:
			step()
		except client.RxPharmilyError:
			client.handled()


# ---- for the RFQ form ------------------------------------------------------------------------


@frappe.whitelist()
def refresh(name: str) -> dict:
	"""The RFQ's Refresh: read it from RxPharmily now."""
	frappe.get_doc(RFQ, name).check_permission("read")
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	from rx_pharmily.rfq_send import MIGRATE, ready

	if not ready():
		frappe.throw(_(MIGRATE))
	if client.settings().status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))
	from rx_pharmily import rfq_formulary

	decided = rfq_formulary.sync([name]) if rfq_formulary._waiting([name]) else 0
	new = sync([name]) if frappe.db.get_value(RFQ, name, "rx_pharmily_rxrfq_id") else 0
	return {"new": new, "decided": decided}


@frappe.whitelist()
def responses(name: str) -> dict:
	"""The responses section: what's here already (no call to RxPharmily)."""
	rfq = frappe.get_doc(RFQ, name)
	rfq.check_permission("read")
	from rx_pharmily.rfq_send import ready

	if not config.switched_on() or not ready():
		return {}
	out = []
	for r in frappe.get_all(RESPONSE, {"request_for_quotation": name}, ["*"], order_by="grand_total asc, submitted_at asc"):
		doc = frappe.get_doc(RESPONSE, r.name)
		out.append(
			{
				**{k: r.get(k) for k in ("name", "facility_name", "status", "grand_total", "currency", "quote_valid_until", "estimated_delivery_date",
					"lines_quoted", "lines_asked", "supplier_quotation", "purchase_order", "changed_on_rxpharmily", "payment_terms", "comment",
					"facility_phone", "facility_email", "total_required_costs", "total_optional_costs")},
				"lines": [{k: ln.get(k) for k in ("item_code", "item_name", "product_name", "qty", "uom", "rate", "amount", "is_lowest",
					"offered_alternative", "alternative", "comment")} for ln in doc.lines],
				"costs": [{k: c.get(k) for k in ("cost_type", "description", "amount", "required")} for c in doc.costs],
			}
		)
	from rx_pharmily.rfq_actions import AWARDABLE

	return {
		"responses": out,
		"awarded": rfq.get("rx_pharmily_awarded_response"),
		"can_award": rfq.get("rx_pharmily_rxrfq_status") in AWARDABLE and not rfq.get("rx_pharmily_awarded_response"),
		"status": rfq.get("rx_pharmily_rxrfq_status"),
		"last_checked": rfq.get("rx_pharmily_last_checked"),
		"can_act": can_send() and frappe.has_permission("Supplier Quotation", "create"),
	}


# ---- Make Supplier Quotation -------------------------------------------------------------------


def _supplier_for(resp) -> str:
	"""The facility's Supplier: the one linked to it, else one of the same name without a facility
	(linked now), else a new one."""
	if resp.facility_id:
		found = frappe.db.get_value("Supplier", {"rx_pharmily_facility_id": resp.facility_id}, "name")
		if found:
			return found
	same = frappe.db.get_value("Supplier", {"supplier_name": resp.facility_name}, ["name", "rx_pharmily_facility_id"], as_dict=True)
	if same and not same.rx_pharmily_facility_id:
		if resp.facility_id:
			frappe.db.set_value("Supplier", same.name, "rx_pharmily_facility_id", resp.facility_id)
		return same.name
	from rx_pharmily.rfq_send import placeholder_name

	group = frappe.db.get_value("Supplier", placeholder_name(), "supplier_group") if placeholder_name() else None
	doc = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": resp.facility_name if not same else f"{resp.facility_name} (RxPharmily)",
			"supplier_group": group or frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
			"supplier_type": "Company",
			"rx_pharmily_facility_id": resp.facility_id,
			"mobile_no": resp.facility_phone,
			"email_id": resp.facility_email,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _charge_account(company: str) -> str | None:
	"""Where a supplier's required costs (delivery, handling...) go on the quote."""
	for filters in (
		{"account_name": "Freight and Forwarding Charges"},
		{"account_type": "Chargeable"},
		{"account_type": "Expenses Included In Valuation"},
	):
		acc = frappe.db.get_value("Account", {**filters, "company": company, "is_group": 0, "disabled": 0}, "name")
		if acc:
			return acc
	return None


def _fill_quote(sq, resp) -> None:
	rfq = frappe.get_doc(RFQ, resp.request_for_quotation)
	rows = {r.name: r for r in rfq.items}
	sq.valid_till = resp.quote_valid_until or add_days(nowdate(), 7)
	company_currency = frappe.get_cached_value("Company", sq.company, "default_currency")
	if resp.currency and resp.currency != company_currency:
		from erpnext.setup.utils import get_exchange_rate

		rate = get_exchange_rate(resp.currency, company_currency, sq.transaction_date or nowdate())
		if not rate:
			frappe.throw(_("The response is in {0}. Add a Currency Exchange from {0} to {1} first.").format(resp.currency, company_currency))
		sq.currency, sq.conversion_rate = resp.currency, rate
	elif resp.currency:
		sq.currency, sq.conversion_rate = resp.currency, 1
	sq.set("items", [])
	for ln in resp.lines:
		r = rows.get(ln.rfq_item)
		if not r:
			continue
		desc = r.description or r.item_name
		if ln.offered_alternative:
			desc = _("Alternative offered: {0}").format(ln.alternative or _("see RxPharmily")) + "<br>" + (desc or "")
		sq.append(
			"items",
			{
				"item_code": r.item_code,
				"item_name": r.item_name,
				"description": desc,
				"qty": flt(ln.qty) or flt(r.qty),
				"uom": r.uom,
				"conversion_factor": flt(r.conversion_factor) or 1,
				"rate": flt(ln.rate),
				"warehouse": r.warehouse,
				"request_for_quotation": rfq.name,
				"request_for_quotation_item": r.name,
				"expected_delivery_date": resp.estimated_delivery_date,
			},
		)
	account = _charge_account(sq.company)
	sq.set("taxes", [])
	notes = []
	for c in resp.costs:
		if c.required and account:
			sq.append("taxes", {"charge_type": "Actual", "account_head": account, "description": f"{c.cost_type}: {c.description}", "tax_amount": flt(c.amount),
				"category": "Valuation and Total", "add_deduct_tax": "Add"})
		else:
			notes.append(f"{_('Optional') if not c.required else _('Required')}: {c.cost_type}, {c.description}, {flt(c.amount)}")
	terms = [
		_("From RxPharmily: {0}, response to {1}.").format(resp.facility_name, resp.rxrfq_code),
		*([_("Payment: {0}").format(resp.payment_terms)] if resp.payment_terms else []),
		*([_("Incoterms: {0}").format(resp.incoterms)] if resp.incoterms else []),
		*([_("Their note: {0}").format(resp.comment)] if resp.comment else []),
		*notes,
	]
	sq.terms = "<br>".join(frappe.utils.escape_html(t) for t in terms)


def _add_to_rfq(rfq, supplier: str) -> None:
	"""ERPNext submits a quote against an RFQ only from one of its suppliers: the facility joins
	the (submitted) RFQ's list, never emailed."""
	if any(s.supplier == supplier for s in rfq.suppliers):
		return
	row = frappe.get_doc(
		{
			"doctype": "Request for Quotation Supplier",
			"parent": rfq.name,
			"parenttype": RFQ,
			"parentfield": "suppliers",
			"idx": len(rfq.suppliers) + 1,
			"supplier": supplier,
			"supplier_name": frappe.db.get_value("Supplier", supplier, "supplier_name"),
			"send_email": 0,
			"quote_status": "Pending",
		}
	)
	row.db_insert()
	rfq.add_comment("Info", _("{0} added to the suppliers for its RxPharmily response.").format(supplier))


@frappe.whitelist()
def make_supplier_quotation(response: str) -> str:
	"""A draft Supplier Quotation from a response (its Supplier made the first time it's needed)."""
	resp = frappe.get_doc(RESPONSE, response)
	resp.check_permission("read")
	if not can_send():
		frappe.throw(_("You can't act on RxRFQs (RxPharmily Settings → Sending RxRFQs)."), frappe.PermissionError)
	frappe.has_permission("Supplier Quotation", "create", throw=True)
	if resp.supplier_quotation and frappe.db.exists("Supplier Quotation", {"name": resp.supplier_quotation, "docstatus": ("<", 2)}):
		return resp.supplier_quotation
	if resp.status == "Withdrawn":
		frappe.throw(_("This response was withdrawn on RxPharmily."))
	rfq = frappe.get_doc(RFQ, resp.request_for_quotation)
	if not any(ln.rfq_item for ln in resp.lines):
		frappe.throw(_("None of this response's lines matches a line of {0}.").format(rfq.name))
	supplier = _supplier_for(resp)
	_add_to_rfq(rfq, supplier)
	sq = frappe.new_doc("Supplier Quotation")
	sq.update({"supplier": supplier, "company": rfq.company, "transaction_date": nowdate(), "quotation_number": resp.rxrfq_code})
	_fill_quote(sq, resp)
	sq.insert()
	resp.db_set({"supplier": supplier, "supplier_quotation": sq.name, "changed_on_rxpharmily": 0})
	sq.add_comment("Info", _("Made from {0}'s RxPharmily response {1}.").format(resp.facility_name, resp.name))
	return sq.name
