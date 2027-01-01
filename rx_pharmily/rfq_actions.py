"""What the buyer does to an RxRFQ sent from ERPNext: award, close, cancel, extend the deadline,
and order from the awarded response.

Each action goes to RxPharmily (erp_rfq_action) straight away, then the RFQ is read back
(rfq_responses.sync) so its status, "Awarded To" and the responses' statuses match RxPharmily's.
Awarding there notifies the facilities the way an award in the RxPharmily app does. The roles
that can send RxRFQs are the ones that can do these (RxPharmily Settings → Sending RxRFQs).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import get_datetime, getdate, now_datetime

from rx_pharmily import client, rfq_responses as rr
from rx_pharmily.rfq_send import RFQ, _check, can_send

AWARDABLE = ("Published", "Expired", "Closed")
CLOSABLE = ("Published", "Expired")
EXTENDABLE = ("Published", "Expired", "Closed")
CANCELLABLE = ("Published", "Expired", "Closed")


def _rfq(name: str, remote: bool = True):
	"""remote: the action goes to RxPharmily (so needs the connection)."""
	doc = frappe.get_doc(RFQ, name)
	doc.check_permission("read")
	if remote:
		_check()
	elif not can_send():
		frappe.throw(_("You can't act on RxRFQs (RxPharmily Settings → Sending RxRFQs)."), frappe.PermissionError)
	if not doc.get("rx_pharmily_rxrfq_id"):
		frappe.throw(_("{0} wasn't sent to RxPharmily.").format(name))
	return doc


def _act(doc, action: str, **args) -> dict:
	out = client.rpc("erp_rfq_action", {"p_rfq_id": doc.rx_pharmily_rxrfq_id, "p_action": action, **args}) or {}
	rr.sync([doc.name])
	return out


def _state(doc, allowed: tuple, what: str) -> None:
	status = doc.get("rx_pharmily_rxrfq_status")
	if status not in allowed:
		frappe.throw(_("This RxRFQ is {0}; it can't be {1}.").format(_(status or "not sent"), what))


@frappe.whitelist()
def award(response: str) -> dict:
	"""Award the RxRFQ to this response, on RxPharmily: it's accepted, the others rejected."""
	resp = frappe.get_doc(rr.RESPONSE, response)
	doc = _rfq(resp.request_for_quotation)
	if doc.get("rx_pharmily_awarded_response"):
		frappe.throw(_("Already awarded to {0}.").format(frappe.db.get_value(rr.RESPONSE, doc.rx_pharmily_awarded_response, "facility_name")))
	_state(doc, AWARDABLE, _("awarded"))
	if resp.status == "Withdrawn":
		frappe.throw(_("This response was withdrawn on RxPharmily."))
	_act(doc, "award", p_response_id=resp.response_id)
	doc.add_comment("Info", _("Awarded to {0} by {1}.").format(resp.facility_name, frappe.utils.get_fullname()))
	return {"awarded": frappe.db.get_value(RFQ, doc.name, "rx_pharmily_awarded_response")}


@frappe.whitelist()
def close(name: str) -> str:
	"""No more responses; it can still be awarded or extended."""
	doc = _rfq(name)
	_state(doc, CLOSABLE, _("closed"))
	_act(doc, "close")
	doc.add_comment("Info", _("Closed on RxPharmily by {0}.").format(frappe.utils.get_fullname()))
	return frappe.db.get_value(RFQ, name, "rx_pharmily_rxrfq_status")


@frappe.whitelist()
def cancel(name: str) -> str:
	"""Withdrawn from RxPharmily. The RFQ can then be sent again."""
	doc = _rfq(name)
	_state(doc, CANCELLABLE, _("cancelled"))
	_act(doc, "cancel")
	doc.add_comment("Info", _("Cancelled on RxPharmily by {0}.").format(frappe.utils.get_fullname()))
	return frappe.db.get_value(RFQ, name, "rx_pharmily_rxrfq_status")


@frappe.whitelist()
def extend(name: str, deadline: str) -> str:
	"""A new deadline (site time); a closed or expired RxRFQ opens again."""
	from rx_pharmily.mediscope_ask import _utc_iso

	doc = _rfq(name)
	_state(doc, EXTENDABLE, _("extended"))
	if not deadline or get_datetime(deadline) <= now_datetime():
		frappe.throw(_("The new deadline must be in the future."))
	_act(doc, "extend", p_deadline=_utc_iso(deadline))
	doc.add_comment("Info", _("Deadline moved to {0} by {1}.").format(frappe.utils.format_datetime(deadline), frappe.utils.get_fullname()))
	return frappe.db.get_value(RFQ, name, "rx_pharmily_rxrfq_status")


def _order_for(sq: str) -> str | None:
	"""A draft or submitted Purchase Order already made from this quote."""
	return frappe.db.get_value(
		"Purchase Order Item", {"supplier_quotation": sq, "docstatus": ("<", 2), "parenttype": "Purchase Order"}, "parent"
	)


@frappe.whitelist()
def make_purchase_order(response: str) -> str:
	"""A draft Purchase Order from the awarded response, the normal ERPNext way (from its
	Supplier Quotation, made and submitted first if needed), so quote → order stays linked."""
	from erpnext.buying.doctype.supplier_quotation.supplier_quotation import make_purchase_order as from_quote

	resp = frappe.get_doc(rr.RESPONSE, response)
	doc = _rfq(resp.request_for_quotation, remote=False)
	if doc.get("rx_pharmily_awarded_response") != resp.name:
		frappe.throw(_("Order from the awarded response only. Award it first."))
	frappe.has_permission("Purchase Order", "create", throw=True)
	if resp.purchase_order and frappe.db.exists("Purchase Order", {"name": resp.purchase_order, "docstatus": ("<", 2)}):
		return resp.purchase_order

	sq_name = rr.make_supplier_quotation(resp.name)
	sq = frappe.get_doc("Supplier Quotation", sq_name)
	if sq.docstatus == 0:
		# the facility's awarded offer, as quoted: the order is where it gets reviewed
		sq.submit()
	elif sq.docstatus == 2:
		frappe.throw(_("{0} was cancelled. Make a new Supplier Quotation first.").format(sq_name))
	existing = _order_for(sq_name)
	if existing:
		resp.db_set("purchase_order", existing)
		return existing

	po = from_quote(sq_name)
	schedule = {r.name: r.schedule_date for r in doc.items}
	for item in po.items:
		rfq_row = frappe.db.get_value("Supplier Quotation Item", item.supplier_quotation_item, "request_for_quotation_item")
		when = resp.estimated_delivery_date or schedule.get(rfq_row)
		item.schedule_date = max(getdate(when), getdate()) if when else getdate()
	po.schedule_date = min(i.schedule_date for i in po.items) if po.items else getdate()
	po.insert()
	resp.db_set("purchase_order", po.name)
	po.add_comment("Info", _("From {0}'s awarded RxPharmily response {1} ({2}).").format(resp.facility_name, resp.name, doc.rx_pharmily_rxrfq_code))
	return po.name
