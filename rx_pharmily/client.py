"""RxPharmily (Supabase) over HTTPS, as the facility's connector account.

Only the refresh token is stored (encrypted, RxPharmily Settings). Each call
gets a short-lived access token from it; Supabase rotates the refresh token
on every refresh, so the new one is saved straight away. A rejected refresh
token means the connection is gone: the settings ask to connect again.
"""

from __future__ import annotations

import frappe
import requests
from frappe import _

from rx_pharmily import config

SETTINGS = "RxPharmily Settings"
TIMEOUT = 30
CACHE_KEY = "rx_pharmily:access_token"


class NotLinked(Exception):
	"""No connector linked, or RxPharmily refused the stored sign-in."""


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
	r = requests.post(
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
		timeout=TIMEOUT,
	)
	if r.status_code >= 400:
		frappe.throw(_("RxPharmily couldn't send the code: {0}").format(_error(r)))


def verify_code(email: str, code: str) -> dict:
	"""Exchange the emailed code for a session (access + refresh token)."""
	url, headers = _base()
	r = requests.post(
		f"{url}/auth/v1/verify", json={"type": "email", "email": email, "token": code}, headers=headers, timeout=TIMEOUT
	)
	if r.status_code >= 400:
		frappe.throw(_("That code didn't work: {0}").format(_error(r)))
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
		raise NotLinked(_("RxPharmily isn't linked."))
	url, headers = _base()
	r = requests.post(
		f"{url}/auth/v1/token?grant_type=refresh_token",
		json={"refresh_token": refresh},
		headers=headers,
		timeout=TIMEOUT,
	)
	if r.status_code in (400, 401, 403):
		store_refresh_token(None)
		set_values({"status": "Not connected", "request_message": _("The connection was signed out. Connect again.")})
		frappe.db.commit()
		raise NotLinked(
			_("RxPharmily signed this connection out ({0}). Connect again in RxPharmily Settings.").format(_error(r))
		)
	r.raise_for_status()
	tokens = r.json()
	save_session(tokens)
	return tokens["access_token"]


def rpc(name: str, args: dict | None = None, token: str | None = None):
	"""Call a Postgres function exposed by RxPharmily (PostgREST /rest/v1/rpc)."""
	url, headers = _base()
	headers["Authorization"] = f"Bearer {token or access_token()}"
	r = requests.post(f"{url}/rest/v1/rpc/{name}", json=args or {}, headers=headers, timeout=TIMEOUT)
	if r.status_code == 401 and not token:
		frappe.cache.delete_value(CACHE_KEY)  # expired early: refresh once and retry
		headers["Authorization"] = f"Bearer {access_token()}"
		r = requests.post(f"{url}/rest/v1/rpc/{name}", json=args or {}, headers=headers, timeout=TIMEOUT)
	if r.status_code >= 400:
		raise RuntimeError(f"RxPharmily {name}: {_error(r)}")
	return r.json() if r.content else None
