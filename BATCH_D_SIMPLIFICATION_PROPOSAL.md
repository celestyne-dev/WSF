# Batch D simplification proposal (for owner approval)

Status: **approved by the owner and implemented** (see "Batch D simplification" in `WSF_PLATFORM_HARDENING_PROGRESS.md` for what was retained, simplified, removed and deferred). The text below is the proposal as approved, kept for the record; where it differs from the approval (for example, the owner's confirmed Paystack facts) the progress file is authoritative. The pre-simplification code is preserved on branch `claude/batch-d-full-original` at `28ebf8a`. At the time of the proposal the tested checkpoint was:
- code at `8a13a05`: full backend suite 4,619 passed, 0 failed;
- documentation and migration guards at `e79a5cd` / `fa59eed`.

Nothing is deployed, and every commercial switch is off.

> **Paystack facts below are NOT verified in this session.** The session's network policy blocks `paystack.com`, and allowing it was declined. Every Paystack statement is marked **(to confirm)** and must be checked against the official pages and against what WSF's own Paystack account has enabled, before any build that depends on it:
> - https://paystack.com/docs/v2/ke/payments/split-payments
> - https://paystack.com/docs/v2/ke/payments/split-payments/subaccounts
> - https://paystack.com/docs/v2/ke/payments/split-payments/multi-split
> - https://paystack.com/docs/payments/refunds/
> - https://paystack.com/docs/v2/ke/disbursements

## 1. What Batch D contains today

Batch D adds about 15,200 lines (130 files), 25 new tables in 8 migrations, about 100 API routes, and 153 test functions.

| Area | Tables | Main code | Studio / portal screens |
|---|---|---|---|
| Partners and agreements (D1a) | `partner_profiles`, `partner_members`, `partner_agreements`, `partner_agreement_programs` | `partners.py` (679) | Learning partners list and detail |
| Internal money system (D1b/D1c) | `partner_sales`, `sale_adjustments`, `ledger_entries`, `payouts`, `financial_statements` | `ledger.py` (435), `payouts.py` (258), `statements.py` (170), `admin_finance.py` (339) | Finance: Sales, Ledger, Payouts, Statements tabs |
| Partner checkout (D2) | (uses the above) | `partner_checkout.py` (159) | Course-page disclosures |
| Partner authoring and review (D3) | `learning_program_reviews`; columns on programmes and media | `partner_content.py` (545), `partner_portal.py` (310), `partner_reports.py` (218) | Partner dashboard and editor; staff review screen |
| Bundles (D4) | `course_bundles`, `course_bundle_programs`, `course_bundle_prices`, `bundle_grants`, `purchase_partial_refunds` | `course_bundles.py` (424) | Bundle editor on the product |
| Discounts (D5) | `discount_codes`, `discount_code_targets`, `discount_code_accounts`, `discount_redemptions` | `discounts.py` (578) | Discount codes |
| Affiliates (D6a) | `affiliates`, `affiliate_agreements`, `affiliate_codes`, `affiliate_visit_daily`, `affiliate_conversions` | `affiliates.py` (1,183) | Affiliates screen; affiliate dashboard (balances, payouts, statements) |
| Sponsorships (D6b) | `program_sponsorships` | `sponsorships.py` (440) | Programme sponsorships |
| Reporting (D7) | — | `commerce_report.py` (319) | Finance: Report and Reconciliation tabs |
| Switches | settings rows | `commerce_activation.py` | Finance: Activation tab |

**Duplication with Paystack.** The internal ledger, balances, payout reservation, approval and completion, finalized statements and manual adjustments together form a second settlement system. That duplicates what Paystack settlement (and, where enabled, split settlement) already provides.

## 2. What Paystack can handle instead (to confirm)

| Responsibility | Paystack (to confirm) | Consequence for WSF |
|---|---|---|
| Card / M-Pesa processing, verification | Yes (already used) | Unchanged |
| Settlement to WSF | Yes (already used) | Unchanged |
| Partner share at payment time | **Subaccount** with a percentage, created in the Dashboard or by API. `subaccount` / `split_code` is set when the transaction is initialised, with an optional per-transaction flat `transaction_charge` and a fee `bearer` | WSF stores only the subaccount code and the agreed share. No internal payable balance for split sales |
| Several recipients (partner and affiliate) | **Multi-split** groups with percentage or flat shares and a `bearer_type` | Possible, but adds a split group per combination. Recommend single split for partners first |
| Settlement reporting | Dashboard settlement reports, per subaccount | Finance links to Paystack instead of building statements |
| Refunds (full or partial) | Dashboard and API. **How a refund on a split transaction is shared with the subaccount must be confirmed.** It may come from WSF's balance only | WSF keeps a per-sale refund status and a "partner share to recover" flag if Paystack does not reverse it |
| Disputes / chargebacks | Handled in Paystack; **share handling on splits to confirm** | Same flag as refunds |
| Transfers to affiliates (Kenya bank / M-Pesa) | Transfers exist but usually require business verification and approval | Defer. Pay affiliates occasionally and manually; record a reference |
| KES | Expected for splits | — |
| **USD** | **Uncertain for Kenyan splits and subaccounts** | USD partner sales may need manual settlement |

**Discounts.** A split applies to the amount actually charged (to confirm), which matches the current rule that partner share follows the charged amount. **Fees:** the bearer is configurable, which matches "no imaginary fee deductions".

## 3. What remains necessary even with Paystack

These are kept in every option:
- **Verified payment** reference, amount, currency and status. These already exist in `resource_payments`.
- **Purchase-time price and terms snapshot** on the payment (`commercial_snapshot`, `discount_snapshot`, `bundle_snapshot`, `affiliate_snapshot`).
- **One immutable allocation record per partner sale.** It records the partner share, WSF share and commission, plus the Paystack subaccount and split reference used. It is unique per payment, so a sale is never allocated twice.
- **Access grants:**
  - course and bundle grants;
  - refund revokes only that purchase's grants, and independently bought access is never revoked;
  - duplicate-payment protection (existing).
- **Refund and chargeback status per sale and per conversion.** The current D2 rule is that only a full refund ends access.
- **Audit log entries** for staff actions (existing).
- **Basic reconciliation** of payment, access and allocation. It is read-only.
- **KES and USD kept apart everywhere.**
- **Security:**
  - organisation isolation;
  - staff review before publishing;
  - consent-aware referral;
  - the duplicate-commission and self-referral safeguards.

## 4. Recommendation: feature table

| Feature | Current implementation | Keep / Simplify / Defer / Remove | Reason |
|---|---|---|---|
| WSF course, Shop, Resource, Circle, Lifetime purchases | Existing pipeline, untouched | **Keep** | Core business |
| Partner organisations, members, onboarding statuses | `partner_profiles`, `partner_members`, 8-state lifecycle | **Simplify** lifecycle to applied → approved → active ↔ suspended → ended | Fewer states, same control |
| Commercial arrangements | Versioned agreements, draft → approved → active, frozen terms, 15+ fields | **Simplify** to one "commercial arrangement" per partner: share %, fee bearer, refund responsibility, disclosure texts, Paystack subaccount code, status (draft/active/ended), one approval step. Terms are still snapshotted on every sale | The snapshot is the integrity guarantee. Versioning screens are overhead |
| Partner course authoring, import, review, scoped media, D3c revisions | D3a–c | **Keep** | Requested; quality control |
| External listings, co-created and sponsored programmes | Partnership model field | **Keep** | Requested |
| Partner checkout | D2 through the existing checkout, switch off | **Keep, simplify** recognition to write one allocation row (no ledger entries). Add the subaccount/split to Paystack initialisation **only after** Paystack confirmation and owner approval | One checkout, no second processor |
| Partner sale allocation record | `partner_sales` | **Keep** (slimmed: drop fee/tax reconciliation and dispute workflow fields; keep the refund and chargeback status and the recovery flag) | Auditable allocation per sale |
| Append-only ledger | `ledger_entries` with 13 entry types, triggers | **Remove** | Duplicates Paystack settlement; nothing else needs it once allocation rows and conversion rows carry status |
| Sale adjustments, fee/tax reconciliation, disputes workflow | `sale_adjustments`, `ledger.record_sale_adjustment`, `resolve_dispute`, `reconcile_deduction` | **Simplify** to "mark refunded / charged back" on the sale (fixed amount and reference), reusing the existing Digital orders refund screen | Refunds happen in Paystack; WSF records the outcome |
| Manual payouts (reserve, approve, complete, reconcile) | `payouts`, `payouts.py`, two-person option | **Remove** for split sales. For non-split sales (USD, or before splits are approved) **Simplify** to "mark these sales as settled" with a date and reference | No internal payable balance for money Paystack settles |
| Finalized monthly statements | `financial_statements`, CSV | **Remove**; replace with a filtered CSV export of partner sales | Paystack settlement reports and one export are enough |
| Partner balances, payouts and statements in the partner portal | Portal tabs | **Simplify** to "Sales of my courses" (aggregate per month and currency) plus settlement status | Partners see what they need |
| Finance roles and permissions | `finance.view`, `finance.manage`, `finance.approve`, `partners.manage`; `finance_manager` role | **Simplify** to `finance.view` and `finance.manage` (drop `finance.approve`); keep the `finance_manager` role | Fewer roles. `finance.manage` still gates every money record |
| Activation switches | 10 flags; Activation tab | **Keep** (server-side safety), **simplify** the screen to a short list under Settings | Prevents accidental activation |
| Platform commerce report | Per currency; payouts and obligations | **Simplify**: verified sales by currency and kind, discounts, refunds, partner allocations, affiliate commissions, link to Paystack | Payout figures disappear with payouts |
| Reconciliation | 11 checks | **Simplify** to payment ↔ access ↔ allocation checks (drop ledger and payout checks) | Read-only, essential |
| Bundles | D4 | **Keep** | Requested |
| Discount codes | D5 | **Keep** | Requested |
| Affiliates, codes, consent-aware attribution | D6a | **Keep** | Requested |
| Affiliate agreements (versioned) | `affiliate_agreements` | **Simplify** to commission settings on the affiliate (rate, attribution days), snapshotted on each conversion | Same integrity, less admin |
| Affiliate commissions | Conversion row and ledger entries | **Simplify**: the conversion row *is* the commission record (status pending → payable → paid / reversed, with a payment reference) | One source of truth |
| Affiliate balances, payouts and statements | Via ledger, payouts, statements | **Remove**; affiliates see their conversions and paid status | Occasional manual payment is enough |
| Affiliate visit counts | `affiliate_visit_daily` (Analytics consent) | **Defer** (hide, keep table) | Nice-to-have |
| Sponsorships | D6b | **Keep** as built | Already minimal; no money logic |
| Partner certificates, Circle and Lifetime inclusion | Off; agreement flags plus approval | **Keep off** (flags stay on the arrangement) | Owner decisions O8, O22 |

## 5. Recommended simplified architecture

1. WSF approves a partner and creates the **Paystack subaccount in the Paystack Dashboard**. WSF never collects bank details.
2. Staff enter the subaccount code and the agreed share on the partner's **commercial arrangement** and activate it.
3. At checkout, the existing pipeline snapshots the arrangement. Once approved, it initialises the Paystack transaction with that subaccount.
4. WSF verifies the payment, grants access and writes **one allocation row** (shares, currency, subaccount and split reference).
5. Paystack settles both parties. WSF **does not** keep a payable balance for split sales.
6. On a refund or chargeback, done in Paystack, staff mark it on the sale. Access ends only for that purchase. If Paystack did not reverse the partner's share, the sale shows **"partner share to recover"** for a manual follow-up.
7. **Where split is unavailable** (for example USD, or before approval), the same allocation rows are settled manually: staff mark a month's sales as settled, with a reference.
8. Affiliates are paid occasionally by hand. Conversion rows record pending, payable, paid or reversed.

## 6. Recommended Studio navigation

| Group | Items |
|---|---|
| **Learning** | WSF programmes · Partner programmes · Course reviews · Learning reports · Certificates |
| **Shop and Commerce** | Products (with Bundles) · Orders · Digital orders · Discount codes |
| **Partnerships** | Organisations · Partner applications · Partners (with commercial arrangement) |
| **Affiliates** | Affiliates (codes and settings) · Conversions |
| **Sponsorships** | Sponsors · Sponsored programmes |
| **Finance** | Overview (verified sales by currency, partner allocations, refunds) · Reconciliation · link to Paystack Dashboard · Settings (activation switches) |

This goes from 7 Finance tabs to 2 plus a link. The Ledger, Payouts and Statements screens disappear.

## 7. What depends on Paystack account eligibility

- Subaccounts and split payments being enabled for WSF's Kenyan business.
- USD support for splits and subaccounts.
- Refund and chargeback treatment of a split's subaccount share. This decides whether the "recover" flag is ever used.
- Transfers for affiliates. Not needed if affiliates are paid manually.
- **WSF's role as merchant of record or agent, and tax.** These are owner, legal and accountant decisions. Paystack does not decide them.

## 8. Migration and implementation impact

- **Migrations.** Batch D is **not deployed**, so its 8 migrations can be safely replaced by a smaller chain from `e0a2c4e6f8b0`. Production revision `e0a2c4e6f8b0` and earlier migrations are untouched.
  - Removed tables: `ledger_entries`, `sale_adjustments`, `payouts`, `financial_statements`, `partner_agreement_programs`, `affiliate_agreements`.
  - Slimmed tables: `partner_agreements` becomes commercial arrangements; `partner_sales`; `affiliate_conversions`.
  - Net: 25 tables become about 18.
  - The current downgrade guards carry over to the kept tables.
- **Code.**
  - About 3,000–4,000 lines removed: ledger, payouts, statements, finance tabs, affiliate payout endpoints, the related tests.
  - About 1,500 lines changed: partner checkout recognition, affiliate commission recording, partner portal, reports, reconciliation, privacy registry, legal inventory, account export.
- **Tests.** The D1b/D1c ledger, payout and statement tests are removed. Allocation, refund, commission, isolation and reconciliation tests are rewritten. After the rewrite, one full backend regression plus targeted browser runs.
- **Effort.** Roughly 2–3 focused working sessions. The Paystack split initialisation is a further small change, built only after Paystack confirmation and owner approval.

## 9. Security and financial integrity implications

**Kept:**
- verified references;
- purchase-time snapshots;
- one allocation per payment (unique);
- the DB check that charged = partner + WSF + commission;
- refund-only-that-purchase access rule;
- duplicate-commission and self-referral holds;
- consent rules;
- organisation isolation;
- staff review;
- audit log;
- downgrade guards;
- KES/USD separation.

**Changed:**
- **Corrections.** There are no internal correcting ledger entries. A correction happens in Paystack and is recorded as a status with a reference and an audit-log entry.
- **Balances.** Payable balances exist only implicitly, as allocation rows not yet marked settled, and only for non-split sales.

**Risk to accept or resolve:** if Paystack does not reverse a subaccount's share on refund or chargeback, WSF must recover it manually (flagged per sale). Confirm this before activating split settlement.

## 10. Owner approvals needed before the rewrite

1. Approve this simplification table, or mark changes.
2. Confirm that **Paystack subaccounts and splits are enabled** on WSF's account, and for which currencies.
3. Choose the interim settlement for partner sales: **manual "mark as settled"** until splits are confirmed (recommended).
4. Approve occasional **manual affiliate payments** (no Paystack transfers for now).
5. The commercial terms already listed (O7–O37) remain open. This proposal resolves none of them.
