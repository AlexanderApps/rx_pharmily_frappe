"""RxPharmily Settings in RxPharm Plus (rx_ui's Settings): which sections it may show and save,
and the connection as a line of status. Connecting, reconnecting and disconnecting stay on the
desk (the emailed code, the token); so does everything not listed here. The token and the
facility id never leave this app."""

from __future__ import annotations

import frappe
from frappe.utils import format_datetime

SETTINGS = "RxPharmily Settings"
DESK = "/app/rxpharmily-settings"
# shown and saved in RxPharm Plus, once connected (the desk form shows them only then too)
SECTIONS = ("sb_prices", "sb_mediscope", "sb_rxrfq_send")


def connection() -> dict:
	"""Status, who it's connected as, and the last price share: no token, no facility id."""
	s = frappe.get_cached_doc(SETTINGS)
	return {
		"status": s.status or "Not connected",
		"connected": s.status == "Connected",
		"email": s.connection_email,
		"facility": s.facility_name,
		"linked_on": format_datetime(s.linked_on, "d MMM yyyy") if s.linked_on else None,
		"last_sync": format_datetime(s.last_sync, "d MMM yyyy, HH:mm") if s.last_sync else None,
		"last_result": s.last_result,
		"last_error": s.last_error,
	}
