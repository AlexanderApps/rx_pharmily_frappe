"""Get from RxPharmily, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfqs
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from rx_pharmily import client, rfqs

TEMA = "10000000-0000-0000-0000-000000000002"
PRODUCT = {
	"id": "p-aml10",
	"name": "Amlodipine 10mg Tablet",
	"generic_name": "Amlodipine",
	"strength": "10mg",
	"dosage_form": "Tablet",
	"atc_code": "C08CA01",
}
PARA = {  # nothing on the test site matches it
	"id": "p-zol",
	"name": "Zolmitriptan 2.5mg Tablet",
	"generic_name": "Zolmitriptan",
	"strength": "2.5mg",
	"dosage_form": "Tablet",
}


def _rfq(rid, code, items, **extra):
	return {
		"id": rid,
		"code": code,
		"description": "Monthly",
		"currency": "GHS",
		"submission_deadline": add_days(nowdate(), 3) + "T12:00:00+00:00",
		"delivery_date": add_days(nowdate(), 10),
		"requester": {"facility_id": TEMA, "name": "_Tema Hospital RxP", "email": None, "phone": None},
		"items": items,
		**extra,
	}


class TestGetFromRxPharmily(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		grp = frappe.get_all("Item Group", {"is_group": 0}, pluck="name", limit=1)[0]
		for u in ("Box",):
			if not frappe.db.exists("UOM", u):
				frappe.get_doc({"doctype": "UOM", "uom_name": u}).insert()
		self.pl = "_RxP Selling 2"
		if not frappe.db.exists("Price List", self.pl):
			frappe.get_doc(
				{"doctype": "Price List", "price_list_name": self.pl, "selling": 1, "currency": "GHS"}
			).insert()
		for code, name, uoms in (
			("_RXQ-AML", "Amlo-Teva Amlodipine 10mg Tabs", [("Box", 28)]),
			("_RXQ-AML5", "Amlodipine 5mg Tabs", []),
		):
			if not frappe.db.exists("Item", code):
				frappe.get_doc(
					{
						"doctype": "Item",
						"item_code": code,
						"item_name": name,
						"item_group": grp,
						"stock_uom": "Nos",
						"uoms": [{"uom": u, "conversion_factor": f} for u, f in uoms],
					}
				).insert()
		frappe.db.delete("Item Price", {"price_list": self.pl})
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"price_list": self.pl,
				"item_code": "_RXQ-AML",
				"price_list_rate": 140,
				"uom": "Box",
			}
		).insert()
		s = frappe.get_single(client.SETTINGS)
		s.update({"price_list": self.pl, "status": "Connected", "facility_id": "f1"})
		s.save()
		self.feed = {
			"erp_open_rfqs": [
				_rfq(
					"r-open",
					"RFQ-1",
					[
						{"id": "li-1", "quantity": 280, "uom": "Box", "allow_alternatives": False, "product": PRODUCT},
						{"id": "li-2", "quantity": 100, "uom": "Tablet", "allow_alternatives": False, "product": PARA},
					],
				)
			],
			"erp_awarded_quotes": [
				_rfq(
					"r-won",
					"RFQ-2",
					[{"id": "li-3", "quantity": 10, "uom": "Box", "allow_alternatives": False, "product": PRODUCT}],
					award_date=nowdate(),
					response={
						"items": [
							{"rfq_item_id": "li-3", "quantity": 10, "rate": 135, "facility_item_code": "_RXQ-AML"}
						]
					},
				)
			],
		}
		self.rpc = patch("rx_pharmily.rfqs.client.rpc", side_effect=lambda name, args=None, token=None: self.feed[name])
		self.rpc.start()

	def tearDown(self):
		self.rpc.stop()
		frappe.db.rollback()

	def test_open_rfq_to_quotation(self):
		self.assertEqual([r["code"] for r in rfqs.list_rfqs("open")], ["RFQ-1"])
		p = rfqs.preview("open", "r-open")
		aml, para = p["lines"]
		self.assertEqual(
			(aml["item_code"], aml["uom"], aml["rate"]), ("_RXQ-AML", "Box", 140)
		)  # same strength, not the 5mg
		self.assertGreaterEqual(aml["confidence"], 90)
		self.assertIsNone(para["item_code"])  # nothing matches: left for the person
		name = rfqs.create(
			"open", "r-open", [{"rfq_item_id": "li-1", "item_code": "_RXQ-AML", "qty": 280, "uom": "Box", "rate": 138}]
		)
		q = frappe.get_doc("Quotation", name)
		self.assertEqual(
			(q.docstatus, q.rx_pharmily_rfq, len(q.items), q.items[0].rate, q.items[0].rx_pharmily_product_id),
			(0, "RFQ-1", 1, 138, "p-aml10"),
		)
		self.assertEqual(frappe.db.get_value("Customer", q.party_name, "rx_pharmily_facility_id"), TEMA)
		self.assertEqual(rfqs.list_rfqs("open")[0]["imported"], name)
		self.assertRaises(
			frappe.ValidationError, rfqs.create, "open", "r-open", [{"rfq_item_id": "li-1", "item_code": "_RXQ-AML"}]
		)

	def test_award_to_sales_order_uses_the_offered_item(self):
		p = rfqs.preview("awarded", "r-won")
		self.assertEqual(
			(p["lines"][0]["item_code"], p["lines"][0]["confidence"], p["lines"][0]["rate"]), ("_RXQ-AML", 100, 135)
		)
		name = rfqs.create("awarded", "r-won", p["lines"])
		so = frappe.get_doc("Sales Order", name)
		self.assertEqual((so.po_no, so.items[0].qty, so.items[0].rate), ("RFQ-2", 10, 135))

	def test_remembered_item_ranks_first(self):
		rfqs.create(
			"open", "r-open", [{"rfq_item_id": "li-1", "item_code": "_RXQ-AML5", "qty": 1, "uom": "Nos", "rate": 1}]
		)
		code, conf = rfqs.suggest_item(PRODUCT, rfqs._items_index())
		self.assertEqual((code, conf), ("_RXQ-AML5", 99))  # the person chose it before
