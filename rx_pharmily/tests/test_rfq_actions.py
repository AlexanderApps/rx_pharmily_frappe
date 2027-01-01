"""Award, close, cancel, extend and Make Purchase Order, with RxPharmily (HTTP) mocked:
bench --site <test-site> run-tests --module rx_pharmily.tests.test_rfq_actions
"""

import frappe
from frappe.utils import add_days, now_datetime

from rx_pharmily import rfq_actions as ra, rfq_responses as rr, rfq_send as rs
from rx_pharmily.tests.test_rfq_responses import NOBODY, RFQBase, RUN, _resp


class TestRFQActions(RFQBase):
	def _two(self):
		self.remote["responses"] = [_resp("r1", "Osu Pharmacy", 2.0, 1.0), _resp("r2", "Tema Wholesale", 1.5)]
		rr.sync([self.rfq.name])
		return self._responses()

	def _status(self):
		return frappe.db.get_value(rs.RFQ, self.rfq.name, "rx_pharmily_rxrfq_status")

	def test_award(self):
		got = self._two()
		ra.award(got["Tema Wholesale"].name)
		award = next(a for n, a in self.calls if n == "erp_rfq_action")
		self.assertEqual((award["p_action"], award["p_response_id"]), ("award", f"{RUN['k']}-r2"))
		self.assertEqual(self._status(), "Awarded")
		self.assertEqual(frappe.db.get_value(rs.RFQ, self.rfq.name, "rx_pharmily_awarded_response"), got["Tema Wholesale"].name)
		got = self._responses()
		self.assertEqual((got["Tema Wholesale"].status, got["Osu Pharmacy"].status), ("Accepted", "Rejected"))
		# once
		with self.assertRaisesRegex(frappe.ValidationError, "Already awarded"):
			ra.award(got["Osu Pharmacy"].name)
		self.assertFalse(rr.responses(self.rfq.name)["can_award"])

	def test_award_made_in_the_app_is_picked_up(self):
		got = self._two()
		self.remote.update(status="awarded", awarded_response_id=f"{RUN['k']}-r1")
		rr.sync([self.rfq.name])
		self.assertEqual(frappe.db.get_value(rs.RFQ, self.rfq.name, "rx_pharmily_awarded_response"), got["Osu Pharmacy"].name)

	def test_close_extend_cancel(self):
		ra.close(self.rfq.name)
		self.assertEqual(self._status(), "Closed")
		with self.assertRaisesRegex(frappe.ValidationError, "can't be closed"):
			ra.close(self.rfq.name)
		with self.assertRaisesRegex(frappe.ValidationError, "future"):
			ra.extend(self.rfq.name, str(add_days(now_datetime(), -1)))
		ra.extend(self.rfq.name, str(add_days(now_datetime(), 2))[:19])
		self.assertEqual(self._status(), "Published")
		ext = [a for n, a in self.calls if n == "erp_rfq_action"][-1]
		self.assertRegex(ext["p_deadline"], r"[+-]\d\d:\d\d$")  # sent with its offset
		ra.cancel(self.rfq.name)
		self.assertEqual(self._status(), "Cancelled")
		self.assertTrue(rs.status(self.rfq.name)["sendable"])  # can be sent again
		with self.assertRaisesRegex(frappe.ValidationError, "can't be cancelled"):
			ra.cancel(self.rfq.name)

	def test_nobody_cant_act(self):
		frappe.set_user(NOBODY)
		with self.assertRaises(frappe.PermissionError):
			ra.close(self.rfq.name)

	def test_purchase_order_from_the_awarded_response(self):
		got = self._two()
		with self.assertRaisesRegex(frappe.ValidationError, "Award it first"):
			ra.make_purchase_order(got["Osu Pharmacy"].name)
		ra.award(got["Osu Pharmacy"].name)
		po_name = ra.make_purchase_order(got["Osu Pharmacy"].name)
		po = frappe.get_doc("Purchase Order", po_name)
		self.assertEqual(po.docstatus, 0)
		resp = frappe.get_doc(rr.RESPONSE, got["Osu Pharmacy"].name)
		self.assertEqual((resp.purchase_order, frappe.db.get_value("Supplier Quotation", resp.supplier_quotation, "docstatus")), (po_name, 1))
		self.assertEqual(po.supplier, resp.supplier)
		self.assertEqual([(i.item_code, i.qty, i.rate, i.supplier_quotation) for i in po.items],
			[("_RXS-AMOX", 10, 2.0, resp.supplier_quotation), ("_RXS-PCM", 5, 1.0, resp.supplier_quotation)])
		self.assertTrue(all(str(i.schedule_date) == str(resp.estimated_delivery_date) for i in po.items))
		# once
		self.assertEqual(ra.make_purchase_order(resp.name), po_name)
