---
title: RxRFQs and awards
section: Selling
summary: Quoting RxPharmily buyers' requests for quotation, and turning awards into sales orders.
for: DocType: Quotation#answering-an-rxrfq, DocType: Sales Order#turning-an-award-into-a-sales-order
order: 60
---
# RxRFQs and awards

An **RxRFQ** is a buyer's request for quotation on RxPharmily. You quote from ERPNext, in
your own items and prices.

## Answering an RxRFQ

1. **Quotation list → Get from RxPharmily**: the open RxRFQs for your facility (buyer,
   lines, deadline). One already copied opens its Quotation.
2. **Check each line**: RxPharmily's products are matched to your items, first the item you
   quoted last time, else by ATC code, generic, strength and form. **Match** says how sure
   it is. Change the item where needed; lines without one are left out.
3. **Create Quotation**: a draft for the buyer (made a Customer the first time) at your
   selling prices. Nothing is sent yet.
4. Adjust prices, add taxes or delivery, **submit**.
5. **Send to RxPharmily**: quantities and rates go back in the RFQ's units; taxes and charges
   as additional costs.

To change your quote while the RFQ is open: amend, submit, **Send to RxPharmily Again**. It
replaces the earlier one.

Don't swap items on a Quotation made from an RFQ (each row remembers its RFQ line): remove
the line instead.

## Turning an award into a Sales Order

**Sales Order list → Get from RxPharmily**: awards you won in the last 180 days. Pick one,
check the lines, **Create Sales Order**. Then deliver, invoice and collect as usual.

A buyer who hides their email or phone shares them once you win, so a missing one is filled in on
the Customer then. What you entered yourself is never changed.

Getting an RFQ or award never changes anything on RxPharmily: only **Send** does.
