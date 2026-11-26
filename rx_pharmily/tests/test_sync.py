"""RxPharmily link and price sync, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_sync
"""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from rx_pharmily import api, client, sync

FACILITY = "10000000-0000-0000-0000-000000000001"


def _resp(status=200, body=None):
	r = MagicMock(status_code=status, content=b"x")
	r.json.return_value = body if body is not None else {}
	r.raise_for_status = MagicMock()
	return r


class FakeRxPharmily:
	"""Answers /auth and /rest/v1/rpc like Supabase; records each rpc call."""

	def __init__(self):
		self.calls, self.refresh_ok = [], True

	def post(self, url, json=None, headers=None, timeout=None):
		if "grant_type=password" in url:
			ok = json["password"] == "right"
			return _resp(
				200 if ok else 400,
				{"access_token": "A1", "refresh_token": "R1", "expires_in": 3600}
				if ok
				else {"error_description": "Invalid login credentials"},
			)
		if "grant_type=refresh_token" in url:
			if not self.refresh_ok:
				return _resp(400, {"error_description": "Invalid Refresh Token"})
			return _resp(200, {"access_token": "A2", "refresh_token": "R2", "expires_in": 3600})
		name = url.rsplit("/", 1)[-1]
		self.calls.append((name, json, headers.get("Authorization")))
		if name == "my_connector_facility":
			return _resp(200, [{"facility_id": FACILITY, "facility_name": "Adenta Pharmacy"}])
		if name == "sync_price_lines":
			return _resp(200, {"upserted": len(json["p_lines"]), "deactivated": 1 if json["p_full"] else 0})
		return _resp(404, {"message": "no such function"})


class TestRxPharmily(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.cache.delete_value(client.CACHE_KEY)
		self.fake = FakeRxPharmily()
		self.http = patch("rx_pharmily.client.requests.post", side_effect=self.fake.post)
		self.http.start()
		self.pl = "_RxP Selling"
		if not frappe.db.exists("Price List", self.pl):
			frappe.get_doc(
				{"doctype": "Price List", "price_list_name": self.pl, "selling": 1, "currency": "GHS"}
			).insert()
		grp = frappe.get_all("Item Group", {"is_group": 0}, pluck="name", limit=1)[0]
		for code, uoms in (("_RXP-AML", [("Box", 28)]), ("_RXP-PARA", []), ("_RXP-HIDE", [])):
			if not frappe.db.exists("Item", code):
				for u, _f in uoms:
					if not frappe.db.exists("UOM", u):
						frappe.get_doc({"doctype": "UOM", "uom_name": u}).insert()
				frappe.get_doc(
					{
						"doctype": "Item",
						"item_code": code,
						"item_name": code,
						"item_group": grp,
						"stock_uom": "Nos",
						"uoms": [{"uom": u, "conversion_factor": f} for u, f in uoms],
					}
				).insert()
		frappe.db.set_value("Item", "_RXP-HIDE", "rx_share_rxpharmily", 0)
		# a test that drops the link commits (as in production): start from clean prices
		frappe.db.delete("Item Price", {"price_list": self.pl})
		for code, rate, uom in (("_RXP-AML", 140, "Box"), ("_RXP-PARA", 0.2, "Nos"), ("_RXP-HIDE", 9, "Nos")):
			frappe.get_doc(
				{"doctype": "Item Price", "price_list": self.pl, "item_code": code, "price_list_rate": rate, "uom": uom}
			).insert()
		s = frappe.get_single(client.SETTINGS)
		s.update({"supabase_url": "https://x.supabase.co/", "anon_key": "anon", "price_list": self.pl, "enabled": 1})
		s.save()

	def tearDown(self):
		self.http.stop()
		frappe.cache.delete_value(client.CACHE_KEY)
		frappe.db.rollback()

	def test_link_keeps_only_an_encrypted_refresh_token(self):
		self.assertRaises(frappe.ValidationError, api.link, "erp@adenta.com", "wrong")
		got = api.link("erp@adenta.com", "right")
		self.assertEqual(got, {"facility_name": "Adenta Pharmacy"})
		s = frappe.get_single(client.SETTINGS)
		self.assertEqual((s.status, s.facility_id), ("Linked", FACILITY))
		self.assertEqual(s.get_password("refresh_token"), "R1")
		self.assertNotIn("R1", str(frappe.db.get_single_value(client.SETTINGS, "refresh_token")))
		self.assertEqual(self.fake.calls[0][2], "Bearer A1")

	def test_lines(self):
		got = {l["item_code"]: l for l in sync.lines(self.pl)}
		self.assertEqual(
			(got["_RXP-AML"]["rate"], got["_RXP-AML"]["unit"], got["_RXP-AML"]["pack_size"]), (140, "Box", 28)
		)
		self.assertTrue(got["_RXP-PARA"]["active"])
		self.assertFalse(got["_RXP-HIDE"]["active"])  # not shared
		frappe.db.set_value(
			"Item Price", {"item_code": "_RXP-PARA", "price_list": self.pl}, "valid_upto", add_days(today(), -1)
		)
		self.assertFalse({l["item_code"]: l for l in sync.lines(self.pl)}["_RXP-PARA"]["active"])  # expired

	def test_full_sync_sends_shared_then_reconciles(self):
		api.link("erp@adenta.com", "right")
		frappe.cache.delete_value(client.CACHE_KEY)  # force a refresh: the rotated token is kept
		msg = sync.full_sync()
		self.assertEqual(msg, "2 prices sent, 1 switched off")
		(n1, a1, _h1), (n2, a2, _h2) = self.fake.calls[1:]
		self.assertEqual(sorted(l["item_code"] for l in a1["p_lines"]), ["_RXP-AML", "_RXP-PARA"])
		self.assertEqual((a2["p_full"], sorted(a2["p_all_codes"])), (True, ["_RXP-AML", "_RXP-PARA"]))
		self.assertEqual(frappe.get_single(client.SETTINGS).get_password("refresh_token"), "R2")

	def test_removed_link_needs_relink(self):
		api.link("erp@adenta.com", "right")
		frappe.cache.delete_value(client.CACHE_KEY)
		self.fake.refresh_ok = False
		self.assertIsNone(sync.full_sync())
		s = frappe.get_single(client.SETTINGS)
		self.assertEqual(s.status, "Re-link needed")
		self.assertIn("Re-link", s.last_error)

	def test_price_change_queues_that_item(self):
		api.link("erp@adenta.com", "right")
		with patch("rx_pharmily.sync.frappe.enqueue") as enq:
			ip = frappe.get_doc("Item Price", {"item_code": "_RXP-PARA", "price_list": self.pl})
			ip.price_list_rate = 0.25
			ip.save()
		self.assertEqual(enq.call_args.kwargs["item_codes"], ["_RXP-PARA"])
		sync.push_items(["_RXP-PARA"])
		self.assertEqual(self.fake.calls[-1][1]["p_lines"][0]["rate"], 0.25)

	def test_unlink_switches_prices_off(self):
		api.link("erp@adenta.com", "right")
		api.unlink()
		name, args, _h = self.fake.calls[-1]
		self.assertEqual(
			(name, args["p_lines"], args["p_full"], args["p_all_codes"]), ("sync_price_lines", [], True, [])
		)
		s = frappe.get_single(client.SETTINGS)
		self.assertEqual((s.status, s.refresh_token), ("Not linked", None))
