"""What Rx UI may rely on in rx_pharmily: the one surface rx_ui imports or calls.

rx_ui (the /rx app, RxPharm Plus) imports from here only, and its pages call the endpoints
here only (`rx_pharmily.ui_api.<name>`). Anything else in rx_pharmily may change without
notice. A change here that breaks a caller (a name gone or renamed, a parameter dropped or
reordered, an endpoint no longer whitelisted) bumps CONTRACT, and rx_ui's compat check names
the version it needs. tests/test_ui_api.py records every name and signature.

Connecting, price sharing and the settings stay on the desk (RxPharmily Settings). The
rules (who may answer or ask, what is sent) stay where they are.
"""

from __future__ import annotations

# ruff: noqa: F401 -- re-exports
CONTRACT = 1

# ---- connected? who gets what (the POS panel's own answer) --------------------------------
from rx_pharmily.pos import state

# ---- MediScope: answering other facilities' requests (whitelisted) ---------------------------
from rx_pharmily.mediscope import badge as mediscope_badge
from rx_pharmily.mediscope import can_respond
from rx_pharmily.mediscope import offer as mediscope_offer
from rx_pharmily.mediscope import requests as mediscope_requests
from rx_pharmily.mediscope import respond as mediscope_respond

# ---- MediScope: asking the other facilities, and their answers (whitelisted) ------------------
from rx_pharmily.mediscope_ask import act as ask_act
from rx_pharmily.mediscope_ask import ask as ask_mediscope
from rx_pharmily.mediscope_ask import badge as asks_badge
from rx_pharmily.mediscope_ask import can_ask
from rx_pharmily.mediscope_ask import defaults as ask_defaults
from rx_pharmily.mediscope_ask import mine as my_asks
from rx_pharmily.mediscope_ask import refresh as ask_refresh

# ---- RxRFQs and awards: into a draft Quotation / Sales Order, the quote sent back (whitelisted) --
from rx_pharmily.respond import send_quotation
from rx_pharmily.rfqs import KINDS as RFQ_KINDS
from rx_pharmily.rfqs import create as rfq_create
from rx_pharmily.rfqs import list_rfqs
from rx_pharmily.rfqs import preview as rfq_preview
