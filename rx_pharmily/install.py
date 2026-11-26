"""Custom fields this app adds."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SHARE = "rx_share_rxpharmily"


def after_install():
	ensure_fields()


def after_migrate():
	ensure_fields()


def _hidden(fieldname, label, insert_after):
	return {
		"fieldname": fieldname,
		"fieldtype": "Data",
		"label": label,
		"insert_after": insert_after,
		"hidden": 1,
		"read_only": 1,
		"no_copy": 1,
		"module": "RxPharmily",
	}


def ensure_fields():
	rfq = {
		"fieldname": "rx_pharmily_rfq",
		"fieldtype": "Data",
		"label": "RxRFQ",
		"read_only": 1,
		"no_copy": 1,
		"in_standard_filter": 1,
		"module": "RxPharmily",
		"description": "Copied from this RxPharmily RFQ",
	}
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
			],
			"Customer": [
				{
					**_hidden("rx_pharmily_facility_id", "RxPharmily Facility", "customer_group"),
					"hidden": 0,
					"search_index": 1,
					"description": "This customer's facility on RxPharmily",
				}
			],
			"Quotation": [
				{**rfq, "insert_after": "order_type"},
				_hidden("rx_pharmily_rfq_id", "RxRFQ ID", "rx_pharmily_rfq"),
			],
			"Sales Order": [
				{**rfq, "insert_after": "po_no"},
				_hidden("rx_pharmily_rfq_id", "RxRFQ ID", "rx_pharmily_rfq"),
			],
			"Quotation Item": [
				_hidden("rx_pharmily_rfq_item_id", "RxRFQ Line", "item_code"),
				_hidden("rx_pharmily_product_id", "RxPharmily Product", "rx_pharmily_rfq_item_id"),
			],
			"Sales Order Item": [
				_hidden("rx_pharmily_rfq_item_id", "RxRFQ Line", "item_code"),
				_hidden("rx_pharmily_product_id", "RxPharmily Product", "rx_pharmily_rfq_item_id"),
			],
		},
		update=True,
	)
	for dt in ("Item", "Customer", "Quotation", "Sales Order", "Quotation Item", "Sales Order Item"):
		frappe.clear_cache(doctype=dt)
