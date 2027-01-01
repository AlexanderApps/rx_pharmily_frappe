"""Formulary follow-up for RFQ lines that weren't on RxPharmily, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfq_formulary
"""

import frappe

from rx_pharmily import rfq_formulary as rf, rfq_responses as rr, rfq_send as rs
from rx_pharmily.tests.test_rfq_responses import BUYER, RFQBase, RUN


class TestRFQFormulary(RFQBase):
	def setUp(self):
		super().setUp()
		self.requests = {}
		self.patch.stop()
		from unittest.mock import patch

		from rx_pharmily import client

		def rpc(name, args=None, token=None):
			self.calls.append((name, args))
			if name == "erp_formulary_status":
				return [{"id": i, **self.requests[i]} for i in args["p_ids"] if i in self.requests]
			if name == "record_quote_choices":
				return None
			if name == "erp_add_rfq_items":
				assert args["p_rfq_id"] == self.rxrfq
				return {"id": self.rxrfq, "item_ids": [f"new-{n}" for n, _ in enumerate(args["p_items"])]}
			if name == "erp_my_rfqs":
				return []
			raise AssertionError(name)

		self.patch = patch.object(client, "rpc", side_effect=rpc)
		self.patch.start()
		# the second line went to the formulary instead of the RxRFQ
		self.fr = f"fr-{RUN['k']}"
		row = self.rfq.items[1]
		frappe.db.set_value(rs.RFQ_ITEM, row.name, {"rx_pharmily_line_status": rs.LINE_FORMULARY, "rx_pharmily_formulary_id": self.fr,
			"rx_pharmily_product_id": None})
		self.row = row.name

	def _line(self):
		return frappe.db.get_value(rs.RFQ_ITEM, self.row, ["rx_pharmily_line_status", "rx_pharmily_product_id", "rx_pharmily_rfq_item_id"])

	def test_still_pending(self):
		self.requests[self.fr] = {"status": "pending"}
		self.assertEqual(rf.sync([self.rfq.name]), 0)
		self.assertEqual(self._line()[0], rs.LINE_FORMULARY)
		self.assertEqual(rs.status(self.rfq.name)["waiting"], 1)

	def test_approved_links_remembers_and_tells(self):
		self.requests[self.fr] = {"status": "approved", "product": {"id": "p-new", "name": "Paracetamol 500mg Tablets"}}
		self.assertEqual(rf.sync(), 1)
		self.assertEqual(self._line()[:2], (rf.LINE_ADDED, "p-new"))
		remembered = next(a for n, a in self.calls if n == "record_quote_choices")
		self.assertEqual(remembered["p_choices"], [{"product_id": "p-new", "item_key": "_RXS-PCM"}])
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": BUYER, "document_name": self.rfq.name, "subject": ("like", "%added to RxPharmily%")}))
		self.assertEqual(rs.status(self.rfq.name)["addable"], 1)

	def test_rejected_says_why(self):
		self.requests[self.fr] = {"status": "rejected", "review_comment": "Not registered with the FDA"}
		rf.sync([self.rfq.name])
		self.assertEqual(self._line()[0], rf.LINE_REJECTED)
		self.assertTrue(frappe.db.exists("Comment", {"reference_name": self.rfq.name, "content": ("like", "%Not registered with the FDA%")}))

	def test_add_to_rxrfq(self):
		self.requests[self.fr] = {"status": "approved", "product": {"id": "p-new", "name": "Paracetamol 500mg Tablets"}}
		rf.sync([self.rfq.name])
		self.assertEqual(rf.add_to_rxrfq(self.rfq.name), 1)
		add = next(a for n, a in self.calls if n == "erp_add_rfq_items")
		self.assertEqual([(i["product_id"], i["quantity"]) for i in add["p_items"]], [("p-new", 5)])
		self.assertEqual(self._line(), (rs.LINE_SENT, "p-new", "new-0"))
		self.assertEqual(rs.status(self.rfq.name)["addable"], 0)
		with self.assertRaisesRegex(frappe.ValidationError, "No lines"):
			rf.add_to_rxrfq(self.rfq.name)

	def test_not_after_a_response(self):
		self.requests[self.fr] = {"status": "approved", "product": {"id": "p-new", "name": "Paracetamol 500mg Tablets"}}
		rf.sync([self.rfq.name])
		self.rfq.db_set("rx_pharmily_response_count", 1)
		self.assertEqual(rs.status(self.rfq.name)["addable"], 0)
		with self.assertRaisesRegex(frappe.ValidationError, "already responded"):
			rf.add_to_rxrfq(self.rfq.name)

	def test_poll_reads_waiting_requests(self):
		self.requests[self.fr] = {"status": "pending"}
		rr.poll()
		self.assertTrue(any(n == "erp_formulary_status" and self.fr in a["p_ids"] for n, a in self.calls))
