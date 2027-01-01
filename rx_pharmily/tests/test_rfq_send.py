"""Send to RxPharmily (an ERPNext RFQ as an RxRFQ), with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfq_send
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime, today

from rx_pharmily import client, rfq_send as rs

BUYER = "rxp-rfq-buyer@example.com"
NOBODY = "rxp-rfq-nobody@example.com"
P_AMOX = "20000000-0000-0000-0000-000000000001"
P_AMOX250 = "20000000-0000-0000-0000-000000000002"


def _item(code, name):
	if not frappe.db.exists("Item", code):
		frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
			"stock_uom": "Nos", "is_stock_item": 0}).insert(ignore_permissions=True)
	return code


def _supplier(name, facility=None):
	if not frappe.db.exists("Supplier", name):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": name, "supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")}).insert(ignore_permissions=True)
	frappe.db.set_value("Supplier", name, "rx_pharmily_facility_id", facility)
	return name


class TestSendRFQ(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for user, roles in ((BUYER, ["Purchase Manager", "Purchase User"]), (NOBODY, ["Purchase User"])):
			if not frappe.db.exists("User", user):
				frappe.get_doc({"doctype": "User", "email": user, "first_name": "RFQ", "send_welcome_email": 0,
					"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
		s = frappe.get_single(client.SETTINGS)
		s.update({"status": "Connected", "facility_id": "f-buyer"})
		s.set("rxrfq_send_roles", [])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		rs.ensure_placeholder_supplier()
		self.calls = []
		self.remote = {}

		def rpc(name, args=None, token=None):
			self.calls.append((name, args))
			if name == "erp_suggest_products":
				out = []
				for line in args["p_lines"]:
					n = (line.get("name") or "").lower()
					if "amox" in n:
						out.append({"key": line["key"], "candidates": [
							{"id": P_AMOX, "name": "Amoxicillin 500mg Capsules", "strength": "500mg", "confidence": 95, "why": ["same generic name", "same strength"]},
							{"id": P_AMOX250, "name": "Amoxicillin 250mg Capsules", "strength": "250mg", "confidence": 15, "why": ["different strength"]}]})
					elif "para" in n:
						out.append({"key": line["key"], "candidates": [{"id": "p-para", "name": "Paracetamol 500mg Tablets", "confidence": 45, "why": ["same strength"]}]})
					else:
						out.append({"key": line["key"], "candidates": []})
				return out
			if name == "erp_create_rfq":
				ref = args["p_rfq"]["source_ref"]
				if ref in self.remote:
					return {**self.remote[ref], "existing": True}
				ids = [f"ri-{len(self.remote)}-{i}" for i, _ in enumerate(args["p_rfq"]["items"])]
				self.remote[ref] = {"id": frappe.generate_hash(length=12), "code": f"RFQ-{len(self.remote) + 1700000000000}", "status": "published",
					"items": [{"id": x, "product_id": it["product_id"], "quantity": it["quantity"]} for x, it in zip(ids, args["p_rfq"]["items"])]}
				return {**{k: v for k, v in self.remote[ref].items() if k != "items"}, "item_ids": ids, "existing": False}
			if name == "erp_request_formulary":
				return [{"key": line["key"], "id": f"fr-{line['key']}", "status": "pending", "existing": False} for line in args["p_request"]["lines"]]
			if name == "record_quote_choices":
				return None
			raise AssertionError(name)

		self.patch = patch.object(client, "rpc", side_effect=rpc)
		self.patch.start()

	def tearDown(self):
		self.patch.stop()
		frappe.set_user("Administrator")

	def _rfq(self, lines=(("_RXS-AMOX", "Amoxil 500 mg capsules", 10), ("_RXS-PCM", "Paracetamol 500mg tabs", 5), ("_RXS-ZZ", "Zzyzx cream 20g", 2)),
			suppliers=None, submit=True):
		company = frappe.db.get_value("Company", {}, "name")
		rows = [{"item_code": _item(code, name), "item_name": name, "qty": qty, "uom": "Nos", "conversion_factor": 1,
			"schedule_date": add_days(today(), 14), "warehouse": frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")}
			for code, name, qty in lines]
		sups = suppliers or [rs.placeholder_name()]
		doc = frappe.get_doc({"doctype": rs.RFQ, "company": company, "transaction_date": today(), "schedule_date": add_days(today(), 14),
			"message_for_supplier": "<p>Please quote &amp; deliver to Osu</p>",
			# the placeholder asks for email (the hook turns it off); real suppliers don't (no mail account here)
			"suppliers": [{"supplier": s, "send_email": int(s == rs.placeholder_name()), "email_id": "x@example.com"} for s in sups], "items": rows})
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def _opts(self, d, **kw):
		return {"deadline": str(add_days(now_datetime(), 3))[:16], "delivery_date": str(add_days(today(), 10)), "scope": "All",
			"lines": [{"row": l["row"], "product_id": l["chosen"], "request_formulary": 1} for l in d["lines"]], **kw}

	# ---- placeholder ---------------------------------------------------------------------

	def test_placeholder_supplier_once_and_never_emailed(self):
		rs.ensure_placeholder_supplier()
		self.assertEqual(frappe.db.count("Supplier", {"supplier_name": rs.PLACEHOLDER}), 1)
		doc = self._rfq(submit=False)
		self.assertEqual(doc.suppliers[0].send_email, 0)

	def test_before_migrate_says_so_instead_of_failing(self):
		doc = self._rfq()
		with patch.object(rs, "ready", return_value=False):
			self.assertEqual(rs.status(doc.name), {"needs_migrate": True})
			with self.assertRaisesRegex(frappe.ValidationError, "bench migrate"):
				rs.defaults(doc.name)
			from rx_pharmily import rfq_responses

			self.assertEqual(rfq_responses.responses(doc.name), {})
		self.assertTrue(rs.ready())

	# ---- who -------------------------------------------------------------------------------

	def test_who_can_send(self):
		self.assertTrue(rs.can_send(BUYER))
		self.assertFalse(rs.can_send(NOBODY))
		s = frappe.get_single(client.SETTINGS)
		s.append("rxrfq_send_roles", {"role": "Purchase User"})
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		self.assertTrue(rs.can_send(NOBODY))

	def test_nobody_is_refused(self):
		doc = self._rfq()
		frappe.set_user(NOBODY)
		with self.assertRaises(frappe.PermissionError):
			rs.defaults(doc.name)

	def test_draft_rfq_is_refused(self):
		doc = self._rfq(submit=False)
		with self.assertRaisesRegex(frappe.ValidationError, "Submit"):
			rs.defaults(doc.name)

	# ---- the dialog ------------------------------------------------------------------------

	def test_defaults_match_lines(self):
		doc = self._rfq()
		d = rs.defaults(doc.name)
		by = {l["item_code"]: l for l in d["lines"]}
		self.assertEqual(by["_RXS-AMOX"]["chosen"], P_AMOX)  # 95: ticked
		self.assertIsNone(by["_RXS-PCM"]["chosen"])  # 45: offered, not ticked
		self.assertEqual(len(by["_RXS-PCM"]["candidates"]), 1)
		self.assertEqual(by["_RXS-ZZ"]["candidates"], [])
		self.assertEqual(d["comment"], "Please quote & deliver to Osu")
		self.assertGreater(d["delivery_date"], d["deadline"][:10])
		sent = self.calls[0][1]["p_lines"]
		self.assertEqual({l["item_code"] for l in sent}, {"_RXS-AMOX", "_RXS-PCM", "_RXS-ZZ"})

	# ---- sending ---------------------------------------------------------------------------

	def test_send_publishes_and_asks_for_the_rest(self):
		doc = self._rfq()
		d = rs.defaults(doc.name)
		opts = self._opts(d, min_shelf_life_months=12)
		for l in opts["lines"]:  # PCM: picked by hand; ZZ: not in the catalogue
			if l["row"] == next(x["row"] for x in d["lines"] if x["item_code"] == "_RXS-PCM"):
				l["product_id"] = "p-para"
		opts["lines"][0]["allow_alternatives"] = 1
		r = rs.send(doc.name, opts)
		self.assertEqual((r["sent"], r["formulary"], r["not_sent"]), (2, 1, 0))
		self.assertTrue(r["code"].startswith("RFQ-"))

		create = next(a for n, a in self.calls if n == "erp_create_rfq")["p_rfq"]
		self.assertEqual(create["source_ref"], doc.name)
		self.assertEqual(create["visibility"], {"scope": "All"})
		self.assertEqual(create["min_shelf_life_months"], 12)
		self.assertEqual(create["comment"], "Please quote & deliver to Osu")
		self.assertEqual(sorted(i["product_id"] for i in create["items"]), sorted([P_AMOX, "p-para"]))
		self.assertTrue(next(i for i in create["items"] if i["product_id"] == P_AMOX)["allow_alternatives"])
		self.assertIn("+", create["deadline"][19:] + "+")  # sent with its offset
		fr = next(a for n, a in self.calls if n == "erp_request_formulary")["p_request"]
		self.assertEqual([l["product_name"] for l in fr["lines"]], ["Zzyzx cream 20g"])
		self.assertEqual(fr["source_ref"], doc.name)
		remembered = next(a for n, a in self.calls if n == "record_quote_choices")
		self.assertEqual(remembered["p_facility_id"], "f-buyer")

		doc.reload()
		self.assertEqual(doc.rx_pharmily_rxrfq_code, r["code"])
		self.assertEqual(doc.rx_pharmily_rxrfq_status, "Published")
		self.assertEqual(doc.rx_pharmily_min_shelf_life, 12)
		self.assertEqual(doc.rx_pharmily_visibility, "All facilities")
		status = {i.item_code: (i.rx_pharmily_line_status, i.rx_pharmily_product_id, i.rx_pharmily_formulary_id) for i in doc.items}
		self.assertEqual(status["_RXS-AMOX"], ("Sent", P_AMOX, None))
		self.assertEqual(status["_RXS-ZZ"][0], "Formulary requested")
		self.assertTrue(status["_RXS-ZZ"][2].startswith("fr-"))
		line_ids = {i.item_code: i.rx_pharmily_rfq_item_id for i in doc.items}
		self.assertEqual(line_ids, {"_RXS-AMOX": "ri-0-0", "_RXS-PCM": "ri-0-1", "_RXS-ZZ": None})

	def test_line_ids_on_a_retry_match_product_and_quantity(self):
		got = rs._line_ids({"items": [{"id": "b", "product_id": "p1", "quantity": 7}, {"id": "a", "product_id": "p1", "quantity": 5},
			{"id": "c", "product_id": "p2", "quantity": 1}]}, [{"product_id": "p1", "quantity": 5}, {"product_id": "p1", "quantity": 7},
			{"product_id": "p2", "quantity": 3}, {"product_id": "p3", "quantity": 1}])
		self.assertEqual(got, ["a", "b", "c", None])

	def test_sent_once_then_again_after_cancel(self):
		doc = self._rfq()
		rs.send(doc.name, self._opts(rs.defaults(doc.name)))
		with self.assertRaisesRegex(frappe.ValidationError, "Already on RxPharmily"):
			rs.send(doc.name, self._opts({"lines": []}))
		self.assertFalse(rs.status(doc.name)["sendable"])
		doc.reload()
		doc.db_set("rx_pharmily_rxrfq_status", "Cancelled")
		self.assertTrue(rs.status(doc.name)["sendable"])
		rs.defaults(doc.name)

	def test_nothing_chosen_and_nothing_asked_is_refused(self):
		doc = self._rfq()
		d = rs.defaults(doc.name)
		opts = self._opts(d)
		for l in opts["lines"]:
			l["product_id"], l["request_formulary"] = None, 0
		with self.assertRaisesRegex(frappe.ValidationError, "at least one line"):
			rs.send(doc.name, opts)
		self.assertFalse([n for n, _ in self.calls if n in ("erp_create_rfq", "erp_request_formulary")])

	def test_only_missing_products_publishes_nothing(self):
		doc = self._rfq(lines=(("_RXS-ZZ", "Zzyzx cream 20g", 2),))
		r = rs.send(doc.name, self._opts(rs.defaults(doc.name)))
		self.assertEqual((r["code"], r["formulary"]), (None, 1))
		self.assertFalse([n for n, _ in self.calls if n == "erp_create_rfq"])
		doc.reload()
		self.assertFalse(doc.rx_pharmily_rxrfq_code)
		self.assertEqual(doc.items[0].rx_pharmily_line_status, "Formulary requested")

	def test_invite_suppliers_on_rxpharmily(self):
		on = _supplier("_RXS Kumasi Wholesale", "f-kumasi")
		off = _supplier("_RXS Paper Supplier", None)
		doc = self._rfq(suppliers=[rs.placeholder_name(), on, off])
		d = rs.defaults(doc.name)
		self.assertEqual([s["supplier"] for s in d["suppliers"]], [on])
		rs.send(doc.name, self._opts(d, scope="Facilities", suppliers=[on, off]))
		create = next(a for n, a in self.calls if n == "erp_create_rfq")["p_rfq"]
		self.assertEqual(create["visibility"], {"scope": "Facilities", "facility_ids": ["f-kumasi"]})

	def test_dates_and_scope_are_checked(self):
		doc = self._rfq()
		d = rs.defaults(doc.name)
		with self.assertRaisesRegex(frappe.ValidationError, "future"):
			rs.send(doc.name, self._opts(d, deadline=str(add_days(now_datetime(), -1))[:16]))
		with self.assertRaisesRegex(frappe.ValidationError, "after the deadline"):
			rs.send(doc.name, self._opts(d, delivery_date=today()))
		with self.assertRaisesRegex(frappe.ValidationError, "type of facility"):
			rs.send(doc.name, self._opts(d, scope="Facility Type", facility_types=[]))
		self.assertFalse([n for n, _ in self.calls if n == "erp_create_rfq"])

	def test_a_failed_remember_doesnt_fail_the_send(self):
		doc = self._rfq()
		d = rs.defaults(doc.name)
		real = client.rpc.side_effect

		def rpc(name, args=None, token=None):
			if name == "record_quote_choices":
				client._fail("RxPharmily said no")
			return real(name, args, token)

		client.rpc.side_effect = rpc
		r = rs.send(doc.name, self._opts(d))
		self.assertTrue(r["code"])
