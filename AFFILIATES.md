# Affiliates (Batch D6a)

This describes the affiliate programme built in Batch D6a: how affiliates are onboarded and approved, how referrals are attributed, how commission is calculated and tracked, and how occasional manual payments are recorded. It follows the same rules as the rest of Batch D (simplified, owner-approved):

- money is held in integer minor units;
- KES and USD are never combined;
- commission is derived from the verified conversion, never posted to a ledger;
- there is one checkout pipeline;
- no commercial term is invented.

**Nothing here is live on deploy.** Two activation flags control it, and both are off by default:
- `affiliateProgram` covers applications, referral codes and links.
- `affiliatePayouts` ("Recording manual payments to affiliates") covers recording payments to affiliates.

No affiliate agreement exists until staff create one with terms the owner has approved.

## 1. Who is an affiliate

An affiliate is an `Affiliate` record linked to one existing account. That account holds at most one affiliate record.

| Field | Meaning |
|---|---|
| `kind` | `individual`, `organization`, `partner` or `community` (context only) |
| `organization_id`, `partner_id` | optional context links. **They never grant partner or organisation privileges.** |
| `status` | `applied` → `approved` → `suspended` / `terminated`, or `applied` → `rejected` |
| `payout_eligible` | default **false**. Only `finance.manage` can change it |
| `internal_notes` | staff only, never shown to the affiliate |

### Onboarding

- **Applications.** A signed-in user applies at `/account/affiliate`, which only works while `affiliateProgram` is on. Staff can also create a record for an existing account.
- **Approval.** Approving changes the affiliate's status and nothing else. It grants no learning-partner rights, no Studio access and no staff role. A test checks this.
- **Reasons.** Suspension, termination and rejection each need a written reason.
- **Termination** ends the active agreement and retires every code.
- **Suspension** stops new attribution immediately. Commission already recognised stays on the conversion.

## 2. Agreements (versioned)

`AffiliateAgreement` rows are numbered `v1`, `v2`, and so on, per affiliate. At most one agreement per affiliate is **active**, and a partial unique index enforces that.

| Term | Notes |
|---|---|
| `commission_kind` | `percentage` (`commission_bps`, 1–10000) or `fixed` (`commission_fixed`, per-currency minor units) |
| `basis` | `amount_paid`, the only basis: the amount the customer actually paid, after any discount |
| `currencies` | any of KES and USD |
| `scope` / `targets` | `all` WSF items, or selected resources, courses and bundles |
| `partner_courses_eligible` | default false (see §5) |
| `attribution_days` | how long a link referral counts. **No default**, so it must be set before activation |
| `holding_days` | days before commission becomes payable. **No default** |
| `minimum_payout` | per currency; empty means none agreed |
| `payout_terms`, `terms_document_reference` | references only; no contract text is generated |
| `recurring_commission` | constrained to **false** in the database (no recurring commission) |
| `effective_from`, `expires_on` | dates |

### Agreement rules

- **Who can do what.**
  - Agreements are drafted by `partners.manage`.
  - **Activating** one needs `finance.manage`, plus an approved affiliate and complete terms. There is one approval step.
  - Activating a new version supersedes the old one.
- **Frozen once active.** An agreement that has been activated can't be edited (409 `agreement_frozen`). A change means a new version.
- **Terms are copied per sale.** Each conversion stores the agreement id, its version and a full `terms_snapshot`, so a later version never alters a past commission.

## 3. Referral codes and links

- **Codes.**
  - Codes are random `WSF-XXXXXXXX`, or a staff-chosen code of letters, digits and hyphens.
  - A run of seven or more digits is refused, so a phone number can't be used as a code.
  - Codes never contain personal data.
- **Links.**
  - Links are built only by the link generator: `/api/v1/affiliate/links`.
  - They point at an **internal** path, either an eligible item page or the home, learning, resources or shop sections, with `?ref=CODE` added.
  - Outside URLs are refused, so there is no open redirect.
- **What a code can't change.** A code can't change a price, apply a discount or grant any permission. The referral payload sent at checkout carries only the code and its source. Any other field, such as an amount or a commission, is ignored, and a test sends one to prove it.
- **Retiring.** A retired code stops new attribution. Its past conversions are kept.

## 4. Attribution (consent-aware, no fingerprinting)

Owner decisions O34 and O35 (see the progress document) record the rules below.

### What counts

