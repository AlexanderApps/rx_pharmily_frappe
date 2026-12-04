"""MediScope on for sites that already have RxPharmily Settings (a new field's default
isn't applied to an existing single)."""

import frappe


def execute():
	saved = frappe.db.sql(
		"select 1 from `tabSingles` where doctype = 'RxPharmily Settings' and field = 'mediscope_enabled'"
	)
	if not saved:
		frappe.db.set_single_value("RxPharmily Settings", "mediscope_enabled", 1)
