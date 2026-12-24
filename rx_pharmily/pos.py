"""RxPharmily on the POS Next screen: what the sidebar button's panel may show.

The panel (public/js/rxpharmily_pos.js, loaded through rx_setup's rx_pos_include_js and
its POS Screen switch) uses the same calls as the desk: rx_pharmily.mediscope (answer),
rx_pharmily.mediscope_ask (ask, answers) and rx_pharmily.rfqs (open RxRFQs).
"""

from __future__ import annotations

import frappe
from frappe.utils import cint

from rx_pharmily import client, config, mediscope, mediscope_ask


@frappe.whitelist()
def state() -> dict:
	"""Connected? Which tabs this person gets, and the counts on them."""
	s = client.settings()
	if not config.switched_on():  # switched off in Rx Setup: nothing anywhere
		return {"connected": s.status == "Connected", "facility": s.get("facility_name"), "answer": False, "ask": False, "rfqs": False, "show": False, "fillable": 0, "answered": 0, "off": True}
	connected = s.status == "Connected"
	on = connected and bool(cint(s.get("mediscope_enabled")))
	out = {
		"connected": connected,
		"facility": s.get("facility_name"),
		"answer": on and mediscope.can_respond(),
		"ask": on and mediscope_ask.can_ask(),
		"rfqs": connected and bool(frappe.has_permission("Quotation", "create")),
	}
	out["show"] = out["answer"] or out["ask"] or out["rfqs"]
	out["fillable"] = cint(frappe.cache.get_value(mediscope.BADGE_KEY)) if out["answer"] else 0
	out["answered"] = (
		frappe.db.count(mediscope_ask.ASK, {"status": ("in", mediscope_ask.OPEN), "response_count": (">", 0)})
		if out["ask"] and frappe.db.table_exists(mediscope_ask.ASK)
		else 0
	)
	return out
