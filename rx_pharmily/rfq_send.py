"""Sending an ERPNext Request for Quotation to RxPharmily: the buying side of RxRFQs.

The Send dialog on a submitted RFQ matches each line to an RxPharmily product
(erp_suggest_products; a product chosen before for the same item comes first) and lists the
lines without one as not sent, each with "Request formulary addition". Send publishes the
RxRFQ (erp_create_rfq, with the RFQ's name as source_ref, so a retry after a dropped
connection finds it instead of publishing a second one) and asks for the missing products
(erp_request_formulary). The RFQ keeps the RxRFQ's code and status, and each line whether it
was sent.

A placeholder Supplier, "RxPharmily", lets an RFQ meant only for RxPharmily be made at all
(ERPNext wants a supplier row); it never gets an email.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, get_fullname, getdate, now_datetime, strip_html_tags

from rx_pharmily import client, config

RFQ = "Request for Quotation"
RFQ_ITEM = "Request for Quotation Item"
PLACEHOLDER = "RxPharmily"
DEFAULT_ROLES = ("Purchase Manager",)
SCOPES = ("All", "Region", "Facility Type", "Facilities")
FACILITY_TYPES = ("Retail Pharmacy", "Hospital", "Wholesale Distributor", "Clinic", "Diagnostic Lab", "Other")
LINE_SENT, LINE_NOT_SENT, LINE_FORMULARY = "Sent", "Not sent", "Formulary requested"
SURE, CHECK = 90, 60  # confidence: sure from 90; a suggestion worth ticking from 60
DEADLINE_DAYS = 3


# ---- who ---------------------------------------------------------------------------------


def sender_roles() -> set[str]:
	return {r.role for r in client.settings().get("rxrfq_send_roles") or []} or set(DEFAULT_ROLES)


def can_send(user: str | None = None) -> bool:
	"""Also who may award, close, cancel and extend (RxPharmily Settings → Sending RxRFQs)."""
	from rx_pharmily.mediscope_ask import _roles

	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(_roles(user) & (sender_roles() | {"System Manager"}))


MIGRATE = "RxPharmily's fields for RFQs are missing: run bench migrate for this site."


def ready() -> bool:
	"""The fields and doctypes this feature needs are on the site (bench migrate makes them).
	Until then the RFQ shows a note instead of failing on a missing column."""
	return bool(
		frappe.get_meta(RFQ_ITEM).has_field("rx_pharmily_rfq_item_id")
		and frappe.get_meta(RFQ).has_field("rx_pharmily_awarded_response")
		and frappe.get_meta("Supplier").has_field("rx_pharmily_facility_id")
		and frappe.db.table_exists("RxRFQ Response")
	)


def _check() -> None:
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	if not ready():
		frappe.throw(_(MIGRATE))
	if not can_send():
		frappe.throw(_("You can't send RxRFQs (RxPharmily Settings → Sending RxRFQs)."), frappe.PermissionError)
	if client.settings().status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))


@frappe.whitelist()
def status(name: str) -> dict:
	"""For the form's buttons: may this person send, and where the RFQ went."""
	doc = frappe.get_doc(RFQ, name)
	doc.check_permission("read")
	if not config.switched_on():
		return {}
	if not ready():
		return {"needs_migrate": True}
	s = client.settings()
	return {
		"can_send": config.switched_on() and s.status == "Connected" and can_send() and doc.docstatus == 1,
		"code": doc.get("rx_pharmily_rxrfq_code"),
		"status": doc.get("rx_pharmily_rxrfq_status"),
		"sendable": not _is_live(doc),
		"addable": _addable(doc),
		"waiting": sum(1 for r in doc.items if r.get("rx_pharmily_line_status") == LINE_FORMULARY),
	}


def _addable(doc) -> int:
	from rx_pharmily.rfq_formulary import addable, can_add

	return len(addable(doc)) if can_add(doc) else 0


def _is_live(doc) -> bool:
	"""Sent, and not cancelled since: it can't be sent again."""
	return bool(doc.get("rx_pharmily_rxrfq_id")) and doc.get("rx_pharmily_rxrfq_status") != "Cancelled"


# ---- the placeholder supplier ------------------------------------------------------------


def placeholder_name() -> str | None:
	return frappe.db.get_value("Supplier", {"supplier_name": PLACEHOLDER}, "name")


