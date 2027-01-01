# Buying through RxPharmily: sending RxRFQs from ERPNext

You can publish a **Request for Quotation** on RxPharmily as an **RxRFQ**. Other
facilities then quote on it, and you award and order without leaving ERPNext.

| Step | Where | What happens |
|---|---|---|
| 1. Send | Submitted RFQ → **RxPharmily → Send to RxPharmily** | Each line is matched to an RxPharmily product and published |
| 2. Wait | Automatic, hourly (or **Refresh**) | Facilities' responses appear on the RFQ |
| 3. Compare | RFQ → **RxPharmily Responses** | Cheapest first, lowest rate per line in green |
| 4. Award | A response → **Award** | The facility is told it won; the others that they didn't |
| 5. Order | The awarded response → **Purchase Order** | A draft Purchase Order, linked to its Supplier Quotation |

Sending and acting on RxRFQs need a role in **RxPharmily Settings → Sending RxRFQs → Who Can
Send RxRFQs** (empty: Purchase Manager). Everyone who can read the RFQ sees its responses.
See the [admin guide](admin-guide.md) to connect.

---

## 1. Send an RFQ

1. Make and submit a **Request for Quotation** as usual. Add **RxPharmily** as a supplier.
   It's a placeholder supplier that never gets email, so the RFQ can be submitted even
   when RxPharmily is the only supplier. Real suppliers on the list still get email.
2. Press **RxPharmily → Send to RxPharmily**.
3. Check each line's product:
   - the best match is ticked when it's good enough; the badge says how sure it is (**sure**,
     **check** or **unsure**);
   - pick another one from the list, or **search** the catalogue;
   - tick **Alternatives** on a line to accept an equivalent product on it.
4. A line with no product isn't published. Leave **Ask to add** ticked and RxPharmily is
   asked to add the product to its catalogue (see step 6).
5. Set the **deadline** for responses and the **delivery date**, then choose who sees it:
   - **All facilities** (the default);
   - a **Region**;
   - **Facility types** (retail pharmacies, wholesalers...);
   - **Invited** suppliers: suppliers on the RFQ that are linked to an RxPharmily facility.
6. Optional: a **minimum shelf life** in months. Tick **Strict** to refuse anything shorter.
7. **Send**. The RFQ shows its RxRFQ code (e.g. `RFQ-1798…`), and each line shows
   *Sent*, *Not sent* or *Formulary requested*.

Products you pick are remembered, so the same item matches them first next time.

## 2. Responses

RxPharmily is checked every hour; **Refresh** in the **RxPharmily Responses** section checks
now. When new responses come in, you're notified (the bell), and a comment is added to the RFQ.

Each response shows:
- the facility;
- its **total**, including required costs such as delivery;
- how long the quote is **valid** and when it can **deliver**;
- how many of your lines it quoted.

Click a row to see its lines. The lowest rate for each line is in green, and alternatives
are marked. The details also show extra costs (optional ones are marked), payment terms and
the facility's note.

Every response is also kept as an **RxRFQ Response** (open its name). If a facility edits
its response, the copy is updated. If it withdraws the response, it's marked
**Withdrawn**.

A facility's phone and email show only when it shares them, or once you award it.

## 3. Supplier Quotations (optional)

**Quotation** on a response makes a draft **Supplier Quotation** from it:
- The facility's **Supplier** is found, or made the first time, and linked to the
  facility.
  - A supplier with the same name that isn't linked to any facility is linked and used.
  - The supplier is added to the RFQ's suppliers, without email.
- The lines are linked to your RFQ's lines, so ERPNext's **Supplier Quotation Comparison**
  report works.
- Required costs become charges on the *Freight and Forwarding Charges* account. Optional
  costs, payment terms and the facility's note go in the terms.
- A quote in another currency needs a **Currency Exchange** rate first.

If the facility edits its response later, a **draft** quote is updated to match. A
**submitted** one isn't changed: it gets a comment, and the response is marked *Changed on
RxPharmily*.

## 4. Award

**Award** on a response awards the RxRFQ on RxPharmily straight away. The facility is told
it won; every other facility that responded is told it didn't. This can't be undone.

The RFQ then shows **Awarded To**, and Award is no longer offered. An award made in the
RxPharmily app instead is picked up the same way.

## 5. Purchase Order

**Purchase Order** on the awarded response:
1. makes its Supplier Quotation, if there isn't one;
2. submits that quote, if it's a draft (ERPNext orders only from a submitted quote);
3. makes a **draft Purchase Order** from it, with the delivery dates the facility gave.

Check the order and submit it as usual. Pressing it again opens the same order.

## 6. Lines RxPharmily didn't have

A line sent with **Ask to add** waits while RxPharmily decides. The RFQ shows how many lines
are waiting. Decisions are checked every hour, and by **Refresh** (or **Check Formulary
Requests** when nothing was published).

- **Approved:** the line gets its new product and shows *Product added*. The product is
  remembered, so your next RFQ matches it by itself.
- **Rejected:** the line shows *Formulary rejected*. RxPharmily's reason is added as a
  comment on the RFQ.

You're notified either way. While the RxRFQ is open and nobody has responded,
**RxPharmily → Add N New Product(s) to RxRFQ** puts the approved lines on it. After the
first response, put them on a new RFQ instead: a facility's quote always covers the lines
it saw.

## 7. Change or stop

From the **RxPharmily** menu on the RFQ:

| Button | What it does |
|---|---|
| **Extend Deadline** | A later deadline, before the delivery date. A closed or expired RxRFQ opens again. |
| **Close to Responses** | No more responses. You can still award it, or extend it. |
| **Cancel on RxPharmily** | Withdraws it. Not after an award. **Send Again** then publishes it anew. |

Past its deadline, an RxRFQ shows **Expired**. It can still be awarded or extended.

## Good to know

- Only **Send**, **Add to RxRFQ**, **Award**, **Close**, **Cancel** and **Extend** change
  anything on RxPharmily. Reading responses and formulary decisions never does.
- Sending the same RFQ twice (a retry after a dropped connection, say) can't publish it
  twice.
- An RFQ line keeps which RxRFQ line it became, so responses find the right line even when
  the same product is on two lines.
- Nothing runs when RxPharmily is switched off in Rx Setup Settings → Features. Everything
  is kept for when it's switched on again.
