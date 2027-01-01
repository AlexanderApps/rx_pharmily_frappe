"""Switched off in Rx Setup Settings → Features, RxPharmily shows and does nothing: no desk
fields or filters, no POS panel, no tiles, no background jobs; its records are kept.
bench --site <test-site> run-tests --module rx_pharmily.tests.test_switch
"""

import unittest
from unittest.mock import patch

import frappe

from rx_pharmily import config, install, mediscope, mediscope_ask, pos, rfq_responses, rfqs, sync


def field(dt, fieldname, prop):
	return frappe.db.get_value("Custom Field", {"dt": dt, "fieldname": fieldname}, prop)


@unittest.skipUnless("rx_setup" in frappe.get_installed_apps(), "rx_setup not installed")
class TestSwitch(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.was = frappe.db.get_single_value("Rx Setup Settings", "feature_rxpharmily")

	def tearDown(self):
		frappe.db.rollback()
		install.apply_switch()  # fields back as the site has them
		frappe.db.commit()

	def switch(self, on: int):
		frappe.db.set_single_value("Rx Setup Settings", "feature_rxpharmily", on)
		install.apply_switch()

	def test_follows_rx_setup(self):
		self.switch(0)
		self.assertFalse(config.switched_on())
		self.switch(1)
		self.assertTrue(config.switched_on())

	def test_off_hides_the_desk_fields_and_filters(self):
		self.switch(0)
		self.assertEqual(field("Quotation", "rx_pharmily_rfq", "in_standard_filter"), 0)
		self.assertEqual(field("Sales Order", "rx_pharmily_rfq", "in_standard_filter"), 0)
		self.assertEqual(field("Item", install.SHARE, "hidden"), 1)
		self.assertEqual(field("Customer", "rx_pharmily_facility_id", "hidden"), 1)
		self.assertEqual(field("Request for Quotation", "rx_pharmily_responses_section", "hidden"), 1)
		self.assertEqual(field("Request for Quotation Item", "rx_pharmily_line_status", "hidden"), 1)
		self.switch(1)
		self.assertEqual(field("Request for Quotation", "rx_pharmily_responses_section", "hidden"), 0)
		self.assertEqual(field("Quotation", "rx_pharmily_rfq", "in_standard_filter"), 1)
		self.assertEqual(field("Item", install.SHARE, "hidden"), 0)

	def test_off_shows_and_does_nothing(self):
		self.switch(0)
		connected = frappe._dict(status="Connected", enabled=1, price_list="x", facility_id="f", mediscope_enabled=1, facility_name="F")
		with patch("rx_pharmily.client.settings", return_value=connected):
			self.assertFalse(pos.state()["show"])
			self.assertFalse(mediscope.show_tile())
			self.assertFalse(mediscope_ask.show_tile())
			self.assertIsNone(sync._ready())
			with self.assertRaises(frappe.ValidationError):
				rfqs.list_rfqs("open")
			boot = frappe._dict()
			mediscope_ask.boot_session(boot)
			self.assertEqual((boot.rx_pharmily_on, boot.rx_pharmily_mediscope), (False, False))
			with patch("rx_pharmily.client.rpc") as rpc:
				mediscope.refresh_badge()
				mediscope_ask.poll()
				rfq_responses.poll()
				rpc.assert_not_called()

	def test_settings_save_applies_it(self):
		frappe.db.set_single_value("Rx Setup Settings", "feature_rxpharmily", 0)  # as the form saves it
		install.on_settings_saved(frappe.get_single("Rx Setup Settings"))
		self.assertEqual(field("Quotation", "rx_pharmily_rfq", "in_standard_filter"), 0)
