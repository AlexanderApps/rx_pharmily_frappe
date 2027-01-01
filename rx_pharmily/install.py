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
			# Sending RxRFQs (rfq_send): where an ERPNext RFQ went on RxPharmily. Set after
			# submit, so allow_on_submit; a copy or an amendment starts unsent.
			"Supplier": [
				{
					**_hidden("rx_pharmily_facility_id", "RxPharmily Facility", "supplier_group"),
					"hidden": 0,
					"search_index": 1,
					"description": "This supplier's facility on RxPharmily: it can be invited to your RxRFQs",
				}
			],
			"Request for Quotation": [
				{
					"fieldname": "rx_pharmily_section",
					"fieldtype": "Section Break",
					"label": "RxPharmily",
					"insert_after": "items",
					"collapsible": 1,
					"depends_on": "rx_pharmily_rxrfq_code",
					"module": "RxPharmily",
				},
				{**_hidden("rx_pharmily_rxrfq_code", "RxRFQ", "rx_pharmily_section"), "hidden": 0,
				 "allow_on_submit": 1, "in_standard_filter": 1, "in_list_view": 0},
				{**_hidden("rx_pharmily_rxrfq_status", "RxRFQ Status", "rx_pharmily_rxrfq_code"), "hidden": 0,
				 "allow_on_submit": 1},
				{**_hidden("rx_pharmily_deadline", "Responses By", "rx_pharmily_rxrfq_status"), "fieldtype": "Datetime",
				 "hidden": 0, "allow_on_submit": 1},
				{"fieldname": "rx_pharmily_cb", "fieldtype": "Column Break", "insert_after": "rx_pharmily_deadline",
				 "module": "RxPharmily"},
				{**_hidden("rx_pharmily_visibility", "Visible To", "rx_pharmily_cb"), "hidden": 0, "allow_on_submit": 1},
				{**_hidden("rx_pharmily_min_shelf_life", "Minimum Shelf Life (Months)", "rx_pharmily_visibility"),
				 "fieldtype": "Int", "hidden": 0, "allow_on_submit": 1},
				{**_hidden("rx_pharmily_last_checked", "Last Checked", "rx_pharmily_min_shelf_life"), "fieldtype": "Datetime",
				 "hidden": 0, "allow_on_submit": 1},
				{**_hidden("rx_pharmily_rxrfq_id", "RxRFQ ID", "rx_pharmily_last_checked"), "allow_on_submit": 1},
				{**_hidden("rx_pharmily_response_count", "Responses", "rx_pharmily_rxrfq_id"), "fieldtype": "Int",
				 "hidden": 0, "allow_on_submit": 1},
				{"fieldname": "rx_pharmily_awarded_response", "fieldtype": "Link", "options": "RxRFQ Response", "label": "Awarded To",
				 "insert_after": "rx_pharmily_response_count", "read_only": 1, "allow_on_submit": 1, "module": "RxPharmily",
				 "depends_on": "rx_pharmily_awarded_response"},
				{"fieldname": "rx_pharmily_responses_section", "fieldtype": "Section Break", "label": "RxPharmily Responses",
				 "insert_after": "rx_pharmily_awarded_response", "depends_on": "rx_pharmily_rxrfq_code", "module": "RxPharmily"},
				{"fieldname": "rx_pharmily_responses_html", "fieldtype": "HTML", "label": "RxPharmily Responses",
				 "insert_after": "rx_pharmily_responses_section", "module": "RxPharmily"},
			],
			"Request for Quotation Item": [
				{**_hidden("rx_pharmily_product_id", "RxPharmily Product", "item_code"), "allow_on_submit": 1},
				{**_hidden("rx_pharmily_line_status", "On RxPharmily", "rx_pharmily_product_id"), "allow_on_submit": 1,
				 "hidden": 0, "in_list_view": 0, "columns": 2},
				{**_hidden("rx_pharmily_formulary_id", "Formulary Request", "rx_pharmily_line_status"), "allow_on_submit": 1},
				{**_hidden("rx_pharmily_rfq_item_id", "RxRFQ Line", "rx_pharmily_formulary_id"), "allow_on_submit": 1},
			],
		},
		update=True,
	)
	for dt in ("Item", "Customer", "Quotation", "Sales Order", "Quotation Item", "Sales Order Item", "Supplier",
			"Request for Quotation", "Request for Quotation Item"):
		frappe.clear_cache(doctype=dt)
	apply_switch()
	from rx_pharmily.rfq_send import ensure_placeholder_supplier

	ensure_placeholder_supplier()


# what each field is while RxPharmily is switched off in Rx Setup (as made above when on)
OFF = {
	("Item", SHARE): {"hidden": 1},
	("Customer", "rx_pharmily_facility_id"): {"hidden": 1},
	("Supplier", "rx_pharmily_facility_id"): {"hidden": 1},
	("Request for Quotation", "rx_pharmily_rxrfq_code"): {"in_standard_filter": 0},
	("Request for Quotation", "rx_pharmily_section"): {"hidden": 1},
	("Request for Quotation", "rx_pharmily_response_count"): {"hidden": 1},
	("Request for Quotation", "rx_pharmily_awarded_response"): {"hidden": 1},
	("Request for Quotation", "rx_pharmily_responses_section"): {"hidden": 1},
	("Request for Quotation Item", "rx_pharmily_line_status"): {"hidden": 1},
	("Quotation", "rx_pharmily_rfq"): {"in_standard_filter": 0},
	("Sales Order", "rx_pharmily_rfq"): {"in_standard_filter": 0},
}
ON = {
	("Item", SHARE): {"hidden": 0},
	("Customer", "rx_pharmily_facility_id"): {"hidden": 0},
	("Supplier", "rx_pharmily_facility_id"): {"hidden": 0},
	("Request for Quotation", "rx_pharmily_rxrfq_code"): {"in_standard_filter": 1},
	("Request for Quotation", "rx_pharmily_section"): {"hidden": 0},
	("Request for Quotation", "rx_pharmily_response_count"): {"hidden": 0},
	("Request for Quotation", "rx_pharmily_awarded_response"): {"hidden": 0},
	("Request for Quotation", "rx_pharmily_responses_section"): {"hidden": 0},
	("Request for Quotation Item", "rx_pharmily_line_status"): {"hidden": 0},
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
