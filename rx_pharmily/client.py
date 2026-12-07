"""RxPharmily (Supabase) over HTTPS, as the facility's connector account.

Only the refresh token is stored (encrypted, RxPharmily Settings). Each call
gets a short-lived access token from it; Supabase rotates the refresh token
on every refresh, so the new one is saved straight away. A rejected refresh
token means the connection is gone: the settings ask to connect again.
"""

from __future__ import annotations

import base64
import json
import re
import time

import frappe
import requests
from frappe import _

from rx_pharmily import config

SETTINGS = "RxPharmily Settings"
TIMEOUT = 30
CACHE_KEY = "rx_pharmily:access_token"


class RxPharmilyError(frappe.ValidationError, RuntimeError):
	"""RxPharmily said no (its reason is the message), or couldn't be reached."""


class NotLinked(RxPharmilyError):
	"""No connector linked, or RxPharmily refused the stored sign-in."""


class Offline(RxPharmilyError):
	"""No internet, RxPharmily down or too slow: nothing to fix here, try again later."""


OFFLINE = "Can't reach RxPharmily right now. Check the internet connection and try again."
BUSY = "RxPharmily isn't responding properly right now (HTTP {0}). Try again in a few minutes."


def _fail(message: str, exc=RxPharmilyError):
	"""A message for the person, not a traceback: shown in a dialog on the desk, as the
	error text on the POS, and kept short in background-job logs."""
	frappe.throw(message, exc, title=_("RxPharmily"))


def handled() -> None:
	"""The caller dealt with the failure: drop the message _fail queued for the person."""
	if frappe.local.message_log:
		frappe.local.message_log.pop()


def _post(url: str, **kwargs) -> requests.Response:
	"""requests.post, with the network's failures turned into Offline."""
	try:
		r = requests.post(url, timeout=TIMEOUT, **kwargs)
	except (requests.ConnectionError, requests.Timeout):
		_fail(_(OFFLINE), Offline)
	except requests.RequestException as e:
		_fail(_("Couldn't talk to RxPharmily: {0}").format(type(e).__name__), Offline)
	if r.status_code >= 500 or r.status_code in (408, 429):
		_fail(_(BUSY).format(r.status_code), Offline)
	return r


def settings():
	return frappe.get_cached_doc(SETTINGS)


def _base(s=None) -> tuple[str, dict]:
	return config.url(), {"apikey": config.key(), "Content-Type": "application/json"}


def _error(r: requests.Response) -> str:
	try:
		body = r.json()
	except ValueError:
		return f"HTTP {r.status_code}"
	return (
		body.get("message")
		or body.get("msg")
		or body.get("error_description")
		or body.get("error")
		or f"HTTP {r.status_code}"
	)


def send_code(email: str) -> None:
	"""Email a one-time code (Supabase Auth). Creates the account if it's new,
	with the Terms acceptance RxPharmily's sign-up requires. No password."""
	url, headers = _base()
	r = _post(
		f"{url}/auth/v1/otp",
		json={
			"email": email,
			"create_user": True,
			"data": {
				"terms_accepted": True,
				"terms_version": config.TERMS_VERSION,
				"full_name": "ERP connector (pending)",
			},
		},
		headers=headers,
	)
	if r.status_code >= 400:
		_fail(_("RxPharmily couldn't send the code: {0}").format(_error(r)))


def verify_code(email: str, code: str) -> dict:
	"""Exchange the emailed code for a session (access + refresh token)."""
	url, headers = _base()
	r = _post(f"{url}/auth/v1/verify", json={"type": "email", "email": email, "token": code}, headers=headers)
	if r.status_code >= 400:
		_fail(_("That code didn't work: {0}").format(_error(r)))
	return r.json()


def set_values(values: dict) -> None:
	frappe.db.set_single_value(SETTINGS, values)
	frappe.clear_document_cache(SETTINGS, SETTINGS)


def store_refresh_token(token: str | None) -> None:
	"""Encrypted (__Auth), like any Password field; the field itself holds only a mask."""
	from frappe.utils.password import remove_encrypted_password, set_encrypted_password

	if token:
		set_encrypted_password(SETTINGS, SETTINGS, token, "refresh_token")
		set_values({"refresh_token": "*" * 10})
	else:
		remove_encrypted_password(SETTINGS, SETTINGS, "refresh_token")
		set_values({"refresh_token": None})


