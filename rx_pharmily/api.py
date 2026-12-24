"""RxPharmily Settings: connect (email code + Terms → request → admin approval),
check the request, sync prices, disconnect."""

import frappe
from frappe import _
from frappe.utils import get_url, now_datetime, validate_email_address

from rx_pharmily import client, config, sync


def _admin():
	frappe.only_for("System Manager")


@frappe.whitelist()
def info() -> dict:
	"""What the Connect dialog shows (never the key)."""
	return {"terms_url": config.terms_url(), "terms_version": config.TERMS_VERSION}


@frappe.whitelist(methods=["POST"])
def send_code(email: str, accept_terms: int | str) -> None:
	"""Step 1: the facility accepts the Terms; RxPharmily emails a 6-digit code."""
	_admin()
	if not frappe.utils.cint(accept_terms):
		frappe.throw(_("Accept RxPharmily's Terms of Service and Privacy Policy first."))
	email = validate_email_address((email or "").strip(), throw=True)
	if client.settings().status == "Connected":
		frappe.throw(_("Already connected. Disconnect first to use another email."))
	client.send_code(email)
	client.set_values({"status": "Code sent", "connection_email": email, "request_message": None})


@frappe.whitelist(methods=["POST"])
def verify_code(code: str) -> dict:
	"""Step 2: the code signs in (proving the email); the connection request goes to RxPharmily."""
	_admin()
	s = client.settings()
	if s.status not in ("Code sent", "Rejected", "Not connected") or not s.connection_email:
		frappe.throw(_("Send a code first."))
	tokens = client.verify_code(s.connection_email, (code or "").strip())
	client.save_session(tokens)
	token = tokens["access_token"]
	status = client.rpc("erp_connection_status", token=token) or {}
	if status.get("status") != "linked":
		client.rpc("request_erp_connection", {"p_erp_site": get_url()}, token=token)
		status = client.rpc("erp_connection_status", token=token) or {}
	return _apply(status)


def _apply(status: dict) -> dict:
	"""Mirror RxPharmily's answer in the settings."""
	st = status.get("status")
	if st == "linked":
		was = client.settings().status
		client.set_values(
			{
				"status": "Connected",
				"facility_id": status.get("facility_id"),
				"facility_name": status.get("facility_name"),
				"linked_on": now_datetime() if was != "Connected" else client.settings().linked_on,
				"request_message": None,
			}
		)
		if was != "Connected":
			frappe.enqueue("rx_pharmily.sync.full_sync", queue="long", enqueue_after_commit=True)
	elif st == "pending":
		client.set_values({"status": "Waiting for approval", "request_message": None})
	elif st == "rejected":
		client.set_values({"status": "Rejected", "request_message": status.get("reason")})
		client.store_refresh_token(None)
	elif st in ("none", "cancelled"):
		client.set_values({"status": "Not connected", "facility_id": None, "facility_name": None})
	return {
		"status": client.settings().status,
		"facility_name": status.get("facility_name"),
		"reason": status.get("reason"),
	}


def check_request() -> None:
	"""Scheduler: while waiting, ask RxPharmily whether an admin decided; when
	connected, notice an unlink done on RxPharmily's side. Not while switched off."""
	if not config.switched_on():
		return
	s = client.settings()
	if s.status not in ("Waiting for approval", "Connected") or not s.refresh_token:
		return
	try:
		status = client.rpc("erp_connection_status") or {}
	except client.NotLinked:
		return
	except Exception:  # noqa: BLE001 - RxPharmily unreachable: try again next run
		return
	if s.status == "Connected" and status.get("status") != "linked":
		sync.forget()
		client.set_values(
			{"status": "Not connected", "request_message": _("RxPharmily removed this connection. Connect again.")}
		)
		return
	_apply(status)


@frappe.whitelist(methods=["POST"])
def refresh_status() -> dict:
	_admin()
	check_request()
	s = client.settings()
	return {"status": s.status}


@frappe.whitelist(methods=["POST"])
def cancel_request() -> None:
	_admin()
	try:
		client.rpc("cancel_erp_connection")
	except client.Offline:
		client.handled()  # no internet: forget it locally regardless
	except Exception:  # noqa: BLE001 - forget it locally regardless
		client.handled()
		frappe.log_error(title="RxPharmily: cancelling the connection request failed")
	sync.forget()
	client.set_values({"status": "Not connected", "request_message": None})


@frappe.whitelist(methods=["POST"])
def sync_now() -> str:
	_admin()
	if not client.settings().price_list:
		frappe.throw(_("Choose the price list to share first."))
	return sync.full_sync() or _("Nothing sent: check that prices are shared and RxPharmily is connected.")


@frappe.whitelist(methods=["POST"])
def disconnect() -> None:
	"""Switch our prices off on RxPharmily and forget the sign-in. RxPharmily's
	admin can remove the connector; connecting again starts a new request."""
	_admin()
	try:
		sync.stop_sharing()
	except client.Offline:
		client.handled()  # disconnecting must work without internet
	except Exception:  # noqa: BLE001 - disconnecting must work when RxPharmily is unreachable
		client.handled()
		frappe.log_error(title="RxPharmily: switching prices off on disconnect failed")
	sync.forget()
	client.set_values({"status": "Not connected", "request_message": None})
