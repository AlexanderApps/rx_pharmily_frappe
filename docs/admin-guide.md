# RxPharmily in ERPNext: admin guide

Installing **rx_pharmily**, connecting the pharmacy to RxPharmily, and what it sends.
For day-to-day use, see the [user guide](user-guide.md).

## Install

- **Docker installs:** it is part of the `rxpharm-erp` image.
- **Bench:**

```bash
bench get-app https://github.com/AlexanderApps/rx_pharmily_frappe --branch <tag>   # app name: rx_pharmily
bench --site <site> install-app rx_pharmily
bench --site <site> migrate
```

Installing adds:
- **RxPharmily Settings**;
- the **Share with RxPharmily** tick on Item;
- the RFQ fields on Quotation and Sales Order (and their items).

## Connect (System Manager, once)

**RxPharmily Settings → Connect to RxPharmily.**

1. Enter the **facility's email address**: the account that represents this pharmacy on
   RxPharmily. Tick that you accept RxPharmily's Terms of Service and Privacy Policy,
   then press **Send Code**.
2. Enter the 6-digit **code** emailed to that address, then press **Verify and Send
   Request**.
3. A RxPharmily admin reviews the request. The settings show **Waiting for approval** and
   check for an answer every 5 minutes. **Check Now** asks straight away; **Cancel
   Request** withdraws it.
4. Once approved:
   - the status becomes **Connected to {facility}**;
   - a first full price sync runs.

   If declined, the reason is shown; you can send a new code.

**What is kept:**
- Only a **refresh token**, stored encrypted. The password is never kept, because there
  is none: sign-in is by emailed code.
- The connection uses RxPharmily's **public** project key, which grants nothing on its
  own; RxPharmily's row-level security decides access. The secret (service-role) key is
  never used.

**Disconnect** switches your prices off on RxPharmily and forgets the token. If
RxPharmily removes the connection on its side, the settings notice within 5 minutes,
show *"RxPharmily removed this connection. Connect again."*, and stop syncing.

## Price sharing

| Setting | Meaning |
|---|---|
| **Share Prices** | Send the price list below to RxPharmily |
| **Price List** | A selling price list. Items with *Share with RxPharmily* unticked are left out. |
| **Last Sync / Last Result / Last Error** | What the last sync did |

**Sync Prices Now** sends the whole list at once.

What is sent, for each enabled sales item on the list:
- item code, name and price;
- generic name and ATC code, when rx_setup's fields are filled.

No stock levels are sent. Codes no longer on sale are switched off on RxPharmily at the
nightly sync.

## MediScope

| Setting | Meaning |
|---|---|
| **MediScope** | Answer other facilities' requests (MediScope page, Rx Home) and ask your own (Pings, Customer Requests) |
| **Who Can Answer** | Roles that may see and answer requests. Empty: Stock User and Stock Manager. System Managers always can. |
| **Who Can Ask** | Roles that may ask. Empty: Sales User, Stock User, Stock Manager, Purchase User, Purchase Manager, and rx_setup role variants of them (e.g. the Dispenser's Sales Dispenser). |

Other facilities' requests are read live from RxPharmily, never stored. What's sent
(availability, where, cost, comment) is kept as an **RxPharmily MediScope Response**.
Stock quantities are never sent.

Your own requests are kept as **RxPharmily MediScope Request**, with the answers. Asking
publishes the request on RxPharmily (as a draft, then published, so the app's
notifications go out as for any request). Answers notify whoever asked (Notification
Log) and are noted on the Ping or Customer Request.

## Sending RxRFQs

| Setting | Meaning |
|---|---|
| **Who Can Send RxRFQs** | Roles that may send RFQs to RxPharmily and award, close, cancel and extend them, add lines and make Supplier Quotations and Purchase Orders from responses. Empty: Purchase Manager. System Managers always can. |

Installing adds:
- a supplier named **RxPharmily**, a placeholder that never gets email;
- on the Supplier, **RxPharmily Facility ID**, filled in when a facility's response becomes
  a Supplier Quotation;
- on the Request for Quotation and its lines, the RxRFQ's code, status, deadline,
  visibility and response count, **Awarded To**, and each line's RxPharmily product and
  state.

Responses are kept as **RxRFQ Response** (not submittable; Purchase Manager and User read,
System Manager delete). RFQs are published with the connection, so RxPharmily shows the
facility as the requester. Formulary requests show as "‹facility› via ERPNext", with the
sender's name in the notes. See the [buying guide](rxrfqs-buying.md) for the flow.

## Scheduled jobs

| When | Job |
|---|---|
| Every 5 minutes | While waiting or connected: check the connection status |
| Nightly (long queue) | Full price sync |
| A few seconds after a price or item change | Push that item |
| Hourly | MediScope: count the requests you can fill (Rx Home badge); fetch answers to your own |
| Hourly | RxRFQs sent from ERPNext: status and responses (awarded ones for 30 days); formulary requests still waiting |

Pushes never run during a document save, so ERPNext never waits on RxPharmily.

## Pointing at another RxPharmily project (development)

In the site's `site_config.json`:

```json
{
  "rx_pharmily_url": "https://<project>.supabase.co",
  "rx_pharmily_key": "<publishable key>",
  "rx_pharmily_terms_url": "https://…"
}
```

Use only a **publishable** key here, never a service-role key.

## RxPharmily side (Supabase)

The ERP functions this app calls live in RxPharmily's Supabase project. They come from
the RxPharmily repo's `supabase/migrations` (e.g. `erp_submit_response`, `erp_open_mediscope`, `erp_submit_mediscope_response`, `erp_create_mediscope`, `erp_my_mediscope`, `erp_mediscope_action`, and for buying
`erp_suggest_products`, `erp_create_rfq`, `erp_add_rfq_items`, `erp_my_rfqs`, `erp_rfq_action`,
`erp_request_formulary`, `erp_formulary_status`). After changing
them, run from the RxPharmily repo:

```bash
npx supabase db push --remote
```

The Magic Link email template must include `{{ .Token }}`, so the connection email
carries the 6-digit code. This is set in Supabase → Authentication → Email Templates.

## Troubleshooting

| Symptom | Check |
|---|---|
| "run bench migrate" when sending a Quotation | The site wasn't migrated after updating rx_pharmily |
| The code email has a link but no code | Add `{{ .Token }}` to the Magic Link template (above) |
| Stuck on Waiting for approval | A RxPharmily admin must approve the facility's request. **Check Now** re-checks. |
| Prices not updating | **Last Error** in the settings; the item's *Share with RxPharmily*; the scheduler is on |
| No RFQs listed | Only open RFQs for your facility show; awards cover the last 180 days |
| "Send to RxPharmily" missing on an RFQ | The RFQ must be submitted, the person in Who Can Send RxRFQs, and the connection Connected |
| Responses not appearing | **Refresh** on the RFQ; the scheduler is on; the RxRFQ may be Cancelled or Removed (status on the RFQ) |
| "Add a Currency Exchange from … first" | The response is in another currency: add the rate in Currency Exchange |
