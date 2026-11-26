"""RxPharmily Settings buttons: Link, Sync Prices Now, Unlink."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from rx_pharmily import client, sync


def _admin():
	frappe.only_for("System Manager")


@frappe.whitelist(methods=["POST"])
def link(email: str, password: str) -> dict:
	"""Sign in once as the connector, keep only the refresh token, learn the facility."""
	_admin()
	tokens = client.sign_in(email.strip(), password)
	facility = client.rpc("my_connector_facility", token=tokens["access_token"]) or []
	if not facility:
		frappe.throw(
			_(
				"{0} isn't a facility connector on RxPharmily. Ask a RxPharmily admin to link it to your facility."
			).format(email)
		)
	client.save_session(tokens)
	client.set_values(
		{
			"status": "Linked",
			"connector_email": email.strip(),
			"facility_id": facility[0]["facility_id"],
			"facility_name": facility[0]["facility_name"],
			"linked_on": now_datetime(),
			"last_error": None,
		},
	)
	return {"facility_name": facility[0]["facility_name"]}


@frappe.whitelist(methods=["POST"])
def sync_now() -> str:
	_admin()
	if not client.settings().price_list:
		frappe.throw(_("Choose the price list to share first."))
	return sync.full_sync() or _("Nothing sent: check that prices are shared and RxPharmily is linked.")


@frappe.whitelist(methods=["POST"])
def unlink() -> None:
	_admin()
	try:
		sync.stop_sharing()
	except Exception:  # noqa: BLE001 - unlinking must still work when RxPharmily is unreachable
		frappe.log_error(title="RxPharmily: switching prices off on unlink failed")
	frappe.cache.delete_value(client.CACHE_KEY)
	client.store_refresh_token(None)
	client.set_values({"status": "Not linked", "facility_id": None, "facility_name": None, "linked_on": None})
