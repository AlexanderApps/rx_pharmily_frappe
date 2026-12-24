"""Ask on MediScope from ERPNext: "does anyone have this?" to the other facilities.

A request is published on RxPharmily (erp_create_mediscope) and kept here as an
RxPharmily MediScope Request, linked to what it came from (an Rx Ping, a Customer
Request) when there is one. Every hour (and on Refresh) the answers are fetched
(erp_my_mediscope); new ones notify whoever asked and are noted on the source document.
Fulfilled (with the answer chosen), Close and Cancel go back to RxPharmily
(erp_mediscope_action).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, get_fullname, now_datetime

from rx_pharmily import client, config

ASK = "RxPharmily MediScope Request"
DEFAULT_ROLES = ("Sales User", "Stock User", "Stock Manager", "Purchase User", "Purchase Manager")
OPEN = ("Published", "Expired")
STATUS = {
	"published": "Published",
	"fulfilled": "Fulfilled",
	"closed": "Closed",
	"cancelled": "Cancelled",
	"expired": "Expired",
	"draft": "Published",
}


# ---- who ---------------------------------------------------------------------------------


def asker_roles() -> set[str]:
	return {r.role for r in client.settings().get("mediscope_ask_roles") or []} or set(DEFAULT_ROLES)


def _roles(user: str) -> set[str]:
	roles = frappe.get_roles(user)
	try:  # a role variant (e.g. the Dispenser's Sales Dispenser) counts as its base role
		from rx_setup.role_variants import with_bases
	except ImportError:
		return set(roles)
	return with_bases(roles)


def can_ask(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(_roles(user) & (asker_roles() | {"System Manager"}))


def show_tile(user: str | None = None) -> bool:
	s = client.settings()
	return config.switched_on() and s.status == "Connected" and bool(cint(s.get("mediscope_enabled"))) and can_ask(user)


def _check() -> None:
	if not config.switched_on():
		frappe.throw(_(config.OFF))
	if not can_ask():
		frappe.throw(_("You can't ask on MediScope (RxPharmily Settings → MediScope)."), frappe.PermissionError)
	s = client.settings()
	if s.status != "Connected":
		frappe.throw(_("Connect to RxPharmily first (RxPharmily Settings)."))
	if not cint(s.get("mediscope_enabled")):
		frappe.throw(_("MediScope is switched off (RxPharmily Settings → MediScope)."))


# ---- asking ------------------------------------------------------------------------------


@frappe.whitelist()
def defaults(source_doctype: str | None = None, source_name: str | None = None) -> dict:
	"""What the Ask dialog starts with, from a Ping or a Customer Request (its pending lines)."""
	_check()
	out = {"lines": [], "branch": None, "open": []}
	if source_doctype and source_name:
		doc = frappe.get_doc(source_doctype, source_name)
		doc.check_permission("read")
		out["branch"] = doc.get("branch")
		if source_doctype == "Rx Ping":
			out["lines"] = [{"product": doc.product, "item": doc.item, "qty": flt(doc.qty) or None}]
		elif source_doctype == "Rx Customer Request":
			out["lines"] = [
				{"product": r.product, "item": r.item, "qty": flt(r.qty) - flt(r.fulfilled_qty)}
				for r in doc.items
				if r.get("line_status") in (None, "", "Pending", "Partly")
			]
		out["open"] = asks_for(source_doctype, source_name)
	out["deadline"] = str(add_days(now_datetime(), 3))[:19]
	return out


def asks_for(source_doctype: str, source_name: str) -> list[dict]:
	return frappe.get_all(
		ASK,
		{"source_doctype": source_doctype, "source_name": source_name},
		["name", "code", "product", "status", "response_count"],
		order_by="creation desc",
	)


@frappe.whitelist()
def for_source(source_doctype: str, source_name: str) -> list[dict]:
	"""The form button: asks already made from this document."""
	if not frappe.db.table_exists(ASK) or not frappe.has_permission(ASK, "read"):
		return []
	return asks_for(source_doctype, source_name)


PHOTO_MAX = 5 * 1024 * 1024  # bytes, after the form has shrunk it
PHOTO_TYPES = {"image/jpeg": ("jpg", b"\xff\xd8\xff"), "image/png": ("png", b"\x89PNG"), "image/webp": ("webp", b"RIFF")}


def _photo(data_url: str) -> tuple[bytes, str, str]:
	"""A data URL from the form → (bytes, extension, content type); only JPEG, PNG or WebP."""
	import base64
	import re

	m = re.match(r"^data:(image/[a-z]+);base64,(.+)$", (data_url or "").strip(), re.S)
	if not m or m.group(1) not in PHOTO_TYPES:
		frappe.throw(_("The photo must be a JPEG, PNG or WebP image."))
	try:
		data = base64.b64decode(m.group(2), validate=True)
	except ValueError:
		frappe.throw(_("The photo couldn't be read. Pick it again."))
	ext, magic = PHOTO_TYPES[m.group(1)]
	if not data.startswith(magic):
		frappe.throw(_("The photo must be a JPEG, PNG or WebP image."))
	if len(data) > PHOTO_MAX:
		frappe.throw(_("The photo is too big (at most 5 MB)."))
	return data, ext, m.group(1)


@frappe.whitelist()
def ask(
	product: str,
	comment: str | None = None,
	deadline: str | None = None,
	visibility: str = "All",
	item: str | None = None,
	source_doctype: str | None = None,
	source_name: str | None = None,
	branch: str | None = None,
	pos_profile: str | None = None,
	image: str | None = None,
) -> str:
	"""Publish the request on RxPharmily, then keep it here. Returns its name.
	image: a photo as a data URL (the form shrinks it first), uploaded as the app does."""
	_check()
	if pos_profile and not branch:  # asked from the POS: the till's branch
		try:
			from rx_stock.pings import branch_of_till

			branch = branch_of_till(pos_profile)
		except ImportError:
			pass
	product = (product or "").strip()
	if not product:
		frappe.throw(_("Say what you're looking for."))
	if visibility not in ("All", "Region"):
		frappe.throw(_("Ask All or Region."))
	if deadline and get_datetime(deadline) <= now_datetime():
		frappe.throw(_("The deadline must be in the future."))
	if source_doctype and source_name:
		frappe.get_doc(source_doctype, source_name).check_permission("read")
	photo = _photo(image) if image else None  # checked before anything is sent
	image_url, path = client.upload_image("mediscope", f"erp-{frappe.utils.random_string(6)}.{photo[1]}", photo[0], photo[2]) if photo else (None, None)
	try:
		got = client.rpc(
			"erp_create_mediscope",
			{
				"p_request": {
					"product": product,
					"comment": (comment or "").strip(),
					"deadline": _utc_iso(deadline) if deadline else None,
					"visibility": visibility,
					"via_user": get_fullname(frappe.session.user),
					"image_url": image_url,
				}
			},
		) or {}
	except Exception:
		if path:
			client.delete_image(path)
		raise
	if not got.get("id"):
		if path:
			client.delete_image(path)
		frappe.throw(_("RxPharmily didn't take the request. Try again."))
	doc = frappe.get_doc(
		{
			"doctype": ASK,
			"product": product,
			"item": item or None,
			"comment": comment,
			"visibility": visibility,
			"deadline": _local(got.get("deadline")),
			"status": "Published",
			"code": got.get("code"),
			"request_id": got["id"],
			"image_url": image_url,
			"asked_by": frappe.session.user,
			"branch": branch,
			"source_doctype": source_doctype or None,
			"source_name": source_name or None,
			"last_checked": now_datetime(),
		}
	).insert(ignore_permissions=True)
	_note(doc, _("Asked on MediScope: {0} ({1}).").format(product, doc.code))
	return doc.name


# ---- answers -----------------------------------------------------------------------------


def _utc_iso(value) -> str:
	"""A site-time datetime as ISO with the site's offset, for RxPharmily."""
	from zoneinfo import ZoneInfo

	from frappe.utils import get_system_timezone

	return get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone())).isoformat()


