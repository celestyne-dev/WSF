# Batch D architecture and traceability plan (D0)

> **Superseded in part (Batch D simplification, owner-approved).** The internal
> ledger (`ledger_entries`), payouts (`payouts`), monthly statements
> (`financial_statements`), the separate `finance.approve` step and referral
> visit counts (`affiliate_visit_daily`) described below were **removed before
> deployment**. Earnings are now derived from `partner_sales` /
> `affiliate_conversions` and their refund records, and payments made outside
> WSF are recorded as one-step `settlements`. Current behaviour:
> `PARTNER_FINANCIAL_OPERATIONS.md`, `AFFILIATES.md`, `COMMERCE_REPORTING.md`.
> The original design is on branch `claude/batch-d-full-original` (`28ebf8a`).

Batch D = original Learning Expansion Phases 9–12: partner-hosted paid courses, revenue ledger and payouts, partner self-service publishing, bundles, discounts, affiliates and sponsorship.

This is the plan written **before any Batch D code**. Each checkpoint section in `WSF_PLATFORM_HARDENING_PROGRESS.md` records what was actually built and tested. Where this plan and the code disagree, the code and the checkpoint record are right, and this file is updated.

## 1. What already exists (audit, production baseline `adccb22`, DB `e0a2c4e6f8b0`)

| Area | Existing implementation | Reuse in Batch D |
|---|---|---|
| Organizations | `organizations` (`app/models/people.py`): public profile, status draft/published/archived, no permissions | The **public profile** stays as is. A new `partner_profiles` row (1:1, optional) marks an approved **commercial learning partner**. A listing alone grants nothing. |
| Partnership inquiries | `partnership_inquiries` + notes (`app/models/commerce.py`): public inquiry pipeline new → … → active | Kept as the **inquiry/application** stage. A partner profile can link to the inquiry it came from. Inquiry statuses are not repurposed. |
| Sponsors | `sponsors` + `sponsor_placements`: website/editorial sponsorship campaigns with disclosure label, dates, public visibility | Reused for **program sponsorship** (D6b): a new link table attaches a Sponsor to learning programs. General website sponsorship is unchanged. |
| Authors / instructors | `authors`, program instructors | Unchanged. Partner staff are Users linked to a partner through a membership table, not Authors. |
| Roles | `roles`/`permissions`, code-defined map in `app/services/rbac.py`; global only | New **global** permissions for WSF finance staff (`finance.view`, `finance.manage`, `finance.approve`, `partners.manage`). Partner users get **no global role**: their rights come from an **organization-scoped membership** checked on every partner endpoint. |
| Learning programs | `learning_programs.provider_organization_id` (partner provider), `access_type` free/circle_only/product/external, `product_id`, `lifetime_access`, `certificate_enabled` | `provider_organization_id` stays the ownership link. New columns only where a decision must be stored (partner certificate approval, review state). |
| Products | `products` (one price, one currency, `purchase_destination` external/resource/course/none) | Bundles are Products with `purchase_destination = 'bundle'` and a bundle-program table. No second shop. |
| Orders | `orders`/`order_items`: administrative, not Paystack-backed | Not used for Learning checkout (as today). |
| Course checkout | `ResourcePayment` / `ResourcePurchase` with `learning_program_id` (`app/services/resource_payments.py`, `course_purchases.py`): snapshot at init, Paystack verify (amount, currency, email, reference), webhook + direct verification converge on one locked `consume_verified_resource_payment` | **The one checkout pipeline.** Partner courses, bundles, discounts and affiliate attribution all ride on it. The payment row gains a commercial snapshot. The ledger is written inside the same locked consume transaction. |
| Guest checkout and recovery | `purchase_first` mode, claim by verified email, access tokens | Unchanged; works for partner courses and bundles through the same purchase row. |
| Refunds | Manual record only: `revoke_purchase(status="refunded")` in `purchase_delivery.py`; no amount; no provider call. Paystack refund webhooks are ignored. | Kept. A new **refund recording** service records an amount against the purchase, writes ledger adjustments, and (for a full refund) calls the existing `revoke_purchase`. Still no provider call. |
| Circle / Lifetime | `has_circle_access`, `is_lifetime_eligible_program` (partner programs **forced excluded from Lifetime**) | Unchanged. Finding: a partner program can currently be `circle_only` (and Circle then opens it). Batch D adds **save-time** blocking for new partner `circle_only` without an approved agreement, and a reconciliation flag for any existing one. Access for existing rows is not changed, so no current entitlement is removed. |
| Certificates | `learning_certificates.py`: partner programs never issue WSF certificates | Kept as the default. A WSF-only approval flag can lift it per program (D2.7). |
| Audit | `audit_logs` via `log_action` (commits) | Every Batch D state change is audited. |
| Money | `app/services/money.py`: integer minor units, Decimal parsing, no floats; KES/USD | All Batch D amounts are **integer minor units** with an explicit currency. |
| Settings | `site_settings` JSON rows (e.g. `payment_settings`) | New `commerce_activation` row: every new revenue stream **off** by default. |
| Scheduled jobs | `flask publish-due-content` (retention etc.) | Discount reservation expiry can run there (D5); no new systemd unit. |
| Privacy | `account_privacy.py` export/deletion; payments SET NULL on account deletion, kept 6 years | Financial records follow the same rule: detached, never deleted with an account. |

## 2. Activation controls (D7.7, built in D1a)

`site_settings["commerce_activation"]`, admin-only (`finance.manage`), every flag **false** on deploy:

