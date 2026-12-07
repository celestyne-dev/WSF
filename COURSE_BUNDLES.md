# Course bundles (Batch D4)

A course bundle is a Shop **Product** whose purchase destination is `bundle`.
One purchase grants access to several WSF courses. It goes through the same
Paystack checkout as a single course: there is no second checkout, cart or
payment flow.

A bundle is **not** a learning path and does **not** issue a certificate of its
own. Each course keeps its own certificate rules.

## 1. Switching it on

Bundle checkout is controlled by the commerce activation flag `bundles`
(`site_settings["commerce_activation"]`, Studio > Finance, `finance.manage`).

- **Off on deploy.** While it is off, no bundle is listed for sale and checkout
  is refused before Paystack is contacted.
- Staff can still configure bundles. The editor shows "Bundle checkout is
  switched off".
- A payment started while the flag was on still completes after it is turned
  off, because the grants come from the payment's snapshot.

Partner courses can never be in a bundle. The `partnerBundles` flag is blocked
in code until an allocation method for splitting bundle revenue between
providers is approved (O11, O29).

## 2. Staff setup

1. **Create the Product.** Use Studio > Shop > Products and set the name,
   description, cover image and gallery. The product's own price fields are
   not used for a bundle.
2. **Save the product.** Then set *Purchase destination* to *WSF checkout — a
   course bundle*.
3. **Fill in the bundle section.** These settings save separately through
   `PUT /api/v1/products/<slug>/bundle`, which checks the version.
   - **Courses, in order.** A bundle holds 2 to 20 courses, with no
     duplicates. Each must be WSF-owned, sold with `access_type = product`
     and not archived. To be on sale, every course must be published.
   - **Prices.** KES and/or USD, as integer minor units on the server; the
     editor converts using string arithmetic only. Prices must be above zero.
     A bundle is never free through Paystack.
   - **Checkout.** Either *signed-in buyers only* (`account`), or *guests buy
     first and activate with an account* (`purchase_first`).
   - **Availability window.** Optional, in UTC.
   - **Access terms and disclosures.** Shown on the product page.
4. **Check the warning line.** Until the bundle can be bought, the editor
   states why (for example: switched off, a course unpublished, no price).

Changing a bundle affects only purchases **started after** the change. An
earlier buyer keeps exactly the courses in their snapshot. This includes a
buyer whose checkout was already in progress when the bundle changed.

A product with bundle payments can't be deleted (409). The downgrade
migration also refuses while bundle payments exist.

## 3. Buying

- **Product page.** Shows the bundle price in each currency, each course with
  its certificate note, and "You already have this course" badges. It also
  shows the access terms, disclosures, and the note that a bundle is not a
  path or a certificate.
- **Signed in.** The buyer picks a currency, then Buy bundle, then Paystack,
  then `/resources/checkout/callback`, which shows "Your courses are ready".
  - Owning one or more of the courses already: the server refuses with 409
    `owned_programs_included` until the buyer confirms (`acknowledgeOwned`).
  - The price is not prorated (O31).
  - Owning all of them: refused (`already_owns_all`). Owning this bundle
    already: refused (`already_purchased`).
- **Guest** (`purchase_first` only). `/checkout/bundles/<slug>` reuses the
  guest form and goes to `/checkout/complete`. The emailed activation link
  then lets the guest claim the purchase with a verified account. Claiming
  enrols every course in the bundle.
- **Server checks.** The server decides the amount from
  `course_bundle_prices`. Paystack verification checks the amount, currency,
  email and reference.
- **Payment is consumed once.** Webhook and polling both go through one locked
  consume, which creates the grants exactly once. Concurrency and replay are
  covered by tests.
- **Receipts and records.** The receipt email lists "Courses included" and
  links to My Learning. Account > Purchases lists the bundle with its courses.
  Studio > Shop > Digital orders has a *Course bundles* filter.

## 4. Access model

- **Snapshot.** At checkout start, `resource_payments.bundle_snapshot` records
  the name, the course ids, titles and order, and the price.
- **Grants.** At verification, `bundle_grants` gets one row per course in the
  snapshot.
  - Rows are append-only: an UPDATE is refused by a trigger.
  - Each row is unique per (purchase, course).
- **Access checks.** `has_course_purchase` counts an active purchase of the
  course itself **or** a grant from an active bundle purchase. Each source is
  independent.
- **Enrolment.** Existing enrolments and progress are never overwritten or
  duplicated, because enrolment reuses the existing idempotent path.
- **Lifetime and Circle.** Membership access is untouched. A bundle neither
  adds nor removes it.

## 5. Refunds

- **Full refund.** Staff record it after refunding in the Paystack dashboard,
  using the existing *Record refund* / *Revoke access* actions.
  - It ends only that purchase.
  - A course stays open if the learner has another source: a direct purchase,
    another bundle, or Lifetime.
  - Progress is kept.
- **Partial refund.** Staff record it after refunding in Paystack, with
  *Record partial refund* (`POST /admin/commerce/purchases/<ref>/partial-refund`).
  - It is a ledger note only. **Access is unchanged** (O30).
  - Records are append-only and idempotent by key.
  - The running total must stay below the amount paid; use the full refund
    for the full amount.
  - Partner sales are refused here, because they keep using the D2 partner
    refund flow.
- **No real refunds.** The platform never calls the Paystack refund API.

## 6. Tables (migration `d4b0c2e4f6a8`)

| Table / column | Purpose |
|---|---|
| `course_bundles` | one per Product; terms, disclosures, checkout mode, window |
| `course_bundle_programs` | ordered courses, unique per bundle |
| `course_bundle_prices` | KES/USD minor units, > 0, unique per currency |
| `bundle_grants` | per-purchase granted courses (append-only on UPDATE; RESTRICT on programme delete) |
| `purchase_partial_refunds` | partial refund notes (append-only); `recorded_by_id` SET NULL on account deletion |
| `resource_payments.course_bundle_id`, `.bundle_snapshot` | the payment's target and snapshot |
| `resource_purchases.course_bundle_id` | purchase target; partial unique index: one active purchase per user and bundle |
| `products` destination check | allows `bundle` |

All changes are additive. The downgrade refuses if any bundle payment or
bundle-destination product exists.

## 7. Limitations

- **No proration or upgrade credit** for courses already owned (O31).
- **No partner courses in bundles** (O29).
- **Partial refunds never change access.** Policy-based partial revocation is
  not built (O30).
- **Discounts** (D5) are not applied to bundles yet.
- **The product's single `price` field is ignored for bundles.** Shop cards and
  the product page show the bundle prices instead, but only while the bundle is
  on sale. When it isn't, the card shows the product's own price if staff left
  it visible, so hide that price for bundle products.
