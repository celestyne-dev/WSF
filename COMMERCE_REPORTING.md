# Commerce reporting, reconciliation and Batch D security review (D7)

Batch D7, simplified with the rest of Batch D (no ledger, payouts or statements; see `PARTNER_FINANCIAL_OPERATIONS.md`). Nothing here is deployed or commercially active. Every revenue stream is still behind its `commerce_activation` switch, and every switch is off on a fresh deployment.

## 1. Where to find it

Studio > Revenue > **Finance** has four tabs: **Overview** (this report), **Sales**, **Settlements** and **Reconciliation**, plus a link to the Paystack Dashboard (Paystack is authoritative for payment status). All need `finance.view`, which the `admin` and `finance_manager` roles hold. The commerce activation switches are in **Settings → Payments**.

| Endpoint | Permission | Effect |
|---|---|---|
| `GET /api/v1/admin/finance/report?from=YYYY-MM-DD&to=YYYY-MM-DD` | `finance.view` | read only |
| `GET /api/v1/admin/finance/reconciliation` | `finance.view` | read only |

- The report's date range is optional. It defaults to the current month, up to today (UTC).
- The range may cover at most 366 days. A range that is reversed, invalid or longer than that returns 422.

## 2. Report definitions

Each figure is reported per currency, in integer minor units, and formatted by the server. **KES and USD are never added together.** The page has no total across currencies.

| Figure | Definition |
|---|---|
| Gross verified sales | Amounts customers paid on payments the provider verified (`verified` or `consumed`), counted by `paid_at` within the period. **Pending, failed and abandoned checkouts are never counted.** |
| By kind | Resources, WSF courses, partner courses and bundles, each with a count and an amount. |
| Discounts given | Taken from the discount snapshot on each payment. List price equals gross plus discounts. |
| Refunds recorded | Per payment: the largest of the full refund, the sum of partial refunds, and the partner-sale refund adjustments. The same refund is never counted twice. |
| Chargebacks not won | Recorded chargebacks on partner sales. |
| Net sales | Gross minus refunds and chargebacks. |
| Partner earnings *(liability)* | Partner allocations derived from these sales (frozen terms, net of refund and chargeback reversals). **The money is owed to partners and is not WSF revenue.** |
| Affiliate commissions *(liability)* | Affiliate commissions derived from the conversions on these sales, net of refunds, chargebacks and rejections. **The money is owed to affiliates and is not WSF revenue.** |
| WSF retained, before unreconciled provider fees | Net sales minus partner earnings minus affiliate commissions. On every partner sale, charged = partner + WSF + commission. A partner-borne commission is already deducted from the partner's earnings, so it is not deducted twice. |
| Provider fees reconciled so far | Only fees staff have reconciled on partner sales. Other provider fees are unknown to the platform and are **not estimated**. |
| Owed to partners, not yet settled *(liability)* | Earned minus settled over every manually settled partner sale, all time, as of today. Sales settled by a Paystack split are excluded. |
| Owed to affiliates, not yet paid *(liability)* | The same for affiliate conversions. |
| Settlements recorded as paid in the period | Sum of settlement records (kind `settlement`) with a paid-on date in the period. Each needs an external reference and a paid-on date. |
| To recover | Amounts already paid to a partner or affiliate that a later refund or chargeback reversed (all time). Recovery is never automatic. |
| Recoveries recorded in the period | Sum of settlement records of kind `recovery` with a paid-on date in the period. |

**Sponsorship metrics** are not money. They stay in each sponsorship's own aggregate report (`SPONSORED_LEARNING.md`), where groups of 1 to 4 learners are withheld.

## 3. Reconciliation (read only)

The check reads verified payments, purchases, bundle grants, discount redemptions, partner sales, affiliate conversions and settlement records. **It never writes, repairs or moves money.** A test asserts that running it changes no row.