def save_session(tokens: dict) -> None:
	"""Keep the new refresh token; cache the access token until shortly before it expires."""
	store_refresh_token(tokens["refresh_token"])
	frappe.cache.set_value(
		CACHE_KEY, tokens["access_token"], expires_in_sec=max(60, int(tokens.get("expires_in", 3600)) - 120)
	)


def access_token() -> str:
	token = frappe.cache.get_value(CACHE_KEY)
	if token:
		return token
	s = settings()
	refresh = s.get_password("refresh_token", raise_exception=False) if s.refresh_token else None
	if not refresh:
		_fail(_("RxPharmily isn't connected. Connect in RxPharmily Settings."), NotLinked)
	url, headers = _base()
	r = _post(f"{url}/auth/v1/token?grant_type=refresh_token", json={"refresh_token": refresh}, headers=headers)
	if r.status_code in (400, 401, 403):
		store_refresh_token(None)
		set_values({"status": "Not connected", "request_message": _("The connection was signed out. Connect again.")})
		frappe.db.commit()
		_fail(
			_("RxPharmily signed this connection out ({0}). Connect again in RxPharmily Settings.").format(_error(r)),
			NotLinked,
		)
	if r.status_code >= 400:
		_fail(_("RxPharmily couldn't renew the connection: {0}").format(_error(r)))
	tokens = r.json()
	save_session(tokens)
	return tokens["access_token"]


def rpc(name: str, args: dict | None = None, token: str | None = None):
	"""Call a Postgres function exposed by RxPharmily (PostgREST /rest/v1/rpc)."""
	url, headers = _base()
	headers["Authorization"] = f"Bearer {token or access_token()}"
	r = _post(f"{url}/rest/v1/rpc/{name}", json=args or {}, headers=headers)
	if r.status_code == 401 and not token:
		frappe.cache.delete_value(CACHE_KEY)  # expired early: refresh once and retry
		headers["Authorization"] = f"Bearer {access_token()}"
		r = _post(f"{url}/rest/v1/rpc/{name}", json=args or {}, headers=headers)
	if r.status_code >= 400:
		# RxPharmily's own reason (e.g. "This MediScope request is closed"), for the person
		_fail(_error(r))
	return r.json() if r.content else None


# ---- photos (Supabase Storage) -------------------------------------------------------------
BUCKET = "app-images"  # the app's shared public bucket: <context>/<user id>/<time>-<name>


def _uid(token: str) -> str:
	"""The connector account's user id (the access token's subject)."""
	try:
		part = token.split(".")[1]
		return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["sub"]
	except (IndexError, KeyError, ValueError):
		_fail(_("RxPharmily's sign-in can't be read. Connect again in RxPharmily Settings."), NotLinked)


def upload_image(context: str, filename: str, data: bytes, content_type: str) -> tuple[str, str]:
	"""Upload a photo as the app does (rx_pharmily's app-image-storage). Returns (public URL,
	storage path); only this connection's folder may be written (the bucket's rule)."""
	token = access_token()
	safe = re.sub(r"[^a-zA-Z0-9._-]", "_", filename or "photo.jpg")[-80:]
	path = f"{context}/{_uid(token)}/{int(time.time() * 1000)}-{safe}"
	url, headers = _base()
	headers.update({"Authorization": f"Bearer {token}", "Content-Type": content_type, "x-upsert": "false"})
	r = _post(f"{url}/storage/v1/object/{BUCKET}/{path}", data=data, headers=headers)
	if r.status_code == 401:
		frappe.cache.delete_value(CACHE_KEY)
		headers["Authorization"] = f"Bearer {access_token()}"
		r = _post(f"{url}/storage/v1/object/{BUCKET}/{path}", data=data, headers=headers)
	if r.status_code >= 400:
		_fail(_("RxPharmily didn't take the photo: {0}").format(_error(r)))
	return f"{url}/storage/v1/object/public/{BUCKET}/{path}", path


def delete_image(path: str) -> None:
	"""Best effort: a photo whose request didn't go through."""
	try:
		url, headers = _base()
		headers["Authorization"] = f"Bearer {access_token()}"
		requests.delete(f"{url}/storage/v1/object/{BUCKET}/{path}", headers=headers, timeout=TIMEOUT)
	except Exception:  # noqa: BLE001 -- an orphaned photo is harmless
		pass
