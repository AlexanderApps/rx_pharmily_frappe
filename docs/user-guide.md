# RxPharmily in ERPNext: staff and manager guide

The **rx_pharmily** app connects your pharmacy's ERPNext to **RxPharmily**, the pharmacy
marketplace. With it you can:
- receive buyers' **RxRFQs** (requests for quotation) as draft Quotations;
- send your quote back;
- turn awards you win into draft Sales Orders;
- share your selling prices, so RxPharmily can help you quote.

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
   for the buyer.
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

## 4. Good to know

- Getting an RFQ or award never changes anything on RxPharmily. Only **Send to
  RxPharmily** does.
- The Quotation keeps which RFQ line and unit each row answers. Don't swap items on a
  Quotation made from an RFQ; remove the line instead.
- If sending fails with *"run bench migrate"*, the site needs updating: tell your admin.