| Check | Severity | Meaning |
|---|---|---|
| `verified_without_access` | high | A verified payment has had no purchase for more than 15 minutes, a consumed payment has no purchase, or a bundle purchase has no course grants. |
| `provider_mismatch` | high | The provider reported a different amount or currency. |
| `incorrect_currency` / `incorrect_amount` | high | The discount snapshot, partner sale or affiliate conversion disagrees with the payment. |
| `discount_redemption` | medium | A discounted payment has no redeemed use. |
| `missing_partner_sale` | high | A partner-course payment has no partner sale. |
| `duplicate_revenue` | high | A sale or a commission is allocated more than once. |
| `unreconciled_refund` | medium / high | A refund is not reflected in access or partner earnings, or partial refunds exceed the amount paid. |
| `access_without_source` | high | An active purchase is linked to an unpaid payment. |
| `recovery_due` | medium | A partner sale or affiliate conversion was paid out and a later refund or chargeback reduced it: the difference must be recovered (agreed with the party, then recorded). |
| `duplicate_settlement` | high | A sale settled by a Paystack split was also settled manually. |
| `settlement_mismatch` | high | A settlement's amount differs from the sum of the records it covers, or has the wrong sign. Duplicate references are refused by the database (`uq_settlements_external_reference`). |

**Repairs** go through the existing explicit, audited and idempotent actions:
- re-verify a payment;
- record a refund or partial refund;
- review a partner sale (release, hold or chargeback);
- record a settlement or a recovery (Finance → Settlements).

No bulk or automatic repair exists. Adding one needs an owner decision.

## 4. Security review of Batch D endpoints (D7.4)

`backend/tests/test_commerce_security_d7.py` builds its route list from the **live URL map**, so a new route cannot escape it. It covers every method on:
- `/api/v1/admin/{affiliates,commerce,finance,sponsorships}/…` (at least 55 routes);
- `/api/v1/partner/partners/<id>/…`;
- `/api/v1/affiliate/…`.

| Caller | Staff routes | Partner portal routes | Affiliate self-service | Finance routes |
|---|---|---|---|---|
| Anonymous | 401 | 401 | 401 | 401 |
| Member with no role | 403 | 403 or 404 (no membership) | own record only; never another person's data; never 5xx | 403 |
| `editor`, `partnerships_manager` | — | — | — | 403 |
| `admin` (`finance.view` only) | read | — | — | GET only; every write is 403 |
| `finance_manager` | — | — | — | `finance.manage` (one approval step; `finance.approve` no longer exists) |

**Defect found and fixed by the sweep:** a bare `POST /api/v1/partner/partners/<id>/programs/<id>/review` (no action) raised a 500. It now returns a 404, like any unknown action. The fix is a one-line default argument in `partner_portal.py`.

The existing Batch D suites also cover:
- **Cross-organisation isolation** in the partner portal: D3a and D3c, where every partner endpoint is checked with another organisation's member.
- **Concurrent verification callbacks:** exactly one conversion and one commission (D7 test).
- **Concurrent discount redemptions** (D5).
- **Duplicate settlement references refused** by the database (D7 and D1c tests).
- **Formula-safe CSV exports** (D5).

## 5. Privacy and retention (D7.5)

- **Legal inventory.** `legal_audit.SERVER_SIDE_RECORDS` now lists these Batch D records:
  - partner organisations and members;
  - agreements;
  - partner sales and refund/chargeback records;
  - settlements (manual payments and recoveries);
  - discount codes and redemptions;
  - affiliates, codes and commissions;
  - programme sponsorships;
  - partner course review history.

  `DATA_PROCESSING_REGISTER` gains three conditional rows. Every retention entry reads "no automatic period; financial-record retention is an owner/legal decision (O26)". **No period is invented.**
- **Browser storage.** The referral key `wsf_referral` was added in D6a (`TECHNOLOGY_INVENTORY`, Marketing consent). Referral visit counting is deferred and no longer exists.
- **Account export** (`account_privacy.build_export`) now includes:
  - the member's partner memberships;
  - their discount uses;
  - their affiliate profile, agreements, codes and conversions.

  It excludes buyer identities, payment references, staff notes and review flags.
- **Account deletion.**
  - Financial records are kept and unlinked (SET NULL).
  - Partner membership and account-specific discount eligibility are deleted.
  - Staff references are detached.
  - Every user foreign key (90) is registered in `account_privacy.FK_TREATMENT`, and a test fails on any unregistered one.

## 6. Limitations

- Report periods use UTC dates. (Monthly statements were removed, so the statement timezone decision O24 no longer applies.)
- The provider fees WSF itself pays are not known to the platform, so "WSF retained" is shown before them. No estimate is made.
- The report covers verified payments in the resource and course pipeline. Shop orders and Circle or Lifetime memberships are reported elsewhere and are not part of Batch D.
- Reconciliation runs on request and is not scheduled. It returns at most what one request can read; volume is small today, so there is no pagination.
