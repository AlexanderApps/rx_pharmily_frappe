---
title: RxPharmily connection and price sharing
section: Settings
summary: Connecting to RxPharmily, sharing prices, and what is (and isn't) sent.
for: DocType: RxPharmily Settings
order: 40
---
# RxPharmily connection and price sharing

## Connecting (System Manager, once)

1. **Connect to RxPharmily**: the facility's email address, accept the terms, **Send Code**.
2. Enter the 6-digit code from the email: **Verify and Send Request**.
3. It shows **Waiting for approval** until an RxPharmily admin approves (checked every 5
   minutes; **Check Now** asks at once).
4. Then **Connected to {facility}**, and a first price sync runs.

No password is kept (sign-in is by emailed code); only an encrypted token. **Disconnect**
switches your prices off on RxPharmily and forgets it.

## Price sharing

| Setting | Meaning |
|---|---|
| **Share Prices** | Send the price list to RxPharmily: a few seconds after a price changes, and in full nightly |
| **Price List** | Which selling list |
| **Last Sync / Last Result / Last Error** | What the last sync did; check Last Error when prices don't update |

**Sync Prices Now** sends the whole list.

**What's sent**: item code, name, price, and generic name and ATC code when filled in. Only
your facility sees them; they help match your items when you quote.
**Never sent**: stock quantities. Untick **Share with RxPharmily** on an Item to keep it
private.

## MediScope

**MediScope** on or off, **Who Can Answer** and **Who Can Ask** (see the *MediScope* guide).
On the POS it's switched in Rx Setup Settings → POS Screen → *RxPharmily on the POS*.
