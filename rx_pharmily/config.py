"""Where RxPharmily is. Built in, not shown to users.

The key is the project's PUBLIC (publishable/anon) key: it identifies the
project and grants nothing on its own; row-level security does the rest.
Never the secret/service-role key.

Override per site (e.g. a development project) in site_config.json:
  "rx_pharmily_url", "rx_pharmily_key", "rx_pharmily_terms_url"
"""

import frappe

URL = "https://epidpvrhirfrtomerpuw.supabase.co"
KEY = "sb_publishable_0bs9ASpXTq7yPPSdlD_nyA_lkoX0NLR"
# RxPharmily's Terms of Service version (CURRENT_TERMS_VERSION in the app)
TERMS_VERSION = "1.0"


def url() -> str:
	return (frappe.conf.get("rx_pharmily_url") or URL).rstrip("/")


def key() -> str:
	return frappe.conf.get("rx_pharmily_key") or KEY


def terms_url() -> str | None:
	return frappe.conf.get("rx_pharmily_terms_url")


def switched_on() -> bool:
	"""On in Rx Setup Settings → Features (rx_setup), or always where rx_setup isn't installed.
	Off: no buttons or fields on the desk, nothing on the POS or in RxPharm Plus, no Rx Home
	tiles, no background jobs (prices aren't shared); the connection and records are kept."""
	try:
		from rx_setup.apps import enabled
	except ImportError:
		return True
	try:
		return bool(enabled("rx_pharmily"))
	except Exception:  # noqa: BLE001 -- settings unreadable (install, migrate): on
		return True


OFF = "RxPharmily is switched off (Rx Setup Settings → Features)."
