# Commerce reporting, reconciliation and Batch D security review (D7)

Batch D7. Nothing here is deployed or commercially active. Every revenue stream is still behind its `commerce_activation` switch, and every switch is off on a fresh deployment.

## 1. Where to find it

Studio > Revenue > **Finance**. The page opens on **Report**. **Reconciliation** is the next tab. Both need `finance.view`, which the `admin` and `finance_manager` roles hold.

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
| Partner earnings *(liability)* | Partner shares in the append-only ledger for these sales, net of reversals and adjustments. **The money is owed to partners and is not WSF revenue.** |
| Affiliate commissions *(liability)* | Affiliate commissions in the ledger for these sales, net of reversals. **The money is owed to affiliates and is not WSF revenue.** |
| WSF retained, before unreconciled provider fees | Net sales minus partner earnings minus affiliate commissions. On every partner sale, charged = partner + WSF + commission. A partner-borne commission is already deducted from the partner's earnings, so it is not deducted twice. |
| Provider fees reconciled so far | Only fees staff have reconciled on partner sales. Other provider fees are unknown to the platform and are **not estimated**. |
| Owed to partners and affiliates, not yet paid *(liability)* | The sum of every ledger balance still owed, all time, as of today. |
| Payouts proposed or approved *(liability)* | Payouts not yet completed. **They are never shown as paid.** |
| Payouts completed | Payouts recorded as paid. A completed payout requires an external reference and a paid-on date (database check `ck_payouts_completion_evidence`). |

**Sponsorship metrics** are not money. They stay in each sponsorship's own aggregate report (`SPONSORED_LEARNING.md`), where groups of 1 to 4 learners are withheld.

## 3. Reconciliation (read only)

The check reads verified payments, purchases, bundle grants, discount redemptions, partner sales, ledger allocations, affiliate conversions, payouts and balances. **It never writes, repairs or moves money.** A test asserts that running it changes no row.

| Check | Severity | Meaning |
|---|---|---|
| `verified_without_access` | high | A verified payment has had no purchase for more than 15 minutes, a consumed payment has no purchase, or a bundle purchase has no course grants. |
| `provider_mismatch` | high | The provider reported a different amount or currency. |
| `incorrect_currency` / `incorrect_amount` | high | The discount snapshot, partner sale or affiliate conversion disagrees with the payment. |
| `discount_redemption` | medium | A discounted payment has no redeemed use. |
| `missing_partner_ledger` | high | A partner-course payment has no partner sale, or a partner sale has no ledger allocation. |
| `duplicate_revenue` | high | A sale or a commission is allocated more than once. |
| `unreconciled_refund` | medium / high | A refund is not reflected in the ledger, or partial refunds exceed the amount paid. |
| `access_without_source` | high | An active purchase is linked to an unpaid payment. |
| `duplicate_payout` | high | Completed payouts share one external reference. The database also refuses this through unique index `uq_payouts_external_reference`. |
| `negative_balance` | high | More has been paid or reserved than earned. |

**Repairs** go through the existing explicit, audited and idempotent actions:
- re-verify a payment;
- record a refund or partial refund;
- review a partner sale (release, hold or chargeback);
- post or reverse a ledger adjustment (each with an idempotency key);
- cancel or reconcile a payout.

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
| `finance_manager` | — | — | — | `finance.manage` and `finance.approve` |

**Defect found and fixed by the sweep:** a bare `POST /api/v1/partner/partners/<id>/programs/<id>/review` (no action) raised a 500. It now returns a 404, like any unknown action. The fix is a one-line default argument in `partner_portal.py`.

The existing Batch D suites also cover:
- **Cross-organisation isolation** in the partner portal: D3a and D3c, where every partner endpoint is checked with another organisation's member.
- **Concurrent verification callbacks:** exactly one conversion and one commission (D7 test).
- **Concurrent discount redemptions** (D5).
- **Duplicate payout references refused** by the database (D7 test).
- **Formula-safe CSV exports** (D1c, D5).

## 5. Privacy and retention (D7.5)

- **Legal inventory.** `legal_audit.SERVER_SIDE_RECORDS` now lists these Batch D records:
  - partner organisations and members;
  - agreements;
  - sales, adjustments and the ledger;
  - payouts and statements;
  - discount codes and redemptions;
  - affiliates, codes and commissions;
  - referral visit counts;
  - programme sponsorships;
  - partner course review history.

  `DATA_PROCESSING_REGISTER` gains three conditional rows. Every retention entry reads "no automatic period; financial-record retention is an owner/legal decision (O26)". **No period is invented.**
- **Browser storage.** The referral key `wsf_referral` and the visit counter were added in D6a (`TECHNOLOGY_INVENTORY`, consent-gated).
- **Account export** (`account_privacy.build_export`) now includes:
  - the member's partner memberships;
  - her discount uses;
  - her affiliate profile, agreements, codes and conversions.

  It excludes buyer identities, payment references, staff notes and review flags.
- **Account deletion.**
  - Financial records are kept and unlinked (SET NULL).
  - Partner membership and account-specific discount eligibility are deleted.
  - Staff references are detached.
  - Every user foreign key (95) is registered in `account_privacy.FK_TREATMENT`, and a test fails on any unregistered one.

## 6. Limitations

- Report periods use UTC dates. The statement timezone decision (O24) is still open.
- The provider fees WSF itself pays are not known to the platform, so "WSF retained" is shown before them. No estimate is made.
- The report covers verified payments in the resource and course pipeline. Shop orders and Circle or Lifetime memberships are reported elsewhere and are not part of Batch D.
- Reconciliation runs on request and is not scheduled. It returns at most what one request can read; volume is small today, so there is no pagination.
