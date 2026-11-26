"""0.2: statuses renamed with the new connect flow (Not linked/Linked/Re-link needed)."""

import frappe

RENAMED = {"Not linked": "Not connected", "Linked": "Connected", "Re-link needed": "Not connected"}


def execute():
	old = frappe.db.get_single_value("RxPharmily Settings", "status")
	if old in RENAMED:
		frappe.db.set_single_value("RxPharmily Settings", "status", RENAMED[old])
