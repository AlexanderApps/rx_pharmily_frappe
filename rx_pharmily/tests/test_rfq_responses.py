"""Responses to RxRFQs sent from ERPNext, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfq_responses
"""

import copy
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from rx_pharmily import client, rfq_responses as rr, rfq_send as rs
from rx_pharmily.tests.test_rfq_send import BUYER, NOBODY, _item, _supplier

RUN = {}


def _resp(rid, facility, amox_rate, pcm_rate=None, **kw):
	rid = f"{RUN['k']}-{rid}"
	lines = [{"rfq_item_id": "ri-amox", "product_id": "p-amox", "quantity": 10, "rate": amox_rate, "amount": amox_rate * 10,
		"offered_alternative": False, "comment": None}]
	if pcm_rate is not None:
		lines.append({"rfq_item_id": "ri-pcm", "product_id": "p-pcm", "quantity": 5, "rate": pcm_rate, "amount": pcm_rate * 5,
			"offered_alternative": True, "alternative_product_details": "Panadol 500mg", "comment": "same price"})
	total = sum(l["amount"] for l in lines)
	return {"id": rid, "status": "submitted", "currency": RUN["currency"], "facility": {"id": f"fac-{rid}", "name": facility, "region": "Greater Accra",
		"phone": None, "email": None}, "lines": lines, "costs": [{"type": "delivery", "description": "Van to Osu", "amount": 20, "required": True},
		{"type": "insurance", "description": "Transit cover", "amount": 5, "required": False}], "total_items_amount": total,
		"total_required_costs": 20, "total_optional_costs": 5, "grand_total": total + 20, "quote_valid_until": str(add_days(today(), 14)),
		"estimated_delivery_date": str(add_days(today(), 7)), "submitted_at": "2027-01-01T09:00:00+00:00", "payment_terms": "30 days",
		"incoterms": "DAP", "comment": "Thanks", **kw}


class RFQBase(IntegrationTestCase):
	"""A sent RFQ and its RxRFQ on a pretend RxPharmily (also used by test_rfq_actions)."""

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
		# each test its own RxRFQ and responses (the copies are unique by RxPharmily id)
		RUN["k"] = frappe.generate_hash(length=6)
		RUN["currency"] = frappe.db.get_value("Company", frappe.db.get_value("Company", {}, "name"), "default_currency")
		self.rxrfq = f"rxrfq-{RUN['k']}"
		self.remote = {"id": self.rxrfq, "code": "RFQ-1", "status": "published", "deadline": "2027-02-01T12:00:00+00:00", "is_removed": False,
			"items": [{"id": "ri-amox", "product_name": "Amoxicillin 500mg Capsules"}, {"id": "ri-pcm", "product_name": "Paracetamol 500mg Tablets"},
				{"id": "ri-zz", "product_name": "Zzyzx cream"}], "responses": []}
		self.calls = []

		def rpc(name, args=None, token=None):
			self.calls.append((name, args))
			if name == "erp_my_rfqs":
				return [copy.deepcopy(self.remote)] if self.rxrfq in args["p_ids"] else []
			if name == "erp_rfq_action":
				return self._action(args)
			raise AssertionError(name)

		self.patch = patch.object(client, "rpc", side_effect=rpc)
		self.patch.start()
		self.rfq = self._rfq()

	def tearDown(self):
		self.patch.stop()
		frappe.set_user("Administrator")

	def _rfq(self):
		company = frappe.db.get_value("Company", {}, "name")
		wh = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")
		rows = [{"item_code": _item(c, n), "item_name": n, "qty": q, "uom": "Nos", "conversion_factor": 1, "schedule_date": add_days(today(), 14),
			"warehouse": wh} for c, n, q in (("_RXS-AMOX", "Amoxil 500 mg capsules", 10), ("_RXS-PCM", "Paracetamol 500mg tabs", 5))]
		doc = frappe.get_doc({"doctype": rs.RFQ, "company": company, "transaction_date": today(), "schedule_date": add_days(today(), 14),
			"message_for_supplier": "Please quote", "suppliers": [{"supplier": rs.placeholder_name(), "send_email": 0}], "items": rows})
		doc.insert(ignore_permissions=True)
		doc.submit()
		doc.db_set({"rx_pharmily_rxrfq_id": self.rxrfq, "rx_pharmily_rxrfq_code": "RFQ-1", "rx_pharmily_rxrfq_status": "Published", "owner": BUYER})
		frappe.db.set_value(rs.RFQ_ITEM, doc.items[0].name, {"rx_pharmily_rfq_item_id": "ri-amox", "rx_pharmily_product_id": "p-amox"})
		# the second line has no RxRFQ line id (sent by an older version): found by product
		frappe.db.set_value(rs.RFQ_ITEM, doc.items[1].name, {"rx_pharmily_product_id": "p-pcm"})
		doc.reload()
		return doc

	def _action(self, args):
		"""erp_rfq_action, as the database does it."""
		r, act = self.remote, args["p_action"]
		assert args["p_rfq_id"] == self.rxrfq
		if act == "close":
			assert r["status"] in ("published", "expired"), r["status"]
			r["status"] = "closed"
		elif act == "cancel":
			assert r["status"] not in ("awarded", "cancelled")
			r["status"] = "cancelled"
		elif act == "extend":
			assert r["status"] in ("published", "expired", "closed")
			r.update(status="published", deadline=args["p_deadline"])
		elif act == "award":
			assert r["status"] in ("published", "expired", "closed")
			r.update(status="awarded", awarded_response_id=args["p_response_id"])
			for x in r["responses"]:
				x["status"] = "accepted" if x["id"] == args["p_response_id"] else "rejected"
		return {"id": self.rxrfq, "status": r["status"]}

	def _responses(self):
		return {r.facility_name: frappe.get_doc(rr.RESPONSE, r.name) for r in frappe.get_all(rr.RESPONSE, {"request_for_quotation": self.rfq.name}, ["name", "facility_name"])}