def _local(value):
	"""RxPharmily's ISO time (UTC) as a naive site-time datetime."""
	if not value:
		return None
	from frappe.utils import convert_utc_to_system_timezone

	return convert_utc_to_system_timezone(get_datetime(value)).replace(tzinfo=None)


def _note(doc, text: str) -> None:
	if doc.source_doctype and doc.source_name and frappe.db.exists(doc.source_doctype, doc.source_name):
		frappe.get_doc(doc.source_doctype, doc.source_name).add_comment("Info", text)


def _notify(doc, text: str) -> None:
	if not doc.asked_by or doc.asked_by in ("Administrator", "Guest"):
		return
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": doc.asked_by,
			"type": "Alert",
			"document_type": ASK,
			"document_name": doc.name,
			"subject": text,
		}
	).insert(ignore_permissions=True)


def apply(doc, row: dict) -> list[str]:
	"""Bring one request up to date with RxPharmily's copy; returns the new answers' facilities."""
	status = "Removed" if row.get("is_removed") else STATUS.get(row.get("status"), doc.status)
	have = {r.response_id for r in doc.responses}
	new = []
	chosen = row.get("fulfilled_response_id")
	for x in row.get("responses") or []:
		f = x.get("facility") or {}
		values = {
			"facility": f.get("name"),
			"region": f.get("region"),
			"phone": f.get("phone"),
			"address": f.get("address"),
			"availability": (x.get("availability") or "full").title(),
			"facility_where_available": x.get("facility_where_available"),
			"cost": flt(x.get("cost")),
			"currency": x.get("currency") if frappe.db.exists("Currency", x.get("currency")) else None,
			"comment": x.get("comment"),
			"received_on": _local(x.get("created_at")),
			"chosen": int(x["id"] == chosen),
		}
		existing = next((r for r in doc.responses if r.response_id == x["id"]), None)
		if existing:
			existing.update(values)
		else:
			doc.append("responses", {"response_id": x["id"], **values})
			new.append(f"{f.get('name')}: {(x.get('availability') or 'full').title()}, {x.get('facility_where_available')}")
	gone = have - {x["id"] for x in row.get("responses") or []}
	if gone:
		doc.responses = [r for r in doc.responses if r.response_id not in gone]
	doc.status = status
	doc.response_count = len(doc.responses)
	doc.deadline = _local(row.get("deadline")) or doc.deadline
	doc.chosen_response = chosen
	doc.chosen_facility = next((r.facility for r in doc.responses if r.response_id == chosen), None) if chosen else None
	doc.last_checked = now_datetime()
	doc.save(ignore_permissions=True)
	if new:
		text = _("MediScope {0} ({1}): {2}").format(doc.code, doc.product, "; ".join(new))
		_notify(doc, text)
		_note(doc, text)
	return new