def ensure_placeholder_supplier() -> None:
	"""after_install/after_migrate: the "RxPharmily" supplier, once a supplier group exists."""
	if placeholder_name():
		return
	group = (
		frappe.db.get_single_value("Buying Settings", "supplier_group")
		or next((g for g in ("Pharmaceutical", "Distributor") if frappe.db.exists("Supplier Group", g)), None)
		or frappe.db.get_value("Supplier Group", {"is_group": 0}, "name", order_by="creation")
		or frappe.db.get_value("Supplier Group", {}, "name", order_by="lft")
	)
	if not group:
		return  # a site before the setup wizard: the next migrate makes it
	frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": PLACEHOLDER,
			"supplier_group": group,
			"supplier_type": "Company",
			"supplier_details": _(
				"Stands for RxPharmily on a Request for Quotation that is sent there (Send to RxPharmily). "
				"It never gets an email."
			),
		}
	).insert(ignore_permissions=True)


def on_rfq_validate(doc, method=None) -> None:
	"""doc_events: Request for Quotation validate. The placeholder row never sends email."""
	ph = placeholder_name()
	for row in doc.get("suppliers") or []:
		if ph and row.supplier == ph:
			row.send_email = 0


# ---- the dialog ----------------------------------------------------------------------------


def _text(html: str | None, limit: int = 2000) -> str:
	"""HTML from a Text Editor as plain text, blank lines squeezed."""
	import html as htmllib
	import re

	text = htmllib.unescape(strip_html_tags((html or "").replace("<br>", "\n").replace("</p>", "\n")))
	return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()[:limit]


def _utc_iso(value) -> str:
	from rx_pharmily.mediscope_ask import _utc_iso

	return _utc_iso(value)


def _item_fields() -> list[str]:
	meta = frappe.get_meta("Item")
	return [f for f in ("rx_generic_name", "rx_atc_code") if meta.has_field(f)]


def _suggest(lines: list[dict]) -> dict[str, list[dict]]:
	"""erp_suggest_products, by line key."""
	if not lines:
		return {}
	got = client.rpc("erp_suggest_products", {"p_lines": lines}) or []
	return {str(g.get("key")): g.get("candidates") or [] for g in got}


def _get(name: str):
	doc = frappe.get_doc(RFQ, name)
	doc.check_permission("read")
	if doc.docstatus != 1:
		frappe.throw(_("Submit the Request for Quotation first."))
	return doc


@frappe.whitelist()
def defaults(name: str) -> dict:
	"""What the Send dialog starts with: each line with its candidate products (the one to
	tick already chosen when the match is good enough), dates, and who can be invited."""
	_check()
	doc = _get(name)
	if _is_live(doc):
		frappe.throw(_("Already on RxPharmily as {0}.").format(doc.rx_pharmily_rxrfq_code))
	extra = _item_fields()
	items = {
		i.name: i
		for i in frappe.get_all(
			"Item", {"name": ("in", [r.item_code for r in doc.items])}, ["name", "item_name", *extra]
		)
	}
	ask = []
	for r in doc.items:
		it = items.get(r.item_code) or {}
		ask.append(
			{
				"key": r.name,
				"item_code": r.item_code,
				"name": r.item_name or it.get("item_name") or r.item_code,
				"generic_name": it.get("rx_generic_name"),
				"atc_code": it.get("rx_atc_code"),
			}
		)
	found = _suggest(ask)
	lines = []
	for r in doc.items:
		candidates = found.get(r.name, [])
		top = candidates[0] if candidates else None
		lines.append(
			{
				"row": r.name,
				"idx": r.idx,
				"item_code": r.item_code,
				"item_name": r.item_name,
				"qty": flt(r.qty),
				"uom": r.uom,
				"candidates": candidates,
				"chosen": top["id"] if top and cint(top.get("confidence")) >= CHECK else None,
			}
		)

	deadline = add_days(now_datetime(), DEADLINE_DAYS).replace(second=0, microsecond=0)
	wanted = max([getdate(r.schedule_date) for r in doc.items if r.schedule_date] or [getdate(doc.schedule_date or deadline)])
	delivery = wanted if wanted > getdate(deadline) else getdate(add_days(deadline, 4))
	invitable = [
		{"supplier": r.supplier, "supplier_name": r.supplier_name, "facility_id": f}
		for r in doc.suppliers
		if (f := frappe.db.get_value("Supplier", r.supplier, "rx_pharmily_facility_id"))
	]
	return {
		"name": doc.name,
		"lines": lines,
		"deadline": str(deadline)[:19],  # Frappe's Datetime wants the seconds
		"delivery_date": str(delivery),
		"comment": _text(doc.get("message_for_supplier")),
		"suppliers": invitable,
		"scopes": list(SCOPES),
		"facility_types": list(FACILITY_TYPES),
		"sure": SURE,
		"check": CHECK,
	}


