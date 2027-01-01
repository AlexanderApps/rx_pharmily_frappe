# RxPharmily in ERPNext: staff and manager guide

The **rx_pharmily** app connects your pharmacy's ERPNext to **RxPharmily**, the pharmacy
marketplace. With it you can:
- receive buyers' **RxRFQs** (requests for quotation) as draft Quotations;
- send your quote back;
- turn awards you win into draft Sales Orders;
- share your selling prices, so RxPharmily can help you quote;
- answer **MediScope** requests ("does anyone have this?") from other facilities;
- ask on MediScope yourself, from a Ping or a Customer Request;
- send your own Requests for Quotation as RxRFQs, then award and order: see the
  [buying guide](rxrfqs-buying.md).

Connecting is done once by a System Manager: see the [admin guide](admin-guide.md).

ERPNext keeps working if RxPharmily is down, and RxPharmily works without this app.

---

## 1. Answer an RxRFQ

1. Open the **Quotation** list and press **Get from RxPharmily**. It lists the **Open RxRFQs** for your facility.
2. Pick an RFQ. Each row shows the buyer, number of lines and deadline. One already
   copied shows its Quotation; clicking it opens that Quotation.
3. **Check each line.** RxPharmily's products are matched to **your** items:
   - first, the item you quoted for that product last time;
   - else the best match by ATC code, generic name, strength and form.

   The **Match** column says how sure the match is. Change the item where needed. Lines
   without an item are left out.
4. **Create Quotation.** A draft Quotation is made for the buyer (created as a Customer the
   first time), in your own items and units, with your selling prices. Nothing is sent yet.
5. Adjust prices, add taxes or delivery charges, then **submit** the Quotation.
6. Press **Send to RxPharmily**, then confirm.
   - Quantities and rates are converted back to the RFQ's own units.
   - Taxes and charges go as additional costs (delivery, insurance or tax).
   - The Quotation records when it was sent.

**Changing your quote** while the RFQ is still open: amend the Quotation, submit it, and
press **Send to RxPharmily Again**. It replaces your earlier quote.

## 2. Turn an award into a Sales Order

When a buyer awards you an RFQ:
1. Open the **Sales Order** list and press **Get from RxPharmily**. It lists the **Awards
   you won** in the last 180 days.
2. Pick the award, check the lines as above, then **Create Sales Order**. A draft is made
   for the buyer. If the customer has no email or phone yet, the buyer's are filled in;
   what you entered yourself is never changed.
3. Continue as with any Sales Order: delivery, invoice and payment.

## 3. Price sharing

When a manager has switched on **Share Prices** (RxPharmily Settings), your selling
price list is sent to RxPharmily:
- a few seconds after a price changes;
- in full every night.

Only your facility sees it there. It helps RxPharmily suggest your items when you quote.

- **Keep an item private:** untick **Share with RxPharmily** on the Item.
- Only prices go. Stock levels are never sent.
- Generic name and ATC code go with each item when they are filled in, for better
  matching.

## 4. Answer MediScope requests

Rx Home → **MediScope requests** (or search *MediScope*). The tile's number is how many
open requests you have stock for and haven't answered (checked every hour).

Each request shows what's wanted, who's asking, their note and photo, and when it closes.
Under it is **your match**:
- **Your item**, suggested from the product name (with how sure the match is), or the
  item you answered with the last time this product was asked for;
- **In stock / Out of stock / Not stocked**, and how much each branch has;
- **Your price** per unit, from the price list you share.

**Respond** opens the answer, filled in from that: availability (Full or Partial), where
(your branches that have it), cost and a comment. Change anything, then **Send Response**.
Answering again (**Update**) replaces your earlier answer; the requester sees one answer.

Only what's in the dialog is sent. **Quantities never leave ERPNext**, and neither does the
item you picked (it's kept so the next request for the same product suggests it).

Use **I have it** to see only requests you can fill, **Answered** for the ones you've
answered. **⋯ → Sent Responses** lists everything you've sent.

Who can answer is set in RxPharmily Settings → MediScope (Stock User and Stock Manager
unless changed).

## 5. Ask on MediScope

When a customer wants something you don't have, ask the other facilities.

On an **Rx Ping** (while Open) or a **Customer Request** (with lines still waiting):
**MediScope → Ask on MediScope**. Also from the MediScope page and the *Asked on MediScope*
list.

| Field | |
|---|---|
| **Line** | Customer Request only: which product |
| **Looking For** | Name, strength and form, as another pharmacy would search for it |
| **Note** | Quantity, pack, how soon (filled in with the quantity). Every facility you ask sees it. |
| **Answers By** | When it closes (3 days unless changed) |
| **Ask** | Every facility, or only facilities in your region |

The request is published on RxPharmily straight away and kept in ERPNext as an
**RxPharmily MediScope Request** (Rx Home → *Asked on MediScope*; the number on the tile is
how many open requests have answers).

**Answers** are fetched every hour (or press **Refresh**). Each shows the facility, Full or
Partial, where, cost, their note, phone and region. A new answer notifies whoever asked
and is noted on the Ping or Customer Request, whose **MediScope** menu then links to it.

When you're done: **Fulfilled** (pick the answer you went with), or **More → Close** /
**Cancel Request**. RxPharmily is updated too, and facilities can't answer any more.

Who can ask is set in RxPharmily Settings → MediScope (sales, stock and purchase staff
unless changed, including the Dispenser).

## 6. On the POS

The **RxPharmily** button in the POS sidebar (under Invoice Management; on small screens,
in the header), or **Alt+M**, opens the same things without leaving the till:

| Tab | |
|---|---|
| **Requests** | Other facilities' MediScope requests with your match, stock by branch and price. **Respond** / **Update** as on the desk. |
| **Asked by Us** | Your MediScope requests and their answers (phone, where, cost). **Ask on MediScope**, **Went with this** (fulfilled), **Close**, **Cancel**, **Refresh**. Asking from the POS records the till's branch. |
| **RxRFQs** | Open RxRFQs. **Quote** opens the desk on a new tab with the RFQ's review (your item for each line). |

The number on the button: requests you can fill plus your requests with answers. Each
person sees only the tabs their roles allow (RxPharmily Settings → MediScope; RxRFQs need
Quotation create). Switched on and off in Rx Setup Settings → POS Screen → *RxPharmily on
the POS*.

## 7. Good to know

- Getting an RFQ or award never changes anything on RxPharmily. Only **Send to
  RxPharmily** does.
- The Quotation keeps which RFQ line and unit each row answers. Don't swap items on a
  Quotation made from an RFQ; remove the line instead.
- If sending fails with *"run bench migrate"*, the site needs updating: tell your admin.
