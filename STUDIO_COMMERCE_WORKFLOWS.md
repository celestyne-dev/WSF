# Studio workflows: selling, listing and recording orders

This is how WSF commerce works **today**. Every step below uses existing Studio screens, and the server re-checks each choice when you save.

**WSF can take payment and deliver only two things itself:**
- premium **Resources** (downloads);
- eligible **courses**: WSF-owned, with Product access, linked to an active digital or downloadable Product with a price.

Everything else is listed only, with an external link or "not sold online".

## 1. Checkout and currency capabilities

| | Today |
|---|---|
| Payment provider | Paystack (hosted page; WSF never sees card details) |
| Currencies | KES and USD, switched on in **Studio → Settings → Payments** (enabled currencies, default currency and methods per currency) |
| Course price | The linked Product's **Sale price** if set, otherwise its **Price**, in that Product's **one** currency |
| Resource price | One price per currency, set on the Resource |
| Guest checkout | Resources: **Guest checkout allowed** per Resource, while the switch in **Studio → Checkout settings** is on. Courses: **Purchase first** (pay with an email, then activate with a free account using the same verified email) |
| Discount codes, bundles, shipping, tax | Not available |
| Refunds | Refund in the **Paystack dashboard**, then record it in Studio (section 6) |

## 2. Sell a WSF-owned course through the Shop

1. **Studio → Products → New product.**
   - Type **Digital** (or Downloadable).
   - **Price** above 0, and an optional **Sale price**.
   - **Currency** USD or KES.
   - Status **Active**.
   - Purchase destination: **Not sold online** for now.
   - Save.
2. **Studio → Programs →** open the course **→ Access.**
   - Access type: **Product — commercial access via Shop**.
   - **Linked product**: the Product from step 1.
   - **Checkout**: "Account required — learners sign in, then pay", or "Purchase first — pay with an email, activate an account afterwards".
   - **Provider organization**: leave **empty**. Partner courses can't be sold through WSF.
   - **WSF Lifetime**: Default, Included or Excluded. Lifetime members get eligible Product courses unless this is set to Excluded.
   - Save, then **Publish**.
3. **Studio → Products →** the Product → Purchase destination: **WSF checkout — the course linked to this product**. Save.
4. **Check:**
   - the course page shows "Buy course — {price}";
   - the Shop item opens the same checkout;
   - a buyer is enrolled automatically, and the course appears in My Learning.

Signed-in buyers can't pay twice: they get "You already own this course". Lifetime members are told the course is included.

## 3. Sell a premium downloadable Resource

1. **Studio → Resources →** open or create the Resource.
2. Set its access type to **Premium**.
3. Set a price for each currency you sell in.
4. Upload the file as the **protected file** (PDF, DOCX, XLSX, PPTX or ZIP).
5. Optionally tick **Guest checkout allowed**.
6. **Publish.**
7. Optionally, in **Studio → Products**, create a Product page for it:
   - **Linked resource**: the Resource;
   - Purchase destination: **WSF checkout — the linked premium Resource**.

   The Resource stays the price and delivery source.

## 4. List a product sold elsewhere

**Studio → Products →** the Product:
- set Purchase destination to **External purchase link (the URL below)**;
- enter the **Purchase URL**.

For items that aren't for sale online yet, use **Not sold online (informational / coming soon)**.

Physical products can note shipping details in **Shipping notes** (text only; no shipping cost calculation).

## 5. List an external or partner course

**Studio → Programs →** New program:
- **Provider organization**: the partner, created first in **Studio → Organizations**;
- Access type: **External — enrollment hosted elsewhere**;
- **External URL**: the partner's course or enrollment page (a full `https://` link);
- instructors: Authors.

**Safeguards that stay on:** partner courses never use WSF checkout, are never included in WSF Lifetime or Circle, and never issue a WSF certificate.

## 6. Refunds and revocation

1. Refund the payment in the **Paystack dashboard**.
2. **Studio → Digital orders →** open the purchase → record **Refunded** (or **Revoked**) with a reason.

Recording it:
- stops new downloads;
- invalidates unused emailed links;
- ends course access granted by that purchase.

Lifetime access, if the learner has it, continues, and course progress is kept.

## 7. Manual (administrative) orders

**Studio → Orders** keeps a manual record of orders taken outside WSF checkout, such as a physical item or a service paid by bank transfer. Staff update payment status, fulfilment status, notes and refunds there, and can export the list.

**What a manual order is not:** it never takes a payment, never sends goods, and never creates a download or course entitlement.

**Since the Learning expansion Phase 1, only staff with the `orders.manage` permission** (roles: Orders manager, Admin, Super Admin) can create an order. Previously anyone could create a pending order through the public API, although no WSF page did.

Studio has no "New order" form yet. An order is recorded through the authenticated Orders API by a staff member. Adding a Studio form is a small, separate task if manual orders become common.
