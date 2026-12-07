# Discount codes (Batch D5)

Discount codes work on the existing WSF checkout, the same `ResourcePayment`
pipeline used for premium resources, single courses and course bundles. There
is no second checkout, no cart and no automatic promotion.

## 1. Switching it on

Discount codes are controlled by the commerce activation flag `discountCodes`
in Studio > Finance. It is **off on deploy**.

- **While the flag is off:** the checkout code field is hidden and any code is
  refused before Paystack (`discounts_disabled`).
- **New codes** are created *disabled*. A code works only when it is enabled
  **and** the flag is on.
- **Partner courses** can never be discounted. The `partnerPromotions` flag is
  blocked in code until the owner approves who bears a partner discount (O32).
  D2 partner agreements say nothing about discounts, and the D1b partner
  sale splits the amount actually charged. A discount would therefore reduce the
  partner's share in a way no agreement covers.
- **Circle and Lifetime** use their own checkout and are never discounted.
  Membership prices are untouched.

## 2. What a code can do

| Setting | Rule |
|---|---|
| Type | **Percentage**: 0.01%–99.99%, stored as basis points 1–9999. **Fixed**: an amount per currency (KES and/or USD), in minor units |
| Currency | A fixed amount applies only in its own currency; a KES amount is never used for USD. An optional currency list narrows a percentage code too. Only KES and USD are supported |
| Applies to | **All** WSF premium resources, WSF courses sold on their own, and WSF course bundles. **Or** selected items: specific resources, courses or bundles |
| Dates | Optional start and end, in UTC. Before the start the code is refused as not started; from the end it is refused as expired |
| Limits | Optional total uses, optional uses per customer |
| Minimum | Optional minimum list price per currency |
| First purchase | Only for an account that has never had a WSF purchase on this checkout (any status) |
| Specific accounts | Only the listed accounts |
| Refund policy | Whether a full refund gives the use back. Default: **no** (O33) |

Every check is made on the server, twice: by the optional preview (`POST
/api/v1/checkout/discount-quote`) and again at checkout start, under a lock.
**Only the second check counts.** The browser sends only the code text.
Amounts, totals and discounts sent by a client are ignored.

## 3. Money rules

- **List price.** The checkout's own server price (resource price row, course
  product price, bundle price). The stored price is never changed.
- **Percentage.** `discount = floor(list × bps / 10000)`, rounded **down** in
  minor units, so the buyer never pays less than the rule allows. All
  arithmetic is integer.
- **Fixed.** The code's amount in the payment currency.
- **Amount to pay.** `list − discount`. It must be **above zero**. A code that
  would make an order free or negative is refused (`discount_exceeds_price`),
  and so is a code that gives no discount.
- **No free orders.** Zero-amount orders are not sent to Paystack. Free-order
  checkout is not built, because entitlements come only from verified
  payments. A free item should be published as free, or given through an
  existing staff grant.
- **One code per checkout.** Codes don't stack.
- **Verification.** The discounted amount is stored on the payment
  (`amount_subunits`), and Paystack verification must report exactly that
  amount (the existing invariant check).
  - If Paystack reports the undiscounted amount, or any other, the payment
    goes to reconciliation and nothing is granted.

## 4. Checkout and snapshot

1. The code is applied after the payment row is created and **before**
   Paystack is initialized.
2. The code row is locked (`SELECT … FOR UPDATE`) until the checkout commits.
3. Every rule is re-checked, `amount_subunits` is reduced, and
   `resource_payments.discount_snapshot` is written. The snapshot holds the
   code, kind, rate or amount, list price, discount, amount to pay, currency
   and refund policy.
4. A redemption row is written as `reserved`.

Editing or disabling the code later never changes an existing payment's
snapshot. Receipts, the account purchase list and Studio orders all show the
discount from the snapshot. A used code can't be renamed (409
`code_in_use`), and codes are never deleted.

## 5. Redemptions and concurrency

