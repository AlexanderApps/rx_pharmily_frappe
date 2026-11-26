"""Custom fields this app adds."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SHARE = "rx_share_rxpharmily"


def after_install():
	ensure_fields()


def after_migrate():
	ensure_fields()


def ensure_fields():
	create_custom_fields(
		{
			"Item": [
				{
					"fieldname": SHARE,
					"fieldtype": "Check",
					"label": "Share with RxPharmily",
					"default": "1",
					"insert_after": "is_sales_item",
					"depends_on": "eval:doc.is_sales_item",
					"description": "Its selling price goes to RxPharmily for quoting RxRFQs. Only your facility sees it.",
					"module": "RxPharmily",
				}
			]
		},
		update=True,
	)
	frappe.clear_cache(doctype="Item")