@frappe.whitelist()
def search_products(query: str) -> list[dict]:
	"""The dialog's search, to pick a product by hand."""
	_check()
	query = (query or "").strip()
	if len(query) < 3:
		return []
	return _suggest([{"key": "q", "name": query, "generic_name": query}]).get("q", [])


# ---- sending -------------------------------------------------------------------------------


def _visibility(opts: dict, doc) -> tuple[dict, str]:
	"""What erp_create_rfq gets, and the words the RFQ shows ("Visible To")."""
	scope = opts.get("scope") or "All"
	if scope not in SCOPES:
		frappe.throw(_("Visible to: {0}?").format(scope))
	if scope == "Region":
		return {"scope": "Region"}, _("Our region")
	if scope == "Facility Type":
		types = [t for t in (opts.get("facility_types") or []) if t in FACILITY_TYPES]
		if not types:
			frappe.throw(_("Choose at least one type of facility."))
		return {"scope": "Facility Type", "facility_types": types}, ", ".join(types)
	if scope == "Facilities":
		on_rfq = {r.supplier for r in doc.suppliers}
		chosen = [s for s in (opts.get("suppliers") or []) if s in on_rfq]
		ids = [f for s in chosen if (f := frappe.db.get_value("Supplier", s, "rx_pharmily_facility_id"))]
		if not ids:
			frappe.throw(_("Choose at least one supplier that is on RxPharmily."))
		return {"scope": "Facilities", "facility_ids": ids}, _("Invited: {0}").format(", ".join(chosen))
	return {"scope": "All"}, _("All facilities")


