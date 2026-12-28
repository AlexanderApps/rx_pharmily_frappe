"""rx_pharmily's surface for Rx UI (rx_pharmily.ui_api) stays as recorded: every name there,
each callable's parameters, and the endpoints rx_ui's pages call still whitelisted.

A failure here means a change rx_ui would feel. If it's intended: bump ui_api.CONTRACT,
update the record below to match, and raise rx_ui's compat minimum for rx_pharmily.
bench --site <test-site> run-tests --module rx_pharmily.tests.test_ui_api
"""

import inspect
import unittest

import frappe

from rx_pharmily import ui_api

CONTRACT = 1
# name -> its signature as inspect prints it ("const" for a value)
RECORD = {
	'RFQ_KINDS': 'const',
	'ask_act': "(name: 'str', action: 'str', response_id: 'str | None' = None) -> 'str'",
	'ask_defaults': "(source_doctype: 'str | None' = None, source_name: 'str | None' = None) -> 'dict'",
	'ask_mediscope': "(product: 'str', comment: 'str | None' = None, deadline: 'str | None' = None, visibility: 'str' = 'All', item: 'str | None' = None, source_doctype: 'str | None' = None, source_name: 'str | None' = None, branch: 'str | None' = None, pos_profile: 'str | None' = None, image: 'str | None' = None) -> 'str'",
	'ask_refresh': "(name: 'str') -> 'int'",
	'asks_badge': "(user: 'str | None' = None) -> 'dict | None'",
	'can_ask': "(user: 'str | None' = None) -> 'bool'",
	'can_respond': "(user: 'str | None' = None) -> 'bool'",
	'list_rfqs': "(kind: 'str') -> 'list[dict]'",
	'mediscope_badge': "(user: 'str | None' = None) -> 'dict | None'",
	'mediscope_offer': "(item_code: 'str') -> 'dict'",
	'mediscope_requests': "() -> 'dict'",
	'mediscope_respond': "(request_id: 'str', availability: 'str', where: 'str', cost: 'float', comment: 'str | None' = None, item_code: 'str | None' = None, code: 'str | None' = None, product: 'str | None' = None, requester: 'str | None' = None, deadline: 'str | None' = None) -> 'dict'",
	'my_asks': "(limit: 'int' = 40) -> 'list[dict]'",
	'rfq_create': "(kind: 'str', rfq_id: 'str', lines: 'str | list') -> 'str'",
	'rfq_preview': "(kind: 'str', rfq_id: 'str') -> 'dict'",
	'send_quotation': "(name: 'str') -> 'dict'",
	'state': "() -> 'dict'",
	'SETTINGS_DESK': 'const',
	'SETTINGS_DOCTYPE': 'const',
	'SETTINGS_SECTIONS': 'const',
	'settings_connection': "() -> 'dict'",
	'switched_on': '() -> bool',
}
# called from rx_ui's pages: must stay whitelisted
ENDPOINTS = {
	'ask_act',
	'ask_defaults',
	'ask_mediscope',
	'ask_refresh',
	'list_rfqs',
	'mediscope_offer',
	'mediscope_requests',
	'mediscope_respond',
	'my_asks',
	'rfq_create',
	'rfq_preview',
	'send_quotation',
	'state',
}


class TestUiApi(unittest.TestCase):
	def test_contract(self):
		self.assertEqual(ui_api.CONTRACT, CONTRACT, "ui_api.CONTRACT changed: update the record and rx_ui's compat")

	def test_every_name_and_signature(self):
		for name, sig in RECORD.items():
			with self.subTest(name=name):
				self.assertTrue(hasattr(ui_api, name), f"{name} is gone from rx_pharmily.ui_api")
				v = getattr(ui_api, name)
				self.assertEqual("const" if not callable(v) else str(inspect.signature(v)), sig, f"{name} changed shape")

	def test_endpoints_whitelisted(self):
		for name in ENDPOINTS:
			with self.subTest(name=name):
				self.assertIn(getattr(ui_api, name), frappe.whitelisted, f"{name} is no longer callable from rx_ui's pages")

	def test_nothing_new_unrecorded(self):
		have = {n for n in dir(ui_api) if not n.startswith("_") and n not in ("annotations", "CONTRACT") and not inspect.ismodule(getattr(ui_api, n))}
		self.assertEqual(have - set(RECORD), set(), "new names in ui_api: record them")
