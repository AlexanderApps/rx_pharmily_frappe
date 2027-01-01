# rx_pharmily

Connects a pharmacy's ERPNext to RxPharmily (Supabase).

- **Connect:** RxPharmily Settings → Connect. The facility's email gets a code, then a
  RxPharmily admin approves the request. Only a refresh token is kept (encrypted); there
  is no password.
- **RxRFQs:** **Get from RxPharmily** on the Quotation list copies an open RxRFQ into a
  draft Quotation, with your items suggested for each line. **Send to RxPharmily** on the
  submitted Quotation sends it back as your quote, in the RFQ's units.
- **Awards:** **Get from RxPharmily** on the Sales Order list turns an award you won into
  a draft Sales Order.
- **Buying (RxRFQs out):** **Send to RxPharmily** on a submitted Request for Quotation
  publishes it as an RxRFQ, each line matched to an RxPharmily product (unmatched lines can
  be put forward for the catalogue). Responses come back hourly to the RFQ, cheapest first;
  **Award**, **Close**, **Cancel** and **Extend Deadline** act on RxPharmily; a response
  becomes a Supplier Quotation and the awarded one a Purchase Order on request.
- **MediScope:** the MediScope page lists other facilities' "does anyone have this?"
  requests with your matching item, stock by branch and price; **Respond** sends
  availability, where and cost (never quantities). **Ask on MediScope** on a Ping or a
  Customer Request asks the other facilities; their answers come back every hour.
- **On the POS:** an RxPharmily button in the POS Next sidebar (Alt+M): MediScope requests
  to answer, your own requests and answers, open RxRFQs. Rx Setup Settings → POS Screen
  → *RxPharmily on the POS* switches it.
- **Price sync:** the chosen selling price list is pushed with the pharmacy's own item
  codes, a few seconds after a price changes, and in full every night. Untick
  "Share with RxPharmily" on an Item to keep it out.

- **In RxPharm Plus** (rx_ui, `/rx/rxpharmily`): MediScope requests to answer, and asking
  (from the page, an Asked for or a Customer Request) with the answers, open RxRFQs into a
  draft Quotation (submitted and sent from there) and awards into a draft Sales Order, when the app
  is switched on in Rx Setup Settings → Features and connected. RxPharm Plus uses this app
  only through `rx_pharmily/ui_api.py`; `tests/test_ui_api.py` records every name there and
  its parameters (a breaking change bumps `ui_api.CONTRACT` and Rx UI's minimum).

- **Switched off** in Rx Setup Settings → Features: nothing shows or runs. No buttons on the
  Quotation and Sales Order lists or the Quotation, no RxRFQ filter, "Share with RxPharmily"
  and the customer's RxPharmily Facility hidden, no POS panel, Rx Home tiles or RxPharm Plus
  screen, and no background jobs (prices aren't shared, answers aren't fetched). The
  connection and every record are kept; switching it on brings it all back.

RxPharmily works without this app; ERPNext keeps working if RxPharmily is down.

## Documentation

- [User guide](docs/user-guide.md): answering RxRFQs, awards, price sharing.
- [Buying guide](docs/rxrfqs-buying.md): sending RxRFQs, responses, award, Purchase Order.
- [Admin guide](docs/admin-guide.md): install, connecting, settings, scheduled jobs,
  Supabase side, troubleshooting.

## Tests

```bash
bench --site <test-site> run-tests --app rx_pharmily
```
