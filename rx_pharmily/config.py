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
