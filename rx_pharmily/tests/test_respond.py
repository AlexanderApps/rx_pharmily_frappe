"""Send to RxPharmily, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_respond
"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from rx_pharmily import respond, rfqs
from rx_pharmily.tests.test_rfqs import PRODUCT, TestGetFromRxPharmily, _rfq


class TestSendToRxPharmily(TestGetFromRxPharmily):
	def setUp(self):
		super().setUp()
		# the RFQ asks in single units (Nos); the pharmacy quotes boxes of 28
		self.feed["erp_open_rfqs"] = [
			_rfq(
				"r-units",
				"RFQ-9",
				[{"id": "li-9", "quantity": 280, "uom": "Nos", "allow_alternatives": False, "product": PRODUCT}],
			)
		]
		self.sent = []

		def rpc(name, args=None, token=None):
			if name == "erp_submit_response":
				self.sent.append(args)
				return {"response_id": "resp-1", "replaced": len(self.sent) > 1, "lines": 1, "grand_total": 1400}
			return self.feed[name]

		self.rpc.stop()
		self.rpc = patch("rx_pharmily.client.rpc", side_effect=rpc)
		self.rpc.start()
		# the quotation needs a company with a default selling setup; submit it
		name = rfqs.create(
			"open", "r-units", [{"rfq_item_id": "li-9", "item_code": "_RXQ-AML", "qty": 10, "uom": "Box", "rate": 140}]
		)
		self.q = frappe.get_doc("Quotation", name)
		self.q.valid_till = add_days(nowdate(), 5)
		self.q.save()
		self.q.submit()

	def test_sends_in_the_rfq_units(self):
		self.assertEqual(self.q.items[0].rx_pharmily_rfq_uom, "Nos")
		got = respond.send_quotation(self.q.name)
		self.assertEqual(got["response_id"], "resp-1")
		p = self.sent[0]["p_response"]
		line = p["items"][0]
		self.assertEqual(
			(line["rfq_item_id"], line["quantity"], line["rate"], line["units_per_pack"]), ("li-9", 280, 5, 28)
		)
		self.assertEqual((p["currency"], p["estimated_delivery_date"]), ("GHS", str(self.q.rx_pharmily_delivery_date)))
		self.q.reload()
		self.assertEqual(self.q.rx_pharmily_response_id, "resp-1")
		self.assertTrue(self.q.rx_pharmily_sent_on)

	def test_draft_or_foreign_quotations_are_refused(self):
		self.q.cancel()
		self.assertRaises(frappe.ValidationError, respond.send_quotation, self.q.name)

	def test_unit_the_item_lacks(self):
		self.q.items[0].rx_pharmily_rfq_uom = "Strip"
		self.assertRaises(frappe.ValidationError, respond.payload, self.q)

	def test_charges_become_costs(self):
		c = respond._cost(
			frappe._dict(description="Delivery to Tema", account_head="Freight", tax_amount_after_discount_amount=50)
		)
		self.assertEqual((c["cost_type"], c["amount"], c["is_required"]), ("delivery", 50, True))
		self.assertEqual(
			respond._cost(frappe._dict(description="VAT 15%", tax_amount_after_discount_amount=9))["cost_type"], "tax"
		)

	# the parent's tests run here too; they don't need repeating
	test_open_rfq_to_quotation = test_award_to_sales_order_uses_the_offered_item = test_remembered_item_ranks_first = (
		None
	)
	test_award_fills_in_missing_contacts = test_award_keeps_contacts_already_there = None
	test_bad_contact_never_stops_the_sales_order = None