| Source | How it is captured | Validity |
|---|---|---|
| `checkout_code` | the buyer types a code in the "Referral code" field at checkout | refused with a clear message if invalid, expired, ineligible or a self-referral |
| `link` | `?ref=CODE` on any public page | silently ignored if invalid; counts only within the agreement's `attribution_days` |

- **Precedence.** A code the buyer typed always wins over a link. Between links, the most recent one wins.
- **Storage.** Without consent, a link is kept **in page memory only**: it is lost on reload and never written to the browser. With **Marketing** consent it is stored in `localStorage` (`wsf_referral`) for up to 365 days, and the agreement period still applies on the server. Withdrawing consent deletes it.
- **Visit counts are deferred.** Link visits are not counted or sent anywhere; only verified purchases are attributed.
- **No hidden tracking.** There are no cookies, fingerprinting or third-party trackers.
- **Notice.** Visitors who arrive through a link see a notice naming the referrer, with the approved disclosure text and a "Remove referral" button.

## 5. Conversions and commission

A conversion is created **only** when a payment is verified through the existing payment pipeline, in `consume_verified_resource_payment`. Checkout start, failed payments, abandoned payments and repeat callbacks create nothing. A conversion is unique per payment, so a duplicate callback never creates a second commission.

### Commission arithmetic

The arithmetic uses integers only.
- **Percentage:** `amount_paid × bps // 10000`, rounded down to the minor unit.
- **Fixed:** the agreed amount for that currency. A currency with no amount set earns nothing.

### Caps

- **The cap.** Commission is capped so it can never exceed the revenue of the party paying it. If it is capped, the conversion is flagged `commission_capped`.
- **WSF items** (resources, WSF courses, WSF bundles): WSF pays the commission. It can't exceed the amount paid.
- **Partner courses** are excluded unless **both** of these are true:
  - the affiliate agreement allows partner courses;
  - the partner's agreement has `affiliate_eligible` and names who pays the commission (`affiliateCommissionBearer`: `wsf`, `partner` or `shared`).

  The commission is then written into the sale's commercial snapshot. The partner-sale constraint (`partner + WSF + commission = charged`) holds, and the commission is capped at the paying party's share. A test checks every split.
- **Bundles** can only contain WSF programmes; partner programmes are refused until O29 is approved. A bundle is therefore a WSF item, and its cap is the amount paid.

### Review safeguards

Review signals **hold** a conversion for a person to look at. They never reject one automatically, and nothing is presented as an accusation.

| Flag | Trigger |
|---|---|
| `affiliate_not_active` | the affiliate was suspended or terminated before verification |
| `possible_self_referral` | the buyer's email matches the affiliate's after lower-casing and removing a `+tag` (the same account, or for guests the same email, is refused at checkout) |
| `repeat_buyer` | the same buyer converted for the same affiliate within 24 hours |
| `high_volume` | more than `AFFILIATE_REVIEW_HOURLY_THRESHOLD` (default 20) conversions in an hour |

Staff with `finance.manage` can **hold**, **clear** or **reject** a conversion. Hold and reject need a note. Rejection is final and sets the current commission to zero.

### Refunds and chargebacks

These are re-derived and idempotent:
- **Full refund:** the commission is fully reversed.
- **Partial refund:** the reversal is pro rata, rounded down. Bundle partial refunds and partner-sale refunds are included.
- **Chargeback:** WSF sales use the conversion's chargeback action; partner sales use the partner dispute flow. The commission is held while the dispute is open. A won dispute restores it and a lost one reverses it.

The conversion **is** the commission record. Its original commission is frozen; the current commission is always re-derived from the purchase's refund records, partial refunds, sale adjustments and chargebacks (`affiliates.desired_commission`), so a retry or replay never changes it twice.

## 6. Balances and manual payments

- **Figures per currency** (derived, nothing stored): commission after refunds (earned), paid (`settled_minor` on each conversion), unpaid, pending (holding period or held for review) and ready to be paid. A refund after payment shows as **to recover**.
- **Recording a payment.** Affiliates are paid occasionally and manually, outside WSF. Staff record the payment in *Finance → Settlements* exactly as for partners (see `PARTNER_FINANCIAL_OPERATIONS.md` §6): one step, with the external reference, date paid, optional method and note, and explicit confirmation. The amount is the previewed net; it covers every payable conversion for that affiliate and currency.
- **Conditions.** `affiliatePayouts` on, an approved affiliate, `payout_eligible`, and the agreed minimum (if any). Recoveries can be recorded at any time.
- **Duplicate protection.** The external reference is unique per currency, a repeated request returns the existing record, and concurrent requests are serialised. **No money is moved by the platform.**

