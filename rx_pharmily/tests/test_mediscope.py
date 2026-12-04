"""MediScope from ERPNext, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_mediscope
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from rx_pharmily import client, mediscope

ASKER = {"facility_id": "f-asker", "name": "_Asker Pharmacy", "phone": None, "address": None, "region": "Ashanti"}
SALES_ONLY = "rxp-ms-sales@example.com"


def _req(rid, code, product, **extra):
	return {
		"id": rid,
		"code": code,
		"product": product,
		"is_custom_product": True,
		"comment": None,
		"image_url": None,
		"created_at": nowdate() + "T08:00:00+00:00",
		"deadline": add_days(nowdate(), 3) + "T12:00:00+00:00",
		"response_count": 0,
		"requester": ASKER,
		"my_response": None,
		**extra,
	}


class TestMediScope(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		grp = frappe.get_all("Item Group", {"is_group": 0}, pluck="name", limit=1)[0]
		if not frappe.db.exists("UOM", "Box"):
			frappe.get_doc({"doctype": "UOM", "uom_name": "Box"}).insert()
		self.pl = "_RxP Selling MS"
		if not frappe.db.exists("Price List", self.pl):
			frappe.get_doc({"doctype": "Price List", "price_list_name": self.pl, "selling": 1, "currency": "GHS"}).insert()
		for code, name, uoms in (
			("_RXM-AML", "Amlo-Teva Amlodipine 10mg Tabs", [("Box", 28)]),
			("_RXM-AML5", "Amlodipine 5mg Tabs", []),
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
			{"doctype": "Item Price", "price_list": self.pl, "item_code": "_RXM-AML", "price_list_rate": 140, "uom": "Box"}
		).insert()
		# stock at one place you sell from
		self.place, whs = next(iter(sorted(mediscope._locations().items())))
		from erpnext.stock.utils import get_or_make_bin

		frappe.db.set_value("Bin", get_or_make_bin("_RXM-AML", sorted(whs)[0]), "actual_qty", 60)
		frappe.db.delete(mediscope.LOG)
		s = frappe.get_single(client.SETTINGS)
		s.update({"price_list": self.pl, "status": "Connected", "facility_id": "f1", "mediscope_enabled": 1})
		s.set("mediscope_roles", [])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.feed = [
			_req("ms-1", "MS-1", "Amlodipine 10mg tablets", comment="2 boxes please"),
			_req("ms-2", "MS-2", "Zolmitriptan 2.5mg"),
		]
		self.sent = []

		def rpc(name, args=None, token=None):
			if name == "erp_open_mediscope":
				return self.feed
			if name == "erp_submit_mediscope_response":
				self.sent.append(args)
				return {"response_id": "resp-1", "replaced": len(self.sent) > 1}
			raise AssertionError(name)

		self.rpc = patch("rx_pharmily.mediscope.client.rpc", side_effect=rpc)
		self.rpc.start()

	def tearDown(self):
		self.rpc.stop()
		frappe.set_user("Administrator")

	def test_requests_suggest_your_item_stock_and_price(self):
		out = mediscope.requests()
		by = {r["code"]: r for r in out["requests"]}
		m = by["MS-1"]["match"]
		self.assertEqual(m["item_code"], "_RXM-AML")  # 10mg, not the 5mg
		self.assertTrue(m["in_stock"])
		self.assertEqual(m["stock"], [{"place": self.place, "qty": 60}])
		self.assertAlmostEqual(m["price"], 5)  # 140 a box of 28, per Nos
		self.assertIsNone(by["MS-2"]["match"])  # nothing like it
		self.assertEqual(out["fillable"], 1)
		self.assertEqual(mediscope.badge()["count"], 1)

	def test_respond_sends_no_quantities_and_remembers_the_item(self):
		mediscope.respond("ms-1", "full", self.place, 5, "per tablet", item_code="_RXM-AML5", code="MS-1",
			product="Amlodipine 10mg tablets", requester=ASKER["name"], deadline=self.feed[0]["deadline"])
		sent = self.sent[0]
		self.assertEqual(sent["p_request_id"], "ms-1")
		self.assertEqual(
			{k: sent["p_response"][k] for k in ("availability", "facility_where_available", "cost", "currency", "comment")},
			{"availability": "full", "facility_where_available": self.place, "cost": 5, "currency": "GHS", "comment": "per tablet"},
		)
		self.assertNotIn("qty", str(sent["p_response"]))
		log = frappe.get_doc(mediscope.LOG, {"request_id": "ms-1"})
		self.assertEqual((log.item_code, log.availability, log.response_id), ("_RXM-AML5", "Full", "resp-1"))
		# again: the same record, updated
		got = mediscope.respond("ms-1", "partial", self.place, 6, None, item_code="_RXM-AML5", code="MS-1", product="Amlodipine 10mg tablets")
		self.assertTrue(got["replaced"])
		self.assertEqual(frappe.db.count(mediscope.LOG, {"request_id": "ms-1"}), 1)
		# the item you answered with is suggested next time the same product is asked for
		self.assertEqual(mediscope.suggest("  amlodipine 10MG Tablets "), ("_RXM-AML5", 99))

	def test_respond_checks(self):
		for args in (("ms-1", "none", "X", 5), ("ms-1", "full", " ", 5), ("ms-1", "full", "X", 0)):
			self.assertRaises(frappe.ValidationError, mediscope.respond, *args)
		self.assertFalse(self.sent)

	def test_who_can_answer(self):
		if not frappe.db.exists("User", SALES_ONLY):
			frappe.get_doc({"doctype": "User", "email": SALES_ONLY, "first_name": "MS", "send_welcome_email": 0,
				"roles": [{"role": "Sales User"}]}).insert(ignore_permissions=True)
		self.assertFalse(mediscope.can_respond(SALES_ONLY))  # default: Stock User / Stock Manager
		frappe.set_user(SALES_ONLY)
		self.assertRaises(frappe.PermissionError, mediscope.requests)
		frappe.set_user("Administrator")
		s = frappe.get_single(client.SETTINGS)
		s.set("mediscope_roles", [{"role": "Sales User"}])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.assertTrue(mediscope.can_respond(SALES_ONLY))
		self.assertTrue(mediscope.show_tile(SALES_ONLY))
		s.mediscope_enabled = 0
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.assertFalse(mediscope.show_tile(SALES_ONLY))