def sync(names: list[str] | None = None) -> int:
	"""Fetch the answers for these requests (default: every open one). Returns how many new."""
	names = names if names is not None else frappe.get_all(ASK, {"status": ("in", OPEN)}, pluck="name")
	if not names:
		return 0
	docs = {d.request_id: d for d in (frappe.get_doc(ASK, n) for n in names)}
	rows = client.rpc("erp_my_mediscope", {"p_ids": list(docs)}) or []
	n = 0
	for row in rows:
		if row["id"] in docs:
			n += len(apply(docs[row["id"]], row))
	return n


@frappe.whitelist()
def mine(limit: int = 40) -> list[dict]:
	"""Your requests, open ones first, each with its answers and what it was asked from (the
	POS panel, RxPharm Plus)."""
	_check()
	rows = frappe.get_all(
		ASK,
		fields=["name", "product", "code", "status", "deadline", "response_count", "comment", "branch", "asked_by", "creation", "chosen_response", "image_url", "source_doctype", "source_name", "visibility"],
		order_by="creation desc",
		limit=cint(limit) or 40,
	)
	rows.sort(key=lambda x: x.status not in OPEN)  # open ones first, newest first within
	answers = {}
	for r in frappe.get_all(
		"RxPharmily MediScope Offer",
		{"parenttype": ASK, "parent": ("in", [x.name for x in rows] or [""])},
		["parent", "response_id", "facility", "region", "phone", "address", "availability", "facility_where_available", "cost", "currency", "comment", "received_on", "chosen"],
		order_by="idx asc",
	):
		answers.setdefault(r.parent, []).append(r)
	for x in rows:
		x["answers"] = answers.get(x.name, [])
		x["asked_by_name"] = get_fullname(x.asked_by) if x.asked_by else None
	return rows


