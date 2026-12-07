"""Ask on MediScope, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_mediscope_ask
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime, today

from rx_pharmily import client, mediscope_ask as ma

ASKER = "rxp-ms-asker@example.com"
NOBODY = "rxp-ms-nobody@example.com"
VENDOR = {"id": "f-v", "name": "_Osu Pharmacy", "phone": "0244000000", "address": "Osu", "region": "Greater Accra"}


def _resp(rid, where="Osu", cost=95, availability="full"):
	return {
		"id": rid,
		"availability": availability,
		"facility_where_available": where,
		"cost": cost,
		"currency": "GHS",
		"comment": "Sent from ERPNext",
		"created_at": "2026-12-04T10:00:00+00:00",
		"facility": VENDOR,
	}


class TestAskMediScope(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for user, roles in ((ASKER, ["Sales User"]), (NOBODY, ["Rx Care Recorder"] if frappe.db.exists("Role", "Rx Care Recorder") else [])):
			if not frappe.db.exists("User", user):
				frappe.get_doc({"doctype": "User", "email": user, "first_name": "MS", "send_welcome_email": 0,
					"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
		s = frappe.get_single(client.SETTINGS)
		s.update({"status": "Connected", "facility_id": "f1", "mediscope_enabled": 1})
		s.set("mediscope_ask_roles", [])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.calls = []
		self.remote = {}

		def rpc(name, args=None, token=None):
			self.calls.append((name, args))
			if name == "erp_create_mediscope":
				rid = frappe.generate_hash(length=12)
				self.remote[rid] = {"id": rid, "code": f"MS-2026-{rid[:8].upper()}", "status": "published",
					"is_removed": False, "deadline": "2026-12-31T12:00:00+00:00", "fulfilled_response_id": None, "responses": []}
				return {"id": rid, "code": self.remote[rid]["code"], "deadline": self.remote[rid]["deadline"]}
			if name == "erp_my_mediscope":
				return [self.remote[i] for i in args["p_ids"] if i in self.remote]
			if name == "erp_mediscope_action":
				r = self.remote[args["p_request_id"]]
				r["status"] = {"fulfil": "fulfilled", "close": "closed", "cancel": "cancelled"}[args["p_action"]]
				r["fulfilled_response_id"] = args.get("p_response_id")
				return {"status": r["status"]}
			raise AssertionError(name)

		self.rpc = patch("rx_pharmily.mediscope_ask.client.rpc", side_effect=rpc)
		self.rpc.start()

	def tearDown(self):
		self.rpc.stop()
		frappe.set_user("Administrator")

	def _ping(self):
		if not frappe.db.exists("DocType", "Rx Ping"):
			self.skipTest("rx_stock not installed")
		branch = frappe.db.get_value("Rx Branch", {})
		return frappe.get_doc({"doctype": "Rx Ping", "product": "Zz Insulin Mixtard 30 Vial", "branch": branch, "status": "Open",
			"pings": 1, "qty": 2}).insert(ignore_permissions=True)

	def test_ask_from_a_ping(self):
		ping = self._ping()
		d = ma.defaults("Rx Ping", ping.name)
		self.assertEqual(d["lines"], [{"product": "Zz Insulin Mixtard 30 Vial", "item": None, "qty": 2}])
		frappe.set_user(ASKER)
		deadline = str(add_days(now_datetime(), 2))[:19]
		name = ma.ask("Insulin Mixtard 30 vial", "Need 2.", deadline, "Region", source_doctype="Rx Ping", source_name=ping.name, branch=ping.branch)
		frappe.set_user("Administrator")
		sent = self.calls[-1][1]["p_request"]
		self.assertEqual((sent["product"], sent["comment"], sent["visibility"]), ("Insulin Mixtard 30 vial", "Need 2.", "Region"))
		self.assertTrue(sent["deadline"].startswith(deadline.replace(" ", "T")))  # with the site's offset
		doc = frappe.get_doc(ma.ASK, name)
		self.assertEqual((doc.status, doc.code, doc.asked_by, doc.source_name), ("Published", self.remote[doc.request_id]["code"], ASKER, ping.name))
		self.assertTrue(frappe.db.exists("Comment", {"reference_doctype": "Rx Ping", "reference_name": ping.name, "content": ("like", f"%{doc.code}%")}))
		self.assertEqual([a.name for a in ma.asks_for("Rx Ping", ping.name)], [name])

	def test_answers_come_back_once_and_notify(self):
		ping = self._ping()
		frappe.set_user(ASKER)
		name = ma.ask("Insulin Mixtard 30 vial", source_doctype="Rx Ping", source_name=ping.name)
		frappe.set_user("Administrator")
		rid = frappe.db.get_value(ma.ASK, name, "request_id")
		self.remote[rid]["responses"] = [_resp("x1"), _resp("x2", "Tema", 90, "partial")]
		self.assertEqual(ma.sync([name]), 2)
		doc = frappe.get_doc(ma.ASK, name)
		self.assertEqual(doc.response_count, 2)
		self.assertEqual([(r.facility, r.availability, r.cost) for r in doc.responses], [("_Osu Pharmacy", "Full", 95), ("_Osu Pharmacy", "Partial", 90)])
		self.assertEqual(frappe.db.count("Notification Log", {"for_user": ASKER, "document_name": name}), 1)
		self.assertEqual(ma.sync([name]), 0)  # nothing new: no second notification
		self.assertEqual(frappe.db.count("Notification Log", {"for_user": ASKER, "document_name": name}), 1)
		before = ma.badge()["count"]
		# a response removed on RxPharmily goes here too
		self.remote[rid]["responses"] = [_resp("x2", "Tema", 90, "partial")]
		ma.sync([name])
		self.assertEqual(frappe.get_doc(ma.ASK, name).response_count, 1)
		# fulfilled with an answer
		self.assertRaises(frappe.ValidationError, ma.act, name, "fulfil", "nope")
		self.assertEqual(ma.act(name, "fulfil", "x2"), "Fulfilled")
		doc = frappe.get_doc(ma.ASK, name)
		self.assertEqual((doc.chosen_response, doc.responses[0].chosen), ("x2", 1))
		self.assertEqual((ma.badge() or {}).get("count", 0), before - 1)
		self.assertRaises(frappe.ValidationError, ma.act, name, "close")  # already fulfilled

	def test_customer_request_lines_and_checks(self):
		if not frappe.db.exists("DocType", "Rx Customer Request"):
			self.skipTest("rx_stock not installed")
		cr = frappe.get_doc({"doctype": "Rx Customer Request", "customer_name": "Zz Ama", "phone": "024 123 4567",
			"branch": frappe.db.get_value("Rx Branch", {}), "needed_by": add_days(today(), 3),
			"items": [{"product": "Zz Rare Syrup", "qty": 2}, {"product": "Zz Other Cream", "qty": 1}]}).insert()
		lines = ma.defaults("Rx Customer Request", cr.name)["lines"]
		self.assertEqual([(l["product"], l["qty"]) for l in lines], [("Zz Rare Syrup", 2), ("Zz Other Cream", 1)])
		self.assertRaises(frappe.ValidationError, ma.ask, " ")
		self.assertRaises(frappe.ValidationError, ma.ask, "x", deadline="2001-01-01 00:00:00")
		self.assertRaises(frappe.ValidationError, ma.ask, "x", visibility="Mars")
		self.assertFalse([c for c in self.calls if c[0] == "erp_create_mediscope"])

	def test_who_can_ask(self):
		self.assertTrue(ma.can_ask(ASKER))  # Sales User, by default
		self.assertFalse(ma.can_ask(NOBODY))
		frappe.set_user(NOBODY)
		self.assertRaises(frappe.PermissionError, ma.ask, "x")
		frappe.set_user("Administrator")
		s = frappe.get_single(client.SETTINGS)
		s.mediscope_enabled = 0
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.assertFalse(ma.show_tile(ASKER))
		self.assertRaises(frappe.ValidationError, ma.ask, "x")


class TestAskWithPhoto(TestAskMediScope):
	"""A photo with the request: uploaded as the app does (app-images/mediscope/<user>/…)."""

	JPEG = "data:image/jpeg;base64," + __import__("base64").b64encode(b"\xff\xd8\xff\xe0" + b"0" * 64).decode()

	def setUp(self):
		super().setUp()
		import base64
		import json

		payload = base64.urlsafe_b64encode(json.dumps({"sub": "u-123"}).encode()).decode().rstrip("=")
		self.token = patch("rx_pharmily.client.access_token", return_value=f"h.{payload}.s")
		self.token.start()
		self.posted, self.deleted = [], []

		class R:
			status_code = 200
			content = b"{}"

			def json(self):
				return {}

		self.post = patch("rx_pharmily.client._post", side_effect=lambda url, **kw: (self.posted.append((url, kw)), R())[1])
		self.post.start()
		self.delete = patch("rx_pharmily.client.requests.delete", side_effect=lambda url, **kw: self.deleted.append(url))
		self.delete.start()

	def tearDown(self):
		for p in (self.token, self.post, self.delete):
			p.stop()
		super().tearDown()

	def test_photo_uploaded_and_sent(self):
		name = ma.ask("Zz Dislep 25mg tablet", image=self.JPEG)
		(url, kw), = self.posted
		self.assertIn("/storage/v1/object/app-images/mediscope/u-123/", url)
		self.assertTrue(url.endswith(".jpg"))
		self.assertEqual(kw["headers"]["Content-Type"], "image/jpeg")
		sent = [a for n, a in self.calls if n == "erp_create_mediscope"][0]["p_request"]["image_url"]
		self.assertIn("/storage/v1/object/public/app-images/mediscope/u-123/", sent)
		self.assertEqual(frappe.db.get_value(ma.ASK, name, "image_url"), sent)
		self.assertEqual([r for r in ma.mine() if r.name == name][0].image_url, sent)

	def test_no_photo(self):
		ma.ask("Zz Dislep 25mg tablet")
		self.assertEqual(self.posted, [])
		self.assertIsNone([a for n, a in self.calls if n == "erp_create_mediscope"][0]["p_request"]["image_url"])

	def test_only_images(self):
		import base64

		for bad in ("data:text/html;base64," + base64.b64encode(b"<b>x</b>").decode(),
				"data:image/jpeg;base64," + base64.b64encode(b"<svg/>").decode(),  # says JPEG, isn't
				"https://example.com/x.jpg"):
			with self.assertRaises(frappe.ValidationError):
				ma.ask("Zz Dislep 25mg tablet", image=bad)
		self.assertEqual(self.posted, [])

	def test_photo_removed_when_the_request_fails(self):
		self.rpc.stop()
		failing = patch("rx_pharmily.mediscope_ask.client.rpc", side_effect=frappe.ValidationError("closed"))
		failing.start()
		try:
			with self.assertRaises(frappe.ValidationError):
				ma.ask("Zz Dislep 25mg tablet", image=self.JPEG)
		finally:
			failing.stop()
			self.rpc.start()
		self.assertEqual(len(self.deleted), 1)
		self.assertIn("/storage/v1/object/app-images/mediscope/u-123/", self.deleted[0])
