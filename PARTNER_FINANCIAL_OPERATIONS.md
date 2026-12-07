# Partner financial operations (Batch D1, simplified)

How WSF records partner revenue, works out what each partner is owed, and
records the payments it makes to partners outside the platform. This
describes **mechanics only**. No rate, fee, tax treatment, minimum, holding
period or liability rule is set by the platform. Each one is entered per
agreement once the owner has agreed it in writing (see the decision register
in `WSF_PLATFORM_HARDENING_PROGRESS.md`). Every example below uses
**fictional** figures.

> **Simplified model (owner-approved).** WSF is a career development and
> learning platform, not an accounting system. There is **no internal
> ledger, no payout approval chain, no reservation and no monthly
> statement**. What a partner has earned is derived from verified sales and
> their recorded refunds and chargebacks. A settlement is one record, made
> after the money was paid outside WSF. The full original design is kept on
> branch `claude/batch-d-full-original` (commit `28ebf8a`).

Code: `backend/app/services/partner_sales.py` (recognition and derived
earnings), `settlements.py` (manual settlements), `partners.py`
(agreements); models `app/models/finance.py` and `app/models/partners.py`.
Studio: *Revenue → Learning partners* and *Revenue → Finance*.

## 1. Principles

- **Integer minor units only.** Amounts are stored, summed and compared as
  integers (cents). Floating point is never used: the browser parses typed
  amounts from strings (`frontend/src/utils/commerceInput.js`), and the
  server formats amounts for display.
- **KES and USD are always separate.** Every figure is per party *and* per
  currency. Nothing converts between them.
- **Paystack is authoritative for payment status; WSF owns purchases and
  access.** A sale exists only for a Paystack-verified payment.
- **Terms are frozen per sale.** When a sale is recognised, the agreement's
  terms are copied into `partner_sales.terms_snapshot`. Later agreement
  versions never change the earnings on earlier sales. The snapshot columns
  are frozen by a database trigger; only the reconciliation status columns
  and `settled_minor` may change.
- **Derived, not posted.** A partner's earnings on a sale are always
  recomputed from the snapshot and the sale's recorded refunds and
  chargebacks, so rounding never drifts and a replay changes nothing.
- **Append-only evidence.** `sale_adjustments` (refunds, chargebacks, fee
  and tax records) and `settlements` reject UPDATE and DELETE at the
  database level (trigger `wsf_append_only`). A mistake is corrected with a
  new record, never by editing.
- **No imaginary deductions.** A processing fee or tax is deducted only when
  the agreement lists it **and** its actual amount is known: from Paystack's
  verified `fees` field, or entered by finance staff from a source document.
  Until then the sale is held (not payable). Paystack does not return its
  processing fee on a refund; WSF records only what actually happened.
- **WSF never moves money.** Partners are paid outside the platform (bank,
  M-Pesa or Paystack) and the payment is recorded afterwards with its
  external reference. No bank account numbers or credentials are stored. No
  transfer, split or payout API is called.

## 2. Partner earnings for one sale

```
charged      = list price − discount                (what the customer paid)
deductions   = actual fee (if agreed and known) + actual tax (if agreed and known)
net          = max(0, charged − deductions)
base  E      = floor(net × partnerShareBps / 10000)
E           −= affiliate commission, if the partner bears it
               (or floor(commission × partnerShareBps / 10000) if shared)
earned       = E − reversal for refunds/chargebacks (§4), never below 0
```

**Rounding.** Each floor rounds toward zero, and the remainder stays with
WSF. The database checks that `partner_share + wsf_share +
affiliate_commission = charged` on each sale row.

*Fictional example.* Agreement FICT-001 sets the partner share at 6000 bps
and deducts actual processing fees. A learner pays KES 5,000.00 (500000), and
Paystack reports a fee of KES 145.00 (14500). net = 485500, and
E = floor(485500 × 6000 / 10000) = 291300 (KES 2,913.00).

## 3. Records kept

| Table | Holds |
|---|---|
| `partner_agreements` | versioned terms, approval status, settlement method, optional Paystack subaccount reference |
| `partner_sales` | one row per verified partner-course payment: frozen terms, amounts, fee/tax status, dispute status, `settled_minor` |
| `sale_adjustments` | append-only refunds, chargebacks, dispute outcomes, actual fee and tax records, each with its external reference |
| `settlements` | append-only: one row per payment made to (or recovery received from) a partner or affiliate |

## 4. Refunds and chargebacks

Refunds and chargebacks are **recorded**, never executed (refunds are
issued in Paystack by an authorised person). Each event needs an external
reference. Replaying the same reference is a no-op, and the total can never
exceed the amount charged (`exceeds_refundable`). Full and partial refunds
are both recorded. A full refund may also end the buyer's access; a partial
refund never does, and access the buyer obtained independently (another
purchase, a bundle, a sponsorship) is never removed.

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
the earnings are restored; if it is lost, they stay reversed.