@frappe.whitelist()
def refresh(name: str) -> int:
	_check()
	frappe.get_doc(ASK, name).check_permission("read")
	return sync([name])


def poll() -> None:
	"""scheduler (hourly): new answers to the open requests."""
	s = client.settings()
	if not config.switched_on() or s.status != "Connected" or not cint(s.get("mediscope_enabled")):
		return
	try:
		sync()
	except client.Offline:
		return  # no internet or RxPharmily down: try again next hour
	except Exception:  # noqa: BLE001 -- anything else: logged, try again next hour
		frappe.log_error(title="RxPharmily MediScope: fetching answers")


@frappe.whitelist()
def act(name: str, action: str, response_id: str | None = None) -> str:
	"""Fulfilled (with the answer chosen), Close or Cancel, on RxPharmily too."""
	_check()
	doc = frappe.get_doc(ASK, name)
	doc.check_permission("read")
	if action not in ("fulfil", "close", "cancel"):
		frappe.throw(_("Unknown action."))
	if doc.status not in OPEN:
		frappe.throw(_("This request is already {0}.").format(_(doc.status)))
	if action == "fulfil" and response_id not in {r.response_id for r in doc.responses}:
		frappe.throw(_("Pick one of the answers."))
	client.rpc("erp_mediscope_action", {"p_request_id": doc.request_id, "p_action": action, "p_response_id": response_id})
	sync([name])
	doc.reload()
	label = {"fulfil": _("fulfilled by {0}").format(doc.chosen_facility), "close": _("closed"), "cancel": _("cancelled")}[action]
	_note(doc, _("MediScope {0} {1}.").format(doc.code, label))
	return doc.status


# ---- Rx Home -----------------------------------------------------------------------------


def boot_session(bootinfo) -> None:
	"""The desk's RxPharmily buttons show only when it's switched on (Rx Setup), and the
	MediScope ones on Pings and Customer Requests only when it's connected too."""
	try:
		bootinfo.rx_pharmily_on = config.switched_on()
		bootinfo.rx_pharmily_mediscope = bootinfo.rx_pharmily_on and show_tile()
	except Exception:  # noqa: BLE001 -- never break the desk over this
		bootinfo.rx_pharmily_on = bootinfo.rx_pharmily_mediscope = False


def badge(user: str | None = None) -> dict | None:
	"""Your open requests that have answers to look at."""
	if not frappe.db.table_exists(ASK):
		return None
	n = frappe.db.count(ASK, {"status": ("in", OPEN), "response_count": (">", 0)})
	return {"count": n, "tone": "green", "title": _("{0} request(s) with answers").format(n)} if n else None


# ---- Rx Home dashboard (rx_setup's rx_home_widgets hook) ---------------------------------
WIDGETS = [
	{
		"key": "mediscope",
		"order": 10,
		"label": "MediScope",
		"section": "Network",
		"kind": "number",
		"period": False,
		"method": "rx_pharmily.mediscope_ask.widget",
		"scopes": ("all",),
		"roles": {"all": ["Stock User", "Stock Manager", "Sales User", "Purchase User", "Purchase Manager", "System Manager"]},
		"check": "rx_pharmily.mediscope_ask.show_widget",
		"open": {"kind": "route", "target": "mediscope"},
	},
]


def show_widget() -> bool:
	from rx_pharmily import mediscope

	s = client.settings()
	return config.switched_on() and s.status == "Connected" and bool(cint(s.get("mediscope_enabled"))) and (mediscope.can_respond() or can_ask())


def widget(ctx) -> dict:
	"""Requests from other facilities you can fill (as of the last hourly look), and your own
	open requests with answers waiting."""
	from rx_pharmily import mediscope

	fill = cint(frappe.cache.get_value(mediscope.BADGE_KEY)) if mediscope.can_respond() else 0
	asks = frappe.get_all(ASK, {"status": ("in", OPEN)}, ["response_count"]) if frappe.db.table_exists(ASK) else []
	answered = sum(1 for a in asks if a.response_count)
	return {
		"value": fill,
		"format": "int",
		"unit": "you can fill",
		"sub": [f"{len(asks)} of yours open, {answered} with answers"],
		"tone": "orange" if answered else None,
	}


def widgets() -> list[dict]:
	return WIDGETS