| State | Meaning | Counts toward limits? |
|---|---|---|
| `reserved` | Checkout started, payment pending, reservation not expired | yes |
| expired | A reserved row past `reserved_until` (default 30 minutes, `DISCOUNT_RESERVATION_MINUTES`) | no |
| `released` | Initialization failed, the payment failed or was abandoned, a pending checkout was superseded, or housekeeping released it | no |
| `redeemed` | The verified payment was consumed (in the same locked transaction) | yes |
| `refunded` | A full refund was recorded | yes, unless the code's `refundRestoresUse` is on |

- **Last available use.** The code row lock serializes checkouts using the
  same code, so two buyers can never both take the last use. This is tested
  with 4 concurrent buyers.
- **No permanent reservation.** A reservation stops counting as soon as it
  expires or its payment is no longer pending, so it can't block a code
  forever. `flask discounts-release-expired` (suggested hourly) only tidies
  the stored status; limits never depend on it.
- **Late payment.** If a payment verifies after its reservation expired, it
  is honoured, because the customer paid the discounted amount. It is
  flagged `late` in the report. This can take a code past its limit by late
  payments only.
- **Duplicate callbacks.** Webhook and poll replays find the payment already
  consumed and change nothing.
- **Partial refunds** (D4) don't change the redemption.

## 6. Guests

Guest checkout can't prove who the buyer is (the email is unverified at
checkout). Codes that are first-purchase only, account-specific, or limited
per customer therefore need a signed-in buyer (`discount_account_required`).
No device fingerprinting is used. Codes with only a total limit, dates,
minimum or scope work for guests.

## 7. Interactions

| With | Behaviour |
|---|---|
| Course bundles | A code can target a bundle, or apply to all. The discount comes off the bundle price. No proration (O31) |
| Product sale prices | Single-course checkout already charges the product's sale price; the code applies on top of it. Resources use their price rows |
| Partner revenue | Partner courses are never discounted (O32), so partner shares are unaffected |
| Affiliates (D6a) | A commission is calculated on the amount actually charged, after any discount |
| Sponsorship (D6b) | Sponsorship never changes prices or discounts |
| Circle / Lifetime | Not discounted; complimentary access rules unchanged |

## 8. Studio

**Studio > Shop > Discount codes.** Viewing needs `finance.view`. Creating,
editing, enabling and disabling need `finance.manage`. The page provides:

- create and edit, for future checkouts only;
- enable and disable;
- applies-to items;
- redemptions with their state, totals per currency (never summed across
  currencies), and verified discounted sales;
- a CSV export. The export holds payment references and amounts only, with
  no names or emails, and cells are guarded against formula injection.

API (`/api/v1/admin/commerce`):

| Method | Path |
|---|---|
| GET, POST | `/discounts` |
| GET, PATCH | `/discounts/<id>` |
| GET | `/discounts/<id>/redemptions` |
| GET | `/discounts/<id>/redemptions.csv` |

## 9. Tables (migration `d5c1e3f5a7b9`)

| Table / column | Purpose |
|---|---|
| `discount_codes` | settings; check constraints on kind, percentage range, fixed amounts, limits and window |
| `discount_code_targets` | selected items (resource / course / bundle id) |
| `discount_code_accounts` | account-specific eligibility (deleted with the account) |
| `discount_redemptions` | one per discounted payment. `list = discount + charged` and both are above zero. `user_id` SET NULL on account deletion |
| `resource_payments.discount_snapshot` | the frozen discount |

All changes are additive. The downgrade refuses while redemptions exist.

## 10. Limitations

- **No free-order workflow.** Codes must leave a positive amount.
- **No stacking,** and **no automatic or recurring membership discounts.**
- **No partner promotions** until O32 is approved.
- **Refunds keep the use** unless a code says otherwise (O33).
- **Guest checkout can't use account-bound codes.**
- **The preview is advisory.** If a code expires between preview and
  checkout, checkout refuses it.
