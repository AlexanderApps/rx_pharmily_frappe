"""The whole buying flow against a pretend RxPharmily that keeps its own state:
send an RFQ (one line matched, one asked for) → two facilities respond → the asked-for
product is approved but can't be added after a response → award → Purchase Order.
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfq_flow
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime, today

from rx_pharmily import client, rfq_actions as ra, rfq_formulary as rf, rfq_responses as rr, rfq_send as rs
from rx_pharmily.tests.test_rfq_send import BUYER, _item


class FakeRxPharmily:
	"""Just enough of the erp_* functions, holding RxRFQs, responses and formulary requests."""

	def __init__(self, currency):
		self.currency = currency
		self.rfqs, self.requests, self.remembered = {}, {}, {}
		self.k = frappe.generate_hash(length=6)

	def __call__(self, name, args=None, token=None):
		return getattr(self, name)(**(args or {}))

	def erp_suggest_products(self, p_lines):
		out = []
		for line in p_lines:
			hit = "amox" in (line.get("name") or "").lower()
			out.append({"key": line["key"], "candidates": [{"id": "p-amox", "name": "Amoxicillin 500mg Capsules", "confidence": 95, "why": []}] if hit else []})
		return out

	def erp_request_formulary(self, p_request):
		out = []
		for line in p_request["lines"]:
			i = f"fr-{self.k}-{len(self.requests)}"
			self.requests[i] = {"status": "pending", "product_name": line["product_name"]}
			out.append({"key": line["key"], "id": i, "status": "pending", "existing": False})
		return out

	def erp_create_rfq(self, p_rfq):
		i = f"rxrfq-{self.k}-{len(self.rfqs)}"
		ids = [f"{i}-item-{n}" for n, _ in enumerate(p_rfq["items"])]
		self.rfqs[i] = {"id": i, "code": f"RFQ-{self.k}", "status": "published", "deadline": p_rfq["deadline"], "is_removed": False,
			"items": [{"id": x, "product_id": it["product_id"], "quantity": it["quantity"], "product_name": it["product_id"]} for x, it in zip(ids, p_rfq["items"])],
			"responses": [], "awarded_response_id": None}
		return {"id": i, "code": f"RFQ-{self.k}", "status": "published", "existing": False, "item_ids": ids}

	def record_quote_choices(self, p_facility_id, p_choices):
		for c in p_choices:
			self.remembered[c["item_key"]] = c["product_id"]

	def erp_my_rfqs(self, p_ids):
		return [frappe._dict(self.rfqs[i]).copy() for i in p_ids if i in self.rfqs]

	def erp_formulary_status(self, p_ids):
		return [{"id": i, **self.requests[i]} for i in p_ids if i in self.requests]

	def erp_add_rfq_items(self, p_rfq_id, p_items):
		if self.rfqs[p_rfq_id]["responses"]:
			client._fail("A facility has already responded; send the new lines as a new RFQ.")
		raise AssertionError("ERPNext should have refused first")

	def erp_rfq_action(self, p_rfq_id, p_action, p_response_id=None, p_deadline=None):
		r = self.rfqs[p_rfq_id]
		assert p_action == "award" and r["status"] in ("published", "expired", "closed")
		r.update(status="awarded", awarded_response_id=p_response_id)
		for x in r["responses"]:
			x["status"] = "accepted" if x["id"] == p_response_id else "rejected"
		return {"id": p_rfq_id, "status": "awarded"}

	# what facilities do in the app
	def respond(self, rfq_id, who, rate):
		r = self.rfqs[rfq_id]
		item = r["items"][0]
		amount = rate * item["quantity"]
		r["responses"].append({"id": f"{rfq_id}-{who}", "status": "submitted", "currency": self.currency,
			"facility": {"id": f"fac-{self.k}-{who}", "name": f"{who} {self.k}"},
			"lines": [{"rfq_item_id": item["id"], "product_id": item["product_id"], "quantity": item["quantity"], "rate": rate, "amount": amount}],
			"costs": [], "total_items_amount": amount, "grand_total": amount, "quote_valid_until": str(add_days(today(), 10)),
			"estimated_delivery_date": str(add_days(today(), 6)), "submitted_at": "2027-01-01T10:00:00+00:00"})


class TestRFQFlow(IntegrationTestCase):
	def test_send_respond_award_order(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", BUYER):
			frappe.get_doc({"doctype": "User", "email": BUYER, "first_name": "RFQ", "send_welcome_email": 0,
				"roles": [{"role": "Purchase Manager"}, {"role": "Purchase User"}]}).insert(ignore_permissions=True)
		s = frappe.get_single(client.SETTINGS)
		s.update({"status": "Connected", "facility_id": "f-buyer"})
		s.set("rxrfq_send_roles", [])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		rs.ensure_placeholder_supplier()
		company = frappe.db.get_value("Company", {}, "name")
		rx = FakeRxPharmily(frappe.db.get_value("Company", company, "default_currency"))

		with patch.object(client, "rpc", side_effect=rx):
			frappe.set_user(BUYER)
			wh = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")
			rfq = frappe.get_doc({"doctype": rs.RFQ, "company": company, "transaction_date": today(), "schedule_date": add_days(today(), 14),
				"message_for_supplier": "January order", "suppliers": [{"supplier": rs.placeholder_name(), "send_email": 1}],
				"items": [{"item_code": _item(c, n), "item_name": n, "qty": q, "uom": "Nos", "conversion_factor": 1,
					"schedule_date": add_days(today(), 14), "warehouse": wh} for c, n, q in (("_RXS-AMOX", "Amoxil 500 mg capsules", 10), ("_RXS-ZZ", "Zzyzx cream 20g", 2))]})
			rfq.insert()
			rfq.submit()

			# 1. send: amoxicillin matched, the cream asked for
			d = rs.defaults(rfq.name)
			sent = rs.send(rfq.name, {"deadline": str(add_days(now_datetime(), 3))[:16], "delivery_date": str(add_days(today(), 10)), "scope": "All",
				"lines": [{"row": l["row"], "product_id": l["chosen"], "request_formulary": 1} for l in d["lines"]]})
			self.assertEqual((sent["sent"], sent["formulary"]), (1, 1))
			rxrfq = next(iter(rx.rfqs))

			# 2. two facilities respond; the hourly poll brings them in
			rx.respond(rxrfq, "Osu", 2.0)
			rx.respond(rxrfq, "Tema", 1.8)
			frappe.set_user("Administrator")
			rr.poll()
			frappe.set_user(BUYER)
			got = rr.responses(rfq.name)
			self.assertEqual([r["facility_name"].split()[0] for r in got["responses"]], ["Tema", "Osu"])
			self.assertTrue(got["can_award"])

			# 3. the cream is approved: linked and remembered, but too late for this RxRFQ
			rx.requests[next(iter(rx.requests))].update(status="approved", product={"id": "p-zz", "name": "Zzyzx Cream 20g"})
			self.assertEqual(rr.refresh(rfq.name)["decided"], 1)
			self.assertEqual(rx.remembered["_RXS-ZZ"], "p-zz")
			self.assertEqual(rs.status(rfq.name)["addable"], 0)
			with self.assertRaisesRegex(frappe.ValidationError, "already responded"):
				rf.add_to_rxrfq(rfq.name)

			# 4. award the cheaper one, 5. order from it
			tema = got["responses"][0]["name"]
			ra.award(tema)
			rfq.reload()
			self.assertEqual((rfq.rx_pharmily_rxrfq_status, rfq.rx_pharmily_awarded_response), ("Awarded", tema))
			po = frappe.get_doc("Purchase Order", ra.make_purchase_order(tema))
			self.assertEqual([(i.item_code, i.qty, i.rate) for i in po.items], [("_RXS-AMOX", 10, 1.8)])
			self.assertEqual(po.supplier, frappe.db.get_value(rr.RESPONSE, tema, "supplier"))
			self.assertEqual(frappe.db.get_value("Supplier", po.supplier, "rx_pharmily_facility_id"), f"fac-{rx.k}-Tema")
		frappe.set_user("Administrator")