**Refund after the partner was paid.** If a sale was already settled and a
refund then reduces what the partner earned, the difference becomes a
**recovery due** (owed is negative). It is flagged in Finance (Sales,
Settlements, Overview) and in the reconciliation check (`recovery_due`).
WSF does **not** assume Paystack recovers it and nothing is deducted
automatically: staff agree the recovery with the partner, and record it
when received (§6). A recovery due is automatically netted against new
amounts owed to the same partner in the same currency at the next
settlement.

## 5. Figures per partner and currency

All derived from `partner_sales` (nothing is stored):

| Figure | Meaning |
|---|---|
| earned | sum of `earned` over the partner's manually settled sales |
| settled | sum of `settled_minor` |
| unsettled (outstanding) | earned − settled |
| held | positive amounts still in the holding period, with fee/tax unknown, or with an open chargeback |
| payable now | positive, unheld amounts net of any recovery due |
| to recover | amounts paid out that refunds later reversed |

A sale's status is therefore **unsettled** (owed > 0), **settled**
(owed = 0) or **disputed** (open chargeback, held).

Sales whose frozen terms say `settlementMethod != "manual"` (a future
Paystack split) are **never** manually payable and are excluded from these
figures; the reconciliation check flags any such sale that was also settled
manually (`duplicate_settlement`).

## 6. Recording a settlement

Studio: *Finance → Settlements*. One step:

1. The **Due** list shows each partner and affiliate with something payable,
   held or to recover, per currency.
2. *Record settlement* previews exactly which sales are covered and the net
   amount (unheld amounts owed minus any recovery due).
3. The administrator pays outside WSF, then enters the external reference
   (bank, M-Pesa or Paystack transaction id), the date paid (not in the
   future), an optional method and note, and confirms.

Rules enforced by the server:

- Needs `finance.manage`, the `partnerPayouts` activation switch (off by
  default) and a partner marked payout-eligible. Recoveries can be recorded
  even while the switch is off.
- The amount is never typed: it is the previewed net. If anything changed
  since the preview (a refund, a new sale) the request is refused with
  `amount_changed`.
- Minimum payment (if the agreement sets one) is respected.
- The external reference is unique per currency (`duplicate_reference`).
  Repeating the same request returns the existing record and changes
  nothing. Concurrent requests for the same party are serialised with a row
  lock, so the same earnings cannot be settled twice.
- The record keeps the date paid, the administrator, the time recorded and
  the list of sales covered with each amount. It can't be edited or deleted.
- Partial settlement of an owed amount is not offered: a settlement covers
  every payable sale for that party and currency.

## 7. Where sales come from (D2)

Partner sales come only from the existing course checkout, and only while
the `partnerCheckout` switch is on (it is off by default). At checkout start
the server stores the agreement terms, list price and buyer disclosures on
the payment (`commercial_snapshot`). When Paystack confirms the payment, the
sale is recognised with those frozen terms in the same transaction that
grants the course.

To refund a partner sale, record it in **Finance → Sales**, not in Digital
orders, which refuses partner sales.

## 8. Commercial arrangement per partner

Each agreement version records: organisation, revenue share, programmes,
currencies, deductions, refund and chargeback liability, holding period,
minimum payment, settlement terms (free text, as signed), settlement method,
optional Paystack subaccount code (`ACCT_…`, a reference only), effective
dates and approval status. Approval refuses any missing required term.

**Settlement method.** Only `manual` is accepted. `paystack_split` is
reserved and refused ("isn't available yet") until the owner confirms that
Paystack split settlement is approved for WSF in the relevant currency.
Storing a subaccount code does not route any money.

## 9. Roles

| Permission | Who | Allows |
|---|---|---|
| `partners.manage` | admin, finance_manager | partner records, members, draft agreements |
| `finance.view` | admin, finance_manager | sales, balances, settlements, report, reconciliation (read) |
| `finance.manage` | finance_manager | approve/activate/suspend/terminate agreements, reconcile fee/tax, record refunds/chargebacks, record settlements, activation switches |

There is one approval step; no second approver is required. `super_admin`
holds every permission. After deploy, run `flask seed-roles` once so the
`finance_manager` role and the Batch D permissions exist. `finance.approve`
no longer exists: nothing creates or checks it (Batch D was never deployed,
so no production role holds it).

Partners see their own balances and settlement history in the partner
portal (owner or finance viewer member roles). Staff notes and the list of
covered sales are not shown to partners.

## 10. What is intentionally not decided here

The merchant-of-record role, Paystack split settlement for WSF (and USD
splits), automatic recovery after refunds or chargebacks, marketplace
eligibility, international partner settlement, tax/VAT/withholding,
specific rates, deductible fees, minimums, holding periods, refund windows
and Circle/Lifetime partner compensation. The platform stores whatever the
signed agreement says and refuses to approve an agreement with required
terms missing.
