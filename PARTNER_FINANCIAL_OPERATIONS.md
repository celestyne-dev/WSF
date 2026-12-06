# Partner financial operations (Batch D1)

How WSF records partner revenue, keeps the ledger, pays partners manually and
produces statements. This describes **mechanics only**. No rate, fee, tax
treatment, minimum, holding period or liability rule is set by the platform.
Each one is entered per agreement once the owner has agreed it in writing
(see the decision register in `WSF_PLATFORM_HARDENING_PROGRESS.md`, items
O7–O27). Every example below uses **fictional** figures.

Code: `backend/app/services/ledger.py`, `payouts.py`, `statements.py`,
`partners.py`; models `app/models/finance.py` and `app/models/partners.py`.
Studio: *Revenue → Learning partners* and *Revenue → Finance*.

## 1. Principles

- **Integer minor units only.** Amounts are stored, summed and compared as
  integers (cents). Floating point is never used: the browser parses typed
  amounts from strings (`frontend/src/utils/commerceInput.js`), and the
  server formats amounts for display.
- **KES and USD are separate ledgers.** Balances, payouts and statements are
  always per party *and* per currency. Nothing converts between them.
- **Append-only.** `ledger_entries`, `sale_adjustments` and
  `financial_statements` reject UPDATE and DELETE at the database level
  (trigger `wsf_append_only`). `partner_sales` may only change its
  reconciliation status columns. A mistake is corrected with a new entry
  (a reversal or adjustment), never by editing.
- **Terms are frozen per sale.** When a sale is recognised, the agreement's
  terms are copied into `partner_sales.terms_snapshot`. Later agreement
  versions never change the earnings on earlier sales.
- **Only verified money.** A sale is recognised only inside the existing
  verified-payment transaction (`consume_verified_resource_payment`). The
  webhook and direct verification both converge there, and recognition is
  idempotent on the payment.
- **No imaginary deductions.** A processing fee or tax is deducted only when
  the agreement lists it **and** its actual amount is known: from Paystack's
  verified `fees` field, or entered by finance staff from a source document.
  Until then the status is `unknown` and the sale stays held (not payable).
- **WSF never moves money.** Payouts are made outside the platform (bank or
  M-Pesa) and recorded afterwards with their external reference. No bank
  account numbers or credentials are stored.

## 2. Calculating partner earnings for one sale

```
charged      = list price − discount                (what the customer paid)
deductions   = actual fee (if agreed and known) + actual tax (if agreed and known)
net          = max(0, charged − deductions)
base         = floor(net × partnerShareBps / 10000)
base        −= affiliate commission, if the partner bears it
               (or floor(commission × partnerShareBps / 10000) if shared)
earnings     = max(0, base) − reversals for refunds/chargebacks (§4)
```

**Rounding.** Each floor rounds toward zero, and the remainder (at most one
minor unit per step) stays with WSF. The database checks that
`partner_share + wsf_share + affiliate_commission = charged` on each sale
row.

*Fictional example.* Agreement FICT-001 sets the partner share at 6000 bps
and deducts actual processing fees. A learner pays KES 5,000.00 (500000), and
Paystack reports a fee of KES 145.00 (14500). net = 485500, and
base = floor(485500 × 6000 / 10000) = 291300 (KES 2,913.00).

## 3. Ledger entry types

| Type | Effect on the partner's balance |
|---|---|
| `sale_allocation` | + base when a verified sale is recognised |
| `fee_adjustment` / `tax_adjustment` | − the change once the actual fee or tax is reconciled |
| `refund_adjustment` | − the partner's share of a refund (§4) |
| `chargeback_adjustment` / `chargeback_reversal` | − on chargeback; + when the dispute is won |
| `manual_adjustment` / `adjustment_reversal` | ± staff correction, with a reason and an idempotency key; a reversal cancels one exactly |
| `commission_allocation` | affiliate earnings (affiliate ledger, D6) |
| `payout_reserved` / `payout_released` | change only the *reserved* column (payout approved / cancelled or failed) |
| `payout_completed` | − amount and − reservation when a payout is recorded as paid |

Sale-linked entries are posted as **re-truing deltas**. Each event
recomputes the partner's correct total for the sale and posts only the
difference from what is already posted. Replays are safe and the sum always
matches the formula.

## 4. Refunds and chargebacks

Refunds and chargebacks are **recorded**, never executed (refunds are
issued in Paystack by an authorised person). Each event needs an external
reference. Replaying the same reference is a no-op, and the total can never
exceed the amount charged (`exceeds_refundable`).

