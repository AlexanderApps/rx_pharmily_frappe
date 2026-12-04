"""RxPharmily on the POS: which tabs the panel shows.
bench --site <test-site> run-tests --module rx_pharmily.tests.test_pos
"""

import frappe
from frappe.tests import IntegrationTestCase

from rx_pharmily import client, pos

CASHIER = "rxp-pos-cashier@example.com"


class TestPOSPanel(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("User", CASHIER):
			frappe.get_doc({"doctype": "User", "email": CASHIER, "first_name": "Cash", "send_welcome_email": 0,
				"roles": [{"role": "Sales User"}]}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def _settings(self, **values):
		s = frappe.get_single(client.SETTINGS)
		s.update(values)
		s.set("mediscope_roles", [])
		s.set("mediscope_ask_roles", [])
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)

	def test_not_connected_shows_nothing(self):
		self._settings(status="Not connected", mediscope_enabled=1)
		out = pos.state()
		self.assertFalse(out["connected"])
		self.assertFalse(out["show"])

	def test_tabs_follow_permissions(self):
		self._settings(status="Connected", facility_id="f1", facility_name="_Test Pharmacy", mediscope_enabled=1)
		admin = pos.state()
		self.assertTrue(admin["answer"] and admin["ask"] and admin["rfqs"] and admin["show"])
		frappe.set_user(CASHIER)  # Sales User: asks and quotes, doesn't answer (stock roles do)
		out = pos.state()
		self.assertEqual((out["answer"], out["ask"], out["rfqs"]), (False, True, True))
		frappe.set_user("Administrator")
		self._settings(status="Connected", mediscope_enabled=0)
		frappe.set_user(CASHIER)
		out = pos.state()
		self.assertEqual((out["answer"], out["ask"], out["rfqs"]), (False, False, True))  # RxRFQs don't need MediScope
