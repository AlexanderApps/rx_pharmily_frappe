---
title: MediScope
section: Selling
summary: Answering other facilities' "does anyone have this?" requests, and asking your own.
for: Page: mediscope, DocType: RxPharmily MediScope Request#asking-on-mediscope, DocType: RxPharmily MediScope Response#answering-a-request
order: 50
---
# MediScope

**MediScope** is RxPharmily's "does anyone have this?": a facility asks for a product, and
pharmacies that have it answer. From ERPNext you can answer others' requests and ask your
own.

## Answering a request

**MediScope requests** on Home (the number: open requests you have stock for and haven't
answered, checked hourly), or **Alt+M** on the POS.

Each request shows what's wanted, who's asking, their note and photo, and when it closes.
Under it, **your match**:

| Shown | Meaning |
|---|---|
| **Your item** | Suggested from the product name (with how sure the match is), or the item you answered with last time |
| **In stock / Out of stock / Not stocked** | And how much each branch has |
| **Your price** | Per unit, from the price list you share |

**Respond**: availability (**Full** or **Partial**), where (your branches that have it),
cost and a comment, then **Send Response**. **Update** replaces your earlier answer.

- Only what's in the dialog is sent. **Quantities never leave ERPNext.**
- **I have it** shows only requests you can fill; **Answered** the ones you've answered;
  **⋯ → Sent Responses** everything you've sent (kept as *RxPharmily MediScope Response*).

## Asking on MediScope

When a customer wants something you can't get: on an open **Ping** or a **Customer
Request**, **MediScope → Ask on MediScope** (also from the MediScope page or the POS).

| Field | Meaning |
|---|---|
| **Looking For** | Name, strength and form, as another pharmacy would search for it |
| **Note** | Quantity, pack, how soon. Every facility you ask sees it. |
| **Answers By** | When it closes (3 days unless changed) |
| **Ask** | Every facility, or only those in your region |

It's published at once and kept as an **RxPharmily MediScope Request** (Home → *Asked on
MediScope*; the number: your open requests with answers).

**Answers** are fetched hourly (or **Refresh**): facility, Full or Partial, where, cost,
note, phone and region. A new answer notifies whoever asked and is noted on the Ping or
Customer Request.

When done: **Fulfilled** (pick the answer you went with), or **Close** / **Cancel Request**.
Facilities can then no longer answer.

## Who can

Set in **RxPharmily Settings → MediScope**. Answering: Stock User and Stock Manager unless
changed. Asking: sales, stock and purchase staff (Dispensers included) unless changed.