@frappe.whitelist()
def send(name: str, options: str | dict) -> dict:
	"""Publish the RFQ on RxPharmily. options: {deadline, delivery_date, scope, facility_types?,
	suppliers?, min_shelf_life_months?, strict_min_shelf_life?, lines: [{row, product_id?,
	allow_alternatives?, request_formulary?}]}."""
	_check()
	opts = frappe.parse_json(options) or {}
	frappe.db.get_value(RFQ, name, "name", for_update=True)  # one send at a time
	doc = _get(name)
	if _is_live(doc):
		frappe.throw(_("Already on RxPharmily as {0}.").format(doc.rx_pharmily_rxrfq_code))

	deadline = get_datetime(opts.get("deadline")) if opts.get("deadline") else None
	delivery = getdate(opts.get("delivery_date")) if opts.get("delivery_date") else None
	if not deadline or deadline <= now_datetime():
		frappe.throw(_("The deadline must be in the future."))
	if not delivery or delivery <= getdate(deadline):
		frappe.throw(_("The delivery date must come after the deadline."))
	vis, vis_words = _visibility(opts, doc)

	rows = {r.name: r for r in doc.items}
	chosen = {}
	for line in opts.get("lines") or []:
		if line.get("row") not in rows:
			frappe.throw(_("Line {0} isn't on this Request for Quotation.").format(line.get("row")))
		chosen[line["row"]] = line
	items, formulary = [], []
	for row_name, r in rows.items():
		line = chosen.get(row_name) or {}
		if line.get("product_id"):
			items.append(
				{
					"product_id": line["product_id"],
					"quantity": flt(r.qty),
					"uom": r.uom,
					"allow_alternatives": bool(cint(line.get("allow_alternatives"))),
					"comment": _text(r.description, 500) if r.description and _text(r.description, 500) != r.item_name else None,
				}
			)
		elif cint(line.get("request_formulary", 1)):
			formulary.append(
				{"key": row_name, "product_name": r.item_name or r.item_code, "default_unit": r.uom, "notes": f"Item {r.item_code}"}
			)
	if not items and not formulary:
		frappe.throw(_("Choose a product for at least one line, or ask for the missing ones to be added."))

	who = get_fullname(frappe.session.user)
	asked = {}
	if formulary:
		got = client.rpc("erp_request_formulary", {"p_request": {"source_ref": doc.name, "via_user": who, "lines": formulary}}) or []
		asked = {str(g.get("key")): g.get("id") for g in got}

	published = None
	if items:
		from erpnext import get_company_currency

		published = client.rpc(
			"erp_create_rfq",
			{
				"p_rfq": {
					"source_ref": doc.name,
					"description": (doc.get("title") or doc.get("subject") or "").strip()[:200] or _("Request for Quotation {0}").format(doc.name),
					"comment": _text(doc.get("message_for_supplier")),
					"via_user": who,
					"terms": _text(doc.get("terms")),
					"incoterms": doc.get("incoterm") or "",
					"currency": get_company_currency(doc.company),
					"deadline": _utc_iso(deadline),
					"delivery_date": _utc_iso(f"{delivery} 17:00:00"),
					"min_shelf_life_months": max(0, cint(opts.get("min_shelf_life_months"))),
					"strict_min_shelf_life": bool(cint(opts.get("strict_min_shelf_life"))),
					"visibility": vis,
					"items": items,
				}
			},
		)

	line_ids = _line_ids(published, items) if published else []
	sent_rows = [r for r in rows if (chosen.get(r) or {}).get("product_id")]  # the order items were built in
	for row_name, r in rows.items():
		line = chosen.get(row_name) or {}
		if line.get("product_id") and published:
			i = sent_rows.index(row_name)
			values = {"rx_pharmily_product_id": line["product_id"], "rx_pharmily_line_status": LINE_SENT, "rx_pharmily_formulary_id": None,
				"rx_pharmily_rfq_item_id": line_ids[i] if i < len(line_ids) else None}
		elif asked.get(row_name):
			values = {"rx_pharmily_product_id": None, "rx_pharmily_line_status": LINE_FORMULARY, "rx_pharmily_formulary_id": asked[row_name],
				"rx_pharmily_rfq_item_id": None}
		else:
			values = {"rx_pharmily_product_id": None, "rx_pharmily_line_status": LINE_NOT_SENT, "rx_pharmily_formulary_id": None,
				"rx_pharmily_rfq_item_id": None}
		frappe.db.set_value(RFQ_ITEM, row_name, values, update_modified=False)

	if published:
		doc.db_set(
			{
				"rx_pharmily_rxrfq_id": published.get("id"),
				"rx_pharmily_rxrfq_code": published.get("code"),
				"rx_pharmily_rxrfq_status": "Published",
				"rx_pharmily_deadline": deadline,
				"rx_pharmily_visibility": vis_words,
				"rx_pharmily_min_shelf_life": max(0, cint(opts.get("min_shelf_life_months"))),
				"rx_pharmily_last_checked": now_datetime(),
			}
		)
		_remember({line["product_id"]: rows[r].item_code for r, line in chosen.items() if line.get("product_id")})

	sent = len(items) if published else 0
	note = []
	if published:
		note.append(_("Published on RxPharmily as {0} ({1} of {2} lines).").format(published.get("code"), sent, len(rows)))
	if asked:
		note.append(_("Asked RxPharmily to add {0} product(s) to its catalogue.").format(len(asked)))
	doc.add_comment("Info", " ".join(note))
	return {
		"code": published.get("code") if published else None,
		"existing": bool(published and published.get("existing")),
		"sent": sent,
		"formulary": len(asked),
		"not_sent": len(rows) - sent - len(asked),
	}


def _line_ids(published: dict, items: list[dict]) -> list[str | None]:
	"""Which RxRFQ line each sent line became: item_ids come back in the order sent. A retry
	that found the RxRFQ already made gets its items instead, matched by product and quantity."""
	if published.get("item_ids"):
		return list(published["item_ids"])
	left = list(published.get("items") or [])
	out = []
	for it in items:
		hit = next((x for x in left if x.get("product_id") == it["product_id"] and flt(x.get("quantity")) == flt(it["quantity"])), None) or next(
			(x for x in left if x.get("product_id") == it["product_id"]), None
		)
		if hit:
			left.remove(hit)
		out.append(hit.get("id") if hit else None)
	return out


def _remember(choices: dict[str, str]) -> None:
	"""The products chosen, so the same items match them first next time (on RxPharmily, where
	quoting remembers its choices too). Not worth failing a send over."""
	if not choices:
		return
	try:
		client.rpc(
			"record_quote_choices",
			{"p_facility_id": client.settings().facility_id, "p_choices": [{"product_id": p, "item_key": i} for p, i in choices.items()]},
		)
	except client.RxPharmilyError:
		client.handled()
