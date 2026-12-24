"""Custom fields this app adds."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SHARE = "rx_share_rxpharmily"


def after_install():
	ensure_fields()


def after_migrate():
	ensure_fields()


def _hidden(fieldname, label, insert_after, copy=False):
	return {
		"fieldname": fieldname,
		"fieldtype": "Data",
		"label": label,
		"insert_after": insert_after,
		"hidden": 1,
		"read_only": 1,
		"no_copy": 0 if copy else 1,
		"module": "RxPharmily",
	}


def ensure_fields():
	# The RFQ link survives Amend (an amended Quotation is sent again, replacing the quote).
	rfq = {
		"fieldname": "rx_pharmily_rfq",
		"fieldtype": "Data",
		"label": "RxRFQ",
		"read_only": 1,
		"no_copy": 0,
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
				_hidden("rx_pharmily_rfq_id", "RxRFQ ID", "rx_pharmily_rfq", copy=True),
				{
					"fieldname": "rx_pharmily_delivery_date",
					"fieldtype": "Date",
					"label": "Delivery Date (RxPharmily)",
					"insert_after": "rx_pharmily_rfq_id",
					"depends_on": "rx_pharmily_rfq",
					"allow_on_submit": 1,
					"description": "When you can deliver, sent with the quote",
					"module": "RxPharmily",
				},
				{
					**_hidden("rx_pharmily_sent_on", "Sent to RxPharmily", "rx_pharmily_delivery_date"),
					"fieldtype": "Datetime",
					"hidden": 0,
					"depends_on": "rx_pharmily_sent_on",
					"allow_on_submit": 1,
				},
				{
					**_hidden("rx_pharmily_response_id", "RxPharmily Response", "rx_pharmily_sent_on"),
					"allow_on_submit": 1,
				},
			],
			"Sales Order": [
				{**rfq, "insert_after": "po_no"},
				_hidden("rx_pharmily_rfq_id", "RxRFQ ID", "rx_pharmily_rfq"),
			],
			"Quotation Item": [
				_hidden("rx_pharmily_rfq_item_id", "RxRFQ Line", "item_code", copy=True),
				_hidden("rx_pharmily_product_id", "RxPharmily Product", "rx_pharmily_rfq_item_id", copy=True),
				_hidden("rx_pharmily_rfq_uom", "RxRFQ Unit", "rx_pharmily_product_id", copy=True),
			],
			"Sales Order Item": [
				_hidden("rx_pharmily_rfq_item_id", "RxRFQ Line", "item_code"),
				_hidden("rx_pharmily_product_id", "RxPharmily Product", "rx_pharmily_rfq_item_id"),
				_hidden("rx_pharmily_rfq_uom", "RxRFQ Unit", "rx_pharmily_product_id"),
			],
		},
		update=True,
	)
	for dt in ("Item", "Customer", "Quotation", "Sales Order", "Quotation Item", "Sales Order Item"):
		frappe.clear_cache(doctype=dt)
	apply_switch()


# what each field is while RxPharmily is switched off in Rx Setup (as made above when on)
OFF = {
	("Item", SHARE): {"hidden": 1},
	("Customer", "rx_pharmily_facility_id"): {"hidden": 1},
	("Quotation", "rx_pharmily_rfq"): {"in_standard_filter": 0},
	("Sales Order", "rx_pharmily_rfq"): {"in_standard_filter": 0},
}
ON = {
	("Item", SHARE): {"hidden": 0},
	("Customer", "rx_pharmily_facility_id"): {"hidden": 0},
	("Quotation", "rx_pharmily_rfq"): {"in_standard_filter": 1},
	("Sales Order", "rx_pharmily_rfq"): {"in_standard_filter": 1},
}


def apply_switch() -> None:
	"""The fields this app shows on the desk follow Rx Setup's switch: off, they're hidden
	and out of the list filters (their values are kept); on, back as they were."""
	from rx_pharmily.config import switched_on

	want = ON if switched_on() else OFF
	for (dt, fieldname), values in want.items():
		name = frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": fieldname})
		if not name:
			continue
		if any(int(frappe.db.get_value("Custom Field", name, k) or 0) != v for k, v in values.items()):
			frappe.db.set_value("Custom Field", name, dict(values))  # a copy: set_value adds "modified" to it
			frappe.clear_cache(doctype=dt)


def on_settings_saved(doc, method=None) -> None:
	"""doc_events: Rx Setup Settings on_update (the Features switch may have changed)."""
	apply_switch()