The agreement's liability rule decides how much of the partner's base `E` a
cumulative return `R` on a sale charged `C` reverses:

| Rule | Partner reversal |
|---|---|
| `pro_rata` | floor(E × R / C) |
| `partner` | min(R, E): the partner absorbs it first |
| `wsf` | min(E, max(0, R − (C − E))): WSF's portion absorbs it first |

*Fictional example.* C = 10000, E = 5000, and a refund of R = 6000 gives a
reversal of 3000 under pro_rata, 5000 under partner and 1000 under wsf.

A chargeback marks the sale `disputed` and holds it. If the dispute is won,
the chargeback reversal restores the earnings; if it is lost, they stay
reversed. Owner decision O7c (who bears refunds and chargebacks) must be made
before any agreement is approved, because the rule is required on approval.

## 5. Balances (per partner, per currency)

| Figure | Meaning |
|---|---|
| outstanding | sum of every ledger amount (what WSF owes the partner; may be negative) |
| held (pending) | positive sale earnings still in the holding period, with fee/tax unknown, or with an open dispute |
| reserved | amounts on approved payouts not yet completed |
| paid | total of completed payouts |
| **eligible** | outstanding − held − reserved |

A negative balance (refunds after payouts) is shown as such and offsets
future earnings. Nothing is clawed back automatically.

## 6. Manual payouts

```
propose (finance.manage) → approve (finance.approve) → record payment (finance.manage) → reconcile
            ↘ reject                   ↘ cancel / mark failed (reservation released)
```

- Payouts require the `partnerPayouts` activation switch, which is off by
  default, and a partner marked payout-eligible.
- A payout can't exceed the eligible balance or fall below the agreement's
  minimum (if one was agreed).
- Approval re-checks the balance under a row lock and reserves the amount.
  Only one open payout per party and currency is allowed (a unique index),
  so the same earnings can't be paid twice. This is tested with concurrent
  requests.
- Recording a payment needs the external reference, the date paid (not in
  the future) and an explicit confirmation. An external reference can be
  used on only one payout per currency.
- `FINANCE_REQUIRE_SEPARATE_APPROVER=true` stops the proposer from approving
  their own payout.
- A completed payout is never edited. Correct an error with a manual
  adjustment and a new payout.

## 7. Statements

- Statements are monthly, per party and currency, using calendar months in
  `COMMERCE_REPORTING_TIMEZONE` (default UTC). Entries are counted by their
  posting time, which is never back-dated.
- Each statement shows: opening balance, verified sales, refunds,
  chargebacks, revenue allocation, deductions, refund/chargeback
  adjustments, affiliate adjustments, manual adjustments, payouts, closing
  balance and outstanding payable, plus one line per ledger entry.
- No customer personal data is included.
- **Preview** is computed live. **Finalize** (finance.approve, for ended
  months only) stores an immutable snapshot. Recomputing the period later
  gives the same figures (tested).
- CSV exports label every amount as minor units. Cells beginning with
  `= + - @` are prefixed with an apostrophe to guard against formula
  injection.
- Partners see only their own **finalized** statements and payouts, in the
  partner portal (`/api/v1/partner/...`). Access depends on the member role:
  owner or finance viewer.

## 7a. Where sales come from (D2)

Partner sales come only from the existing course checkout, and only while
the `partnerCheckout` switch is on (it is off by default). At checkout start
the server stores the agreement terms, list price and buyer disclosures on
the payment (`commercial_snapshot`). When Paystack confirms the payment, the
sale is recognised with those frozen terms in the same transaction that
grants the course.

To refund a partner sale, record it in **Finance → Sales**, not in Digital
orders, which refuses partner sales. For a full refund you may also end the
buyer's access. A partial refund never ends access.

## 8. Roles

| Permission | Who | Allows |
|---|---|---|
| `partners.manage` | admin, finance_manager | partner records, members, draft agreements |
| `finance.view` | admin, finance_manager | sales, ledger, balances, payouts, statements (read) |
| `finance.manage` | finance_manager | reconcile fee/tax, record refunds/chargebacks, adjustments, propose/record/close payouts, activation switches |
| `finance.approve` | finance_manager | approve/activate agreements, approve payouts, finalize statements |

`super_admin` holds every permission. New permissions need
`flask seed-roles` after deploy.

## 9. What is intentionally not decided here

The merchant-of-record role, Paystack authorisation to collect for third
parties, tax/VAT/withholding, specific rates, deductible fees, minimums,
holding periods, refund windows, cross-border settlement and Circle/Lifetime
partner compensation. The platform stores whatever the signed agreement
says and refuses to approve an agreement with required terms missing.