| Flag | What it opens | Also needs |
|---|---|---|
| `partnerCheckout` | WSF checkout for partner-hosted courses | active partner, active agreement covering the program and currency, revenue terms, disclosures |
| `partnerPublishing` | partner self-service drafts and submission | partner membership with editor role |
| `partnerPayouts` | creating payout proposals for partners | finance permission; agreement payout terms |
| `partnerBundles` | partner programs inside bundles | agreement `bundleEligible` **and** an approved allocation method (none is approved, so this stays blocked in code) |
| `bundles` | WSF bundle checkout | — |
| `discountCodes` | discount entry at checkout | an enabled code |
| `affiliateProgram` | affiliate attribution and conversions | active affiliate agreement |
| `affiliatePayouts` | affiliate payout proposals | — |
| `sponsoredDiscounts` | sponsor-linked discount codes | — |

Turning a flag on is audited. Existing WSF course, Resource, Circle and Lifetime checkout never reads these flags, so they cannot be disrupted.

## 3. Data model plan (all additive)

| Checkpoint | New tables / columns | Why it cannot reuse an existing model |
|---|---|---|
| D1a | `partner_profiles`, `partner_members`, `partner_agreements`, `partner_agreement_programs` | Organization is a public profile with no commercial state; inquiries are a sales pipeline, not a contract. |
| D1b | `partner_sales` (one immutable financial snapshot per verified payment), `ledger_entries` (append-only, DB trigger forbids UPDATE/DELETE), `resource_payments.commercial_snapshot` | No existing accounting model; Orders are administrative and not linked to Paystack. |
| D1c | `payouts`, `financial_statements` | — |
| D2 | `learning_programs.partner_certificate_approved*`, `resource_purchases.refunded_minor` | — |
| D3 | `learning_programs.review_status` + `learning_program_reviews`, `media.organization_id` | — |
| D4 | `bundle_programs`, `learning_access_grants`, `resource_payments.product_id` | Access must be per-program and independent of the purchase it came from. |
| D5 | `discount_codes`, `discount_redemptions` | — |
| D6a | `affiliates`, `affiliate_agreements`, `affiliate_conversions` (ledger reused with `party_type='affiliate'`) | — |
| D6b | `program_sponsorships` (Sponsor ↔ program) | Sponsor is reused; only the program link is new. |

The ledger is shared by partners and affiliates (`party_type`, `party_id`) so allocation limits can be checked in one place.

## 4. Financial calculation sequence (implemented in D1b)

For one verified sale, all integers in the payment currency's minor units:

1. `list_price` — the server price at initialization (snapshot).
2. `discount` — the approved discount applied at initialization (snapshot; 0 when none).
3. `charged` = the amount Paystack verified. It must equal `list_price − discount`, or the payment is held for reconciliation and nothing is recognised.
4. Agreed deductions, **only those the agreement lists**:
   - `processing_fee`: the actual fee when Paystack reports it; otherwise **unknown**, and the sale's partner earnings are held (not payable) until a fee reconciliation entry is posted.
   - `tax`: never computed (tax treatment is undecided). If the agreement lists tax as deductible, earnings are held until staff post a tax reconciliation.
5. `net` = `charged − known agreed deductions`.
6. Affiliate commission (D6a), borne as the agreement says (`wsf`, `partner` or `shared`). It comes out of the bearer's share and can never exceed it.
7. `partner_share` = `floor(net × partner_bps / 10 000)`. `wsf_share = net − partner_share`. The smallest-unit remainder goes to WSF (documented rounding rule).
8. Refunds and chargebacks use **cumulative pro-rata**: after a cumulative refund `R`, the partner's total reversal is `floor(partner_share × R / charged)`. Each refund posts the difference from the previous total, so a full refund reverses exactly `partner_share`, with no drift.

KES and USD are separate balances. Nothing converts between them.

## 5. Implementation order

D0 → D1a agreements → D1b ledger → D1c payouts and statements → D2 partner checkout → D3a scoped permissions → D3b partner dashboard and approval → D4 bundles → D5 discounts → D6a affiliates → D6b sponsorship → D7 verification.

The ledger is built before checkout, as instructed. Any change to this order is recorded in the progress file.

## 6. Original requirement traceability

Original rows are kept verbatim in `WSF_PLATFORM_HARDENING_PROGRESS.md` → "Requirement traceability". Each row's status is updated there at the checkpoint that delivers it.

| LE | Requirement | Planned checkpoint |
|---|---|---|
| 9 | Partner-owned programs | D1a (partner profile) + D2 |
| 9 | Partner contracts and commercial arrangements | D1a |
| 9 | Partner-hosted paid programs through WSF checkout | D2 |
| 9 | Provider and ownership attribution, checkout disclosures | D2 |
| 9 | Partner access exclusions | kept; D2 adds explicit approval paths |
| 9 | Refund responsibility | D1b rules + D2 recording |
| 9 | Certificate ownership rules | D2 |
| 10 | Append-only ledger, sale/refund entries, configurable share | D1b |
| 10 | Monthly statements per currency | D1c |
| 10 | Manual payout recording and reconciliation | D1c |
| 10 | Automated payouts | **not built (O13)** |
| 11 | Organization-scoped roles, drafts, staff approval, audit, isolation | D3a, D3b |
| 11 | Aggregate partner reporting | D3b |
| 12 | Bundles, bundle entitlements and refunds | D4 |
| 12 | Discount codes | D5 |
| 12 | Affiliate codes, attribution, commission ledger | D6a |
| 12 | Sponsored programs and disclosures | D6b |
| 12 | Reporting | D7 |
