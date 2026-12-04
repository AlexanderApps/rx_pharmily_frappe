"""RxPharmily unreachable or refusing: a sentence for the person, never a traceback.
bench --site <test-site> run-tests --module rx_pharmily.tests.test_client
"""

from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from rx_pharmily import client


def _resp(status, body=None):
	r = MagicMock()
	r.status_code = status
	r.json.return_value = body or {}
	r.content = b"{}" if body is not None else b""
	return r


class TestClientErrors(IntegrationTestCase):
	def setUp(self):
		frappe.local.message_log = []

	def _rpc(self, side_effect):
		with patch("rx_pharmily.client.requests.post", side_effect=side_effect):
			return client.rpc("erp_open_mediscope", token="t")

	def test_no_internet(self):
		for exc in (requests.ConnectionError("Failed to resolve 'x.supabase.co'"), requests.Timeout()):
			with self.assertRaises(client.Offline) as got:
				self._rpc(exc)
			self.assertIn("Can't reach RxPharmily", str(got.exception))
			self.assertNotIn("supabase", str(got.exception))  # no host names or pool internals
			self.assertIsInstance(got.exception, frappe.ValidationError)  # a message, not a 500

	def test_rxpharmily_down(self):
		with self.assertRaises(client.Offline) as got:
			self._rpc([_resp(503)])
		self.assertIn("HTTP 503", str(got.exception))

	def test_refused_says_why(self):
		with self.assertRaises(client.RxPharmilyError) as got:
			self._rpc([_resp(400, {"message": "This MediScope request is closed (fulfilled)."})])
		self.assertNotIsInstance(got.exception, client.Offline)
		self.assertEqual(str(got.exception), "This MediScope request is closed (fulfilled).")

	def test_background_poll_stays_quiet_offline(self):
		from rx_pharmily import mediscope_ask

		s = frappe.get_single(client.SETTINGS)
		s.update({"status": "Connected", "mediscope_enabled": 1})
		s.save()
		frappe.clear_document_cache(client.SETTINGS, client.SETTINGS)
		before = frappe.db.count("Error Log")
		with patch("rx_pharmily.mediscope_ask.sync", side_effect=client.Offline("offline")):
			mediscope_ask.poll()  # no exception, nothing logged
		self.assertEqual(frappe.db.count("Error Log"), before)