class TestRFQResponses(RFQBase):
	# ---- reading ---------------------------------------------------------------------------

	def test_nothing_yet(self):
		self.assertEqual(rr.sync([self.rfq.name]), 0)
		self.rfq.reload()
		self.assertEqual(self.rfq.rx_pharmily_response_count, 0)
		self.assertTrue(self.rfq.rx_pharmily_last_checked)
		self.assertEqual([n for n, _ in self.calls], ["erp_my_rfqs"])

	def test_responses_are_copied_and_lowest_marked(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0, 1.0), _resp("r2", "Tema Wholesale", 1.5)]
		self.assertEqual(rr.sync([self.rfq.name]), 2)
		got = self._responses()
		osu, tema = got["Osu Pharmacy"], got["Tema Wholesale"]
		self.assertEqual((osu.status, osu.currency, osu.grand_total, osu.lines_quoted, osu.lines_asked), ("Submitted", RUN["currency"], 45, 2, 3))
		amox, pcm = osu.lines
		self.assertEqual((amox.rfq_item, amox.item_code, amox.product_name), (self.rfq.items[0].name, "_RXS-AMOX", "Amoxicillin 500mg Capsules"))
		self.assertEqual((pcm.rfq_item, pcm.offered_alternative, pcm.alternative), (self.rfq.items[1].name, 1, "Panadol 500mg"))
		self.assertEqual((amox.is_lowest, pcm.is_lowest, tema.lines[0].is_lowest), (0, 1, 1))
		self.assertEqual([(c.cost_type, c.required) for c in osu.costs], [("Delivery", 1), ("Insurance", 0)])
		self.rfq.reload()
		self.assertEqual(self.rfq.rx_pharmily_response_count, 2)
		# the sender hears of it
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": BUYER, "document_name": self.rfq.name}))
		# read again, nothing new and nothing rewritten
		modified = osu.modified
		self.assertEqual(rr.sync([self.rfq.name]), 0)
		self.assertEqual(frappe.db.get_value(rr.RESPONSE, osu.name, "modified"), modified)

	def test_rfq_status_follows(self):
		self.remote.update(status="expired")
		rr.sync([self.rfq.name])
		self.assertEqual(frappe.db.get_value(rs.RFQ, self.rfq.name, "rx_pharmily_rxrfq_status"), "Expired")
		self.remote.update(is_removed=True)
		rr.sync([self.rfq.name])
		self.assertEqual(frappe.db.get_value(rs.RFQ, self.rfq.name, "rx_pharmily_rxrfq_status"), "Removed")

	def test_poll_reads_only_live_ones(self):
		rr.poll()
		self.assertTrue(any(self.rxrfq in a["p_ids"] for n, a in self.calls))
		self.calls.clear()
		self.rfq.db_set("rx_pharmily_rxrfq_status", "Cancelled")
		rr.poll()
		self.assertFalse(any(self.rxrfq in a["p_ids"] for n, a in self.calls))

	def test_withdrawn_when_gone(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0)]
		rr.sync([self.rfq.name])
		self.remote["responses"] = []
		rr.sync([self.rfq.name])
		self.assertEqual(self._responses()["Osu Pharmacy"].status, "Withdrawn")

	# ---- Make Supplier Quotation --------------------------------------------------------------

	def test_make_supplier_quotation(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0, 1.0)]
		rr.sync([self.rfq.name])
		resp = self._responses()["Osu Pharmacy"]
		frappe.set_user(BUYER)
		name = rr.make_supplier_quotation(resp.name)
		frappe.set_user("Administrator")
		sq = frappe.get_doc("Supplier Quotation", name)
		self.assertEqual(sq.docstatus, 0)
		self.assertEqual(frappe.db.get_value("Supplier", sq.supplier, "rx_pharmily_facility_id"), f"fac-{RUN['k']}-r1")
		self.assertEqual([(i.item_code, i.qty, i.rate, i.request_for_quotation, i.request_for_quotation_item) for i in sq.items],
			[("_RXS-AMOX", 10, 2.0, self.rfq.name, self.rfq.items[0].name), ("_RXS-PCM", 5, 1.0, self.rfq.name, self.rfq.items[1].name)])
		self.assertIn("Panadol", sq.items[1].description)
		self.assertIn("30 days", sq.terms)
		self.assertIn("Transit cover", sq.terms)  # the optional cost is a note
		if rr._charge_account(sq.company):
			self.assertEqual([(t.charge_type, t.tax_amount) for t in sq.taxes], [("Actual", 20)])
		resp.reload()
		self.assertEqual((resp.supplier, resp.supplier_quotation), (sq.supplier, name))
		self.rfq.reload()
		self.assertIn(sq.supplier, [(s.supplier) for s in self.rfq.suppliers if not s.send_email])
		# once: asked again, the same quote
		self.assertEqual(rr.make_supplier_quotation(resp.name), name)

	def test_same_name_supplier_is_linked_not_duplicated(self):
		_supplier("Osu Pharmacy")
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0)]
		rr.sync([self.rfq.name])
		sq = frappe.get_doc("Supplier Quotation", rr.make_supplier_quotation(self._responses()["Osu Pharmacy"].name))
		self.assertEqual(sq.supplier, "Osu Pharmacy")
		self.assertEqual(frappe.db.get_value("Supplier", "Osu Pharmacy", "rx_pharmily_facility_id"), f"fac-{RUN['k']}-r1")

	def test_nobody_cant_make_a_quote(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0)]
		rr.sync([self.rfq.name])
		frappe.set_user(NOBODY)
		with self.assertRaises(frappe.PermissionError):
			rr.make_supplier_quotation(self._responses()["Osu Pharmacy"].name)

	def test_edited_response_updates_a_draft_and_flags_a_submitted_quote(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0)]
		rr.sync([self.rfq.name])
		resp = self._responses()["Osu Pharmacy"]
		name = rr.make_supplier_quotation(resp.name)
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 1.8)]
		rr.sync([self.rfq.name])
		self.assertEqual(frappe.get_doc("Supplier Quotation", name).items[0].rate, 1.8)
		# only an award moved: the status and contacts aren't an edit
		sq = frappe.get_doc("Supplier Quotation", name)
		sq.submit()
		awarded = _resp("r1", "Osu Pharmacy", 1.8, status="accepted")
		awarded["facility"]["phone"] = "0244"
		self.remote["responses"] = [awarded]
		rr.sync([self.rfq.name])
		resp.reload()
		self.assertEqual((resp.status, resp.facility_phone, resp.changed_on_rxpharmily), ("Accepted", "0244", 0))
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 1.6, status="accepted")]
		rr.sync([self.rfq.name])
		resp.reload()
		self.assertEqual(resp.changed_on_rxpharmily, 1)
		self.assertEqual(frappe.get_doc("Supplier Quotation", name).items[0].rate, 1.8)

	def test_responses_for_the_form(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0, 1.0), _resp("r2", "Tema Wholesale", 1.5)]
		rr.sync([self.rfq.name])
		got = rr.responses(self.rfq.name)
		self.assertEqual([r["facility_name"] for r in got["responses"]], ["Tema Wholesale", "Osu Pharmacy"])
		self.assertTrue(got["can_act"])
		self.assertEqual(len(got["responses"][1]["lines"]), 2)