## 7. Affiliate dashboard (`/account/affiliate`)

The dashboard shows only the affiliate's own data:
- status and agreement summary (rate or amount, currencies, period, holding days);
- the approved disclosure text;
- the link generator for eligible items;
- codes;
- conversions;
- balances;
- payments recorded by WSF (amount, date, reference).

It never shows:
- buyer names, emails or contact details;
- payment references;
- learner records;
- other affiliates' earnings;
- partner agreement terms or partner revenue;
- unrelated WSF finance.

Conversions show the item title, currency, amount, commission, state and date.

## 8. Studio (`/admin/affiliates`)

| Area | Permission |
|---|---|
| list, create, detail, status, agreements (draft), codes | `partners.manage` |
| `payout_eligible` | `finance.manage` |
| activate agreement | `finance.manage` |
| conversions list, report | `finance.view` |
| review (hold, clear, reject), chargebacks | `finance.manage` |
| disclosure text | `partners.manage` |

## 9. Disclosures

- **The text.** Staff write and approve the disclosure text in Studio (SiteSetting `affiliate_disclosure`). Nothing is composed automatically.
- **Where it appears.** It is shown in the referral notice on landing pages and in the affiliate dashboard. Affiliates are expected to use it alongside their own links.
- **No made-up claims.** The platform never adds claims such as "this doesn't affect the price" or "every referral earns a commission".

## 10. API summary

- **Public:**
  - `GET /api/v1/referrals/<code>` (validity, display name and disclosure only).
- **Affiliate:** `/api/v1/affiliate/me`, `apply`, `links`, `conversions`, `balances`, `payments`.
- **Admin:** `/api/v1/admin/affiliates`, plus `.../settings`, `.../report`, `.../conversions`, `.../conversions/<id>/review` and `.../conversions/<id>/chargeback`, `.../<id>`, `.../<id>/status`, `.../<id>/agreements` and `.../<id>/codes`, `.../agreements/<id>`, `.../agreements/<id>/activate` and `.../agreements/<id>/end`, and `.../codes/<id>/retire`.
- **Checkout:** every checkout start (guest, account course, resource and bundle) accepts an optional `referral: {code, source, capturedAt}`.

## 11. Data and privacy

- **Account deletion.** `affiliates.user_id` is **retained**, set to NULL, on account deletion. The record stays for financial history and the display name is kept (see limitations). Staff-actor foreign keys are detached.
- **Conversion rows** have a database trigger that freezes their financial fields. Only review and dispute state can change.

## 12. Migration

`d6a2c4e6f8b0_affiliates` (down-revision `d5c1e3f5a7b9`). It does two things:
- creates `affiliates`, `affiliate_agreements`, `affiliate_codes` and `affiliate_conversions` (with `settled_minor` and the freeze trigger, which lets only review, dispute and `settled_minor` change);
- adds `resource_payments.affiliate_snapshot`.

It is additive. The downgrade refuses while any conversion or affiliate settlement exists.

## 13. Before activation (owner)

1. **Approve the commercial terms:**
   - rates or amounts;
   - attribution period;
   - holding period;
   - minimum payment;
   - who pays on partner courses;
   - tax treatment of affiliate payments;
   - the affiliate agreement document (O12).
2. Approve the disclosure text.
3. Approve the review thresholds (O35), or change `AFFILIATE_REVIEW_HOURLY_THRESHOLD`.
4. Turn on `affiliateProgram`. Turn on `affiliatePayouts` only once the payment process is agreed.

## 14. Known limitations

- **Rejected partner-borne commission.** If a partner-borne commission is later rejected, the partner sale's recorded split isn't rewritten. The partner deduction stays as recorded at sale time; there are no manual adjustments in the simplified model, so any correction is agreed with the partner outside WSF (owner decision).
- **Display name after deletion.** The affiliate's display name is kept after account deletion, for financial history.
- **Visit counting is deferred.** Only verified purchases are attributed.
- **One commission basis.** The only basis is the amount paid. There is no recurring commission and no multi-touch attribution.
- **Review heuristics are simple** (repeat buyer within 24 hours, hourly volume). They hold a conversion for review and never decide anything on their own.
