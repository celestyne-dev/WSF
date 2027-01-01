# WSF platform hardening: progress and continuation

**Read this first when resuming.** This is the **master roadmap** for the original Learning Expansion (LE) and the Platform Hardening batches (HB). It replaces re-investigating the incidents described in the brief.

## Status: deployment vs development

| | Deployment (production) | Development (branch `claude/eloquent-mendel-b4cuif`) |
|---|---|---|
| Learning Expansion Phases 1–8 | **Deployed 1 December 2026** at `0f7de55b805d195e7f2c44b0ba9f5cb714437131`, migration head `e0a2c4e6f8b0` | complete |
| Platform Hardening Batch A + B | **Deployed 6 December 2026** at `e47b908ea50d1cd26e2d1f04ab745ed3f532f7ef` (reported by the owner) | complete, tested |
| Platform Hardening Batch C | **Deployed 6 December 2026** at `adccb22e292aed1b89579b7bba267f35310bd55b` (reported by the owner) | complete, tested |
| Platform Hardening Batch D (original Learning Expansion Phases 9–12) | **Deployed 7 December 2026** at `32086ac9ad3b1250d74d75d601635c8619e0bf33`, migration head `d6b3d5f7a9c1` (owner report; 12 December audit: 20 public routes 200, 166 public tables, all 10 commercial switches off) | **complete, simplified (owner-approved), tested** (see "Batch D simplification" first, then "Batch D final report"); every commercial switch off |
| Platform Hardening Batch E | not deployed | **complete, tested** (see "Batch E final report"); no migration, no dependency change |
| AdSense Phase 1 (settings, `/ads.txt`) | **Deployed** at `906f5dd119c6874d4f96b0470927bfb621fc20d9` (owner report); publisher ID saved in Studio, ownership verified, site under Google review | complete |
| AdSense Phase 2 (Google Privacy & messaging, default off) | **Deployed** at `bed1ec824988be7748d57fb54e69c2b487f1d5b6` (owner report); consent message and advertising off, test mode on | complete |
| AdSense Phase 3 (advertising eligibility, member protection) | **Deployed 20 December 2026** at `09e74f73a9cc5e4fae878af4dc57103f00002f99`, database revision `e2a4c6e8f0b1` (owner report: all checks PASS; advertising and Google CMP off, test mode on) | complete |
| AdSense Phase 4 (responsive ad units and placements) | **Deployed** at `dcad20edfb7abf9e69824f5d1dc28afb0e5e4769`, database revision `e2a4c6e8f0b1` (owner report: all services healthy; advertising, emergency switch and Google CMP off, test mode on, unit IDs empty) | complete |
| AdSense Phase 5.1 (Google consent message integration audit) | not deployed | **complete, tested** (see "AdSense Phase 5.1" and `docs/ADSENSE_PHASE51_CMP_AUDIT.md`); CSP and consent-interface corrections; real Google service unverified |
| Dear Sis, editorial series and Life Beyond Work topics | not deployed | **complete, tested** (see "Dear Sis, editorial series" below; drafts only, nothing published) |
| AdSense Phase 5 (global consent, US privacy opt-outs, advertising privacy hardening, emergency shutdown for open pages) | **Deployed** at `305e71624741f7d2927a9bc5bd3999a34aa652f2` (owner report; policies published; both Google messages published; advertising off) | **complete, tested** (see "AdSense Phase 5" and `docs/ADSENSE_PHASE5_REPORT.md`; owner approved the stricter model; production checks in `docs/ADSENSE_PRODUCTION_VERIFICATION.md`); no migration, no dependency change; one new read-only route (`GET /api/v1/ads/status`); no setting changed |

**Batch A + B production deployment (owner report, 6 December 2026):** branch `claude/eloquent-mendel-b4cuif`, commit `e47b908ea50d1cd26e2d1f04ab745ed3f532f7ef`; database revision unchanged at `e0a2c4e6f8b0` (no migrations run); all 19 checked record counts preserved; all 9 public routes return 200; services active; no backend errors. **Still outstanding: production browser acceptance testing** (the owner runs it; it is not marked done here).

**Batch C production deployment (owner report, 6 December 2026):** commit `adccb22e292aed1b89579b7bba267f35310bd55b` (previous production commit `e47b908ea50d1cd26e2d1f04ab745ed3f532f7ef`); database revision unchanged at `e0a2c4e6f8b0` (no migrations run); VPS activation successful; post-deployment verification passed; 11/11 public routes HTTP 200; all 19 checked record counts matched; backend and frontend services healthy. **Production browser acceptance for Batches A, B and C: deferred by the owner, not completed.**

**Still to confirm for the 1 December deployment** (owner to report back):
- the production acceptance checklist in `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md` §10;
- the Nginx material-upload block (§5 of that report).

**Documents:** this file is the **master roadmap**. Still valid, with history kept:
- `LEARNING_EXPANSION_NEXT_STEPS.md` (detailed requirements for the original Phases 9–12; deployment note added);
- `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md`;
- `docs/LEARNING_EXPANSION_PHASES_5-8_REPORT.md`;
- `STUDIO_*.md`;
- `LEGAL_FACTS_SHEET.md`.

## Master roadmap

Two numbering schemes are kept so nothing gets lost:
- **LE** = the original Learning Expansion phases.
- **HB** = the Platform Hardening batches.

The hardening batches are **additional** work: LE 9–12 are carried in full by HB-D, not replaced.

| HB batch | Scope | Carries | Depends on | State |
|---|---|---|---|---|
| **A** Critical CMS reliability | page-editor data loss, unsaved changes, save reliability, Learning Outcomes limits | — | — | **Complete, deployed 6 Dec 2026** (`e47b908`) |
| **B** Recovery and wider CMS protection | page (then Article) revision view and restore; Article and Learning editor protection; remaining field limits and silent truncation; wider persistence audit | — | A (shared editor utilities) | **Complete, deployed 6 Dec 2026** (`e47b908`) |
| **C** Legal, privacy, learning administration | **legal technology inventory updates** (LE 5 audio embeds, protected materials, assessment and assignment records); **privacy and retention coverage for the new Learning features** (attempts, answers, submissions, feedback; O5); **postal-address configuration visibility** (O15, never invented); **legal page improvements** (policy-page coverage, using B1 revisions; wording O16); consent verification; **large-curriculum usability** (20–72 lessons); **structured content import assessment**; **course creation efficiency** | — | B (revisions for legal pages) | **Complete, deployed 6 Dec 2026** (`adccb22`) |
| **D** Original Learning Expansion | **LE 9** partner-hosted paid courses and checkout, **LE 10** revenue sharing and manual settlement (simplified: no ledger), **LE 11** partner self-service publishing, **LE 12** bundles, discounts, affiliates, sponsorship, with partner and commerce reporting | LE 9–12 | B/C (editor safety for partners); owner decisions O7–O13, O18–O27 | **Complete and simplified, not deployed** ("Batch D simplification"; "Batch D final report"); every commercial switch off |
| **E** Security, accessibility, final readiness | **final platform-wide security verification**; **accessibility** (including the Learning editor label links); **protected resource and learning content verification**; **resource download entitlement revalidation** (`ResourceDownloadToken`); **comprehensive regression testing** (full backend, frontend, browser acceptance); **final production readiness and deployment handover**; data-router assessment for browser Back | — | all | Not started |

**Recommended order inside HB-D** (from `LEARNING_EXPANSION_NEXT_STEPS.md` §9):
1. owner decisions;
2. LE 10 revenue groundwork (built as a ledger, then simplified to derived earnings and manual settlement records);
3. LE 9 partner checkout;
4. LE 11 partner roles and approval;
5. LE 12 bundles, then discounts, then affiliates and sponsorship.

## Requirement traceability: original Learning Expansion Phases 9–12

Status values: **Not started** / **Partial (existing foundation)** / **Done**.

| LE | Requirement | Status | HB | Depends on | Owner decision | Acceptance criteria | Deferred |
|---|---|---|---|---|---|---|---|
| 9 | Partner-owned programs (provider organisation) | **Done** (D1a partner records; D2 sale only through an active agreement, switched off) | D | — | O7, O8 | owner, provider, instructor, host, certificate issuer, enrolment, payment and support shown on the course page | — |
| 9 | Partner contracts and commercial arrangements | **Done** (D1a versioned, frozen agreements; terms owner-set, O7) | D | ledger | O7 | a contract record per partner (references only, no bank data); active and expired states | contract files |
| 9 | Partner-hosted **paid** programs through WSF checkout | **Done, switched off** (D2; `partnerCheckout` off until O7/O7a–c) | D | ledger; O7 merchant of record | O7 | purchase through the existing course-purchase/Paystack pipeline with a partner flag; amount and currency integrity; no new payment flow | — |
| 9 | Clear provider and ownership attribution | **Done** (D2 course-page commercial facts from the agreement) | D (or C) | — | — | every partner course page states owner, provider, sale, certificate and support | — |
| 9 | Partner access exclusions (no Circle or Lifetime) | **Done** in code (`learning_access`, `course_purchases` guards), tested | — | — | change only with O8 | stays enforced, re-tested in HB-E | — |
| 9 | Refund responsibility and boundaries | **Done** (D1b per-agreement refund/chargeback liability; append-only refund records; earnings re-derived) | D | ledger | O7 | refund recorded against the ledger; entitlement revoked as for WSF courses | — |
| 9 | Certificate ownership rules | **Done:** partner courses never issue WSF certificates (tested) | — | — | O8 to change | unchanged unless O8 | — |
| 10 | Partner revenue records | **Done, simplified** (no ledger: one frozen `partner_sales` row per verified payment, append-only `sale_adjustments`; earnings derived) | D (first) | — | O7 | records never updated or deleted (except reconciliation status and `settled_minor`); idempotent on the payment reference | — |
| 10 | Captured-payment and refund-adjustment entries | **Done** (D1b/D2; D7 reconciliation) | D | ledger | — | created by the existing payment verification and refund recording; reconcile to payments | — |
| 10 | Configurable revenue share | **Done** (D1a/D1b basis points per agreement version; no default) | D | ledger | **O7 (percentages)** | stored per contract, effective-dated; no default invented | — |
| 10 | Monthly statements, per currency | **Removed** by the owner-approved simplification (per-currency balances and settlement history replace them) | — | — | — | — | — |
| 10 | Manual settlement recording and reconciliation | **Done, simplified** (one-step `settlements` record: reference, date, administrator; duplicates refused; recoveries flagged) | D | partner sales | O7 | owed = earned − settled; KES and USD separate | — |
| 10 | Automated payouts | **Deferred** | — | — | **O13** separate approval | — | until approved |
| 11 | Organisation-scoped partner roles | **Done** (D1a/D3a member roles; tested per endpoint) | D | — | O9 | a partner user sees only their own organisation's programs and drafts; enforced on every endpoint (tested) | — |
| 11 | Partner draft creation and staff approval before publishing | **Done** (D3a–c; `partnerPublishing` off) | D | roles; HB-B editor safety | O9 | partners cannot publish; staff approve or return; audit log | — |
| 11 | Moderation, audit history, organisation permissions | **Done** (D3a append-only review history; audit log) | D | roles | — | every partner action audited | — |
| 11 | Aggregate partner reporting and secure exports | **Done** (D3b aggregates, small groups withheld) | D | roles | O10 (data sharing) | aggregates only; no learner emails; exports authorised and formula-safe | — |
| 11 | No cross-organisation data access | **Done** (D3a/D3c negative tests; D7 sweep) | D/E | roles | — | negative tests for every partner endpoint | — |
| 12 | Products granting access to several programs (bundles) | **Done** (D4, `COURSE_BUNDLES.md`; partner programmes blocked, O29) | D | ledger (if partner) | O11 | the purchase grants exactly the listed programs; existing purchases and memberships respected | — |
| 12 | Bundle entitlements; refund revokes exactly those grants | **Done** (D4) | D | bundles | O11 | Lifetime and other purchases keep access after a bundle refund | — |
| 12 | Discount codes: server-side price, usage and per-user limits, reconciliation | **Done** (D5, `DISCOUNT_CODES.md`) | D | — | **O11 (amounts)** | price computed only on the server; limits enforced under concurrency; code recorded on the payment | — |
| 12 | Affiliate referral codes and first-party attribution | **Done** (D6a, `AFFILIATES.md`; consent-aware, O34/O35; visit counting deferred) | D | ledger | O12 | no third-party trackers; respects consent categories | — |
| 12 | Affiliate commission, refund-adjusted | **Done, simplified** (the conversion is the commission record; current commission derived; manual payments as settlements) | D | — | **O12 (percentages)** | as for partner sales | — |
| 12 | Sponsored programs, sponsor attribution, affiliate and sponsorship disclosures | **Done** (D6a disclosures, D6b `SPONSORED_LEARNING.md`) | D | — | O12 | sponsor shown and labelled; never changes access or certificates | — |
| 12 | Relevant reporting | **Done** (partner, discount, affiliate and sponsorship reports; D7 platform commerce report and reconciliation, `COMMERCE_REPORTING.md`) | D | above | — | per currency; metric definitions documented | — |

## Owner decisions (business approval needed; nothing is activated without them)

| # | Decision | Needed for |
|---|---|---|
| O1 | Nginx upload block on the VPS; is 50 MB per document or audio file right? | production (LE 4/5) |
| O2 | Rubric scores for assignments, or pass/fail is enough | assignments |
| O3 | File submissions for assignments (malware scanning, size, retention) | assignments |
| O4 | Required lesson quiz before the next lesson opens in sequential mode | LE 7 |
| O5 | Retention of attempts and assignment answers after a course is retired | privacy (HB-C) |
| O6 | Immediate completion emails after a rule change | LE 7 |
| O7 | Partner commission and revenue share, contract terms, merchant of record, refund liability, tax and VAT, payout currency | LE 9/10 |
| O8 | May partner courses ever issue WSF certificates? | LE 9 |
| O9 | Partner self-service: allowed, and with what limits? | LE 11 |
| O10 | Which learner data partners may see (default: aggregates only) | LE 11 |
| O11 | Bundle and discount rules and amounts | LE 12 |
| O12 | Affiliate and sponsorship terms and percentages | LE 12 |
| O13 | Automated payouts | LE 10 |
| O14 | Paid video hosting (Vimeo/Wistia domain restriction, Cloudflare Stream, Mux) and budget | video |
| O15 | Organisation postal address for email footers (never invented) | HB-C |
| O16 | Legal wording of policies (with professional review), including the missing Refund and Cancellation policy | HB-C |
| O17 | Terms, Membership Terms and Refund links next to the Circle and Lifetime payment buttons (changes payment screens) | HB-C finding; any batch once approved |

### Batch D owner decision register

The owner approved the **architecture** for Batch D on 6 December 2026: four partnership models; configurable revenue sharing on eligible net sales with historical terms preserved; monthly manual payouts with admin approval; partner drafts with staff approval; partner certificates only after explicit WSF approval (off by default); partner courses out of Circle and Lifetime by default; bundles; percentage and fixed discounts; affiliates with server-side, refund-aware commissions; clearly identified sponsorship; KES and USD only.

**Approving the architecture resolves none of the commercial details below.** Every row is still open. The 30/70, 40/60 and 50/50 splits discussed earlier are illustrative only, and none is stored as a default.

| Ref | Decision | Approved arrangement | Still open | Why it matters | Dev without it? | Production activation blocked? | Configurable approach | Recommendation |
|---|---|---|---|---|---|---|---|---|
| O7 | Partner revenue share and contract terms | configurable share per partner/agreement/program, on eligible net | specific percentages; final contract wording | partner earnings | yes | **yes**: no active agreement, no partner sale | basis points per agreement version; no default | agree per partner in writing; enter as an agreement version |
| O7a | Merchant-of-record or agency role | — | which one WSF is | refund duty, tax, disclosures | yes | **yes** (`partnerCheckout` off) | disclosure text is per agreement; checkout refused without it | professional legal review |
| O7b | Payment-provider authorisation to collect for third parties | — | Paystack's position for WSF's account | the account's terms of use | yes | **yes** | none (a manual flag stays off) | ask Paystack in writing before activation |
| O7c | Tax / VAT / withholding | — | treatment per jurisdiction | net revenue, statements | yes | **yes** where an agreement deducts tax | `tax` is a listed deduction; never computed; earnings held until staff post it | accountant |
| O7d | Deductible fees and expenses | net revenue approved | exact deductions | partner earnings | yes | no (only listed deductions apply) | per-agreement allowlist (`processing_fee`, `tax`) | deduct only the actual Paystack fee, if any |
| O7e | Refund and chargeback liability | — | who bears each | ledger reversals | yes | no (each agreement must state it before activation) | `pro_rata` / `wsf` / `partner` per agreement | `pro_rata` |
| O7f | Cross-border settlement | — | how USD/KES partners are paid | payouts | yes | payouts are manual | per-currency balances; no conversion | — |
| O8 | Partner certificates | eligibility after explicit WSF quality approval; off by default | quality standards; agreement wording | credibility; no accreditation claim | yes | per program | agreement `certificateEligible` + per-program staff approval | write a short quality checklist |
| O9 | Partner self-service | partner drafts + staff approval | limits (number of drafts, media quotas) | workload, storage | yes | `partnerPublishing` off | membership roles | — |
| O10 | Learner data shared with partners | aggregates only (default) | any identifiable sharing | privacy law | yes | n/a (only aggregates exist) | small-group suppression | keep aggregates only |
| O11 | Bundle and discount amounts | percentage and fixed discounts, limits, validity; bundles | specific amounts; partner-bundle allocation; whether refunds restore a discount use | revenue | yes | `bundles`, `discountCodes` off; partner bundles blocked | per-code configuration | refunds do not restore uses |
| O12 | Affiliate commission | configurable, server-side, refund-aware | individual rates; attribution period; multi-referral rule | payouts | yes | `affiliateProgram` off | per-agreement rate, period, bearer | last explicit code wins; 30-day window only if consent allows |
| O12a | Sponsorship agreements | sponsored programs approved | each sponsor's terms and amounts | disclosures | yes | each sponsorship is draft until staff activate it | per-sponsorship wording | — |
| O13 | Automated payouts | **not approved** (manual only) | — | — | n/a | **yes** (not built; no transfer, split or payout API is called) | — | stay manual |
| O14 | Paid video hosting | — | provider and budget | — | yes | — | — | (unchanged from earlier batches) |
| O18 | Minimum payment amounts | manual settlement approved | amounts per currency | payment frequency | yes | no (unset means no minimum is enforced, which staff see) | per agreement, per currency (`minimum_payout`) | set before the first settlement |
| O19 | Holding period before settlement | manual settlement approved | number of days | refund exposure | yes | no (unset means 0 days, shown to staff) | per agreement | at least the refund window |
| O20 | Refund and cancellation windows | — | the policy (see O16) | refunds | yes | partner checkout needs a refund-terms reference | per-agreement policy reference | publish the Refund policy first (O16) |
| O21 | Sponsor payment obligations | — | amounts and dates | sponsorship | yes | no (not recorded as revenue) | text field only | — |
| O22 | Partner compensation for Circle/Lifetime access | explicit inclusion approved in principle | the compensation model | membership revenue | yes | **yes**: inclusion is refused in code until a model exists | agreement flags + approval; no allocation algorithm | decide before including any partner program |
| O23 | Commercial liability for co-created content | — | the split | contracts | yes | per agreement | partnership type `co_created` | legal review |
| O24 | Reporting timezone for statements | **no longer applies** (statements removed; reports use UTC dates) | — | — | — | — | `COMMERCE_REPORTING_TIMEZONE` removed (it was unused) | — |
| O25 | Separate approver | **resolved by the simplification:** one approval step by `finance.manage`; `finance.approve` and `FINANCE_REQUIRE_SEPARATE_APPROVER` removed | — | — | — | — | every agreement action and settlement is audit-logged with the administrator | — |
| O26 | Financial record retention | — | period for partner sales, refund records and settlements | legal duty | yes | no (nothing is deleted automatically) | records are kept and detached from deleted accounts | accountant |
| O27 | Existing partner `circle_only` programs | partner courses out of Circle by default | what to do with any that exist | Circle members already have access | yes | n/a | reconciliation lists them; access unchanged | review each one |
| O28 | Learner view of a reopened partner course (D3c) | existing active learners keep access and see the working copy; catalogue and new enrolment closed | keep this, add draft/live versioning, or lock learners out | paid learners must not lose access | yes | n/a | in force from D3c (`in_partner_revision`) | confirm, or ask for versioning |
| O29 | Partner courses in bundles (D4) | refused (`PARTNER_BUNDLE_DISABLED`); `partnerBundles` blocked in code | how bundle revenue is allocated between WSF and partners (per-course list price, equal split, fixed amounts) | partner earnings must be traceable to each sale | yes | no | partner programmes can't be added to a bundle | approve an allocation method before any partner bundle |
| O30 | Partial refunds of a bundle (D4) | recorded as an append-only note; access unchanged; full refund ends the purchase's grants | whether a partial refund should end some courses, and which | learner access vs. refund amount | yes | no | staff record partial refunds made in Paystack; no access change | confirm, or define a per-course revocation policy |
| O31 | Buying a bundle when some courses are owned (D4) | no proration; explicit confirmation; refused if every course is owned | proration, upgrade credit, or excluding owned courses | price fairness vs. accounting simplicity | yes | n/a | in force from D4 | confirm, or ask for proration |
| O32 | Discounts on partner courses (D5) | refused; `partnerPromotions` blocked in code | who bears a discount on a partner course (WSF, the partner, or shared), and in which agreements | the partner sale splits the amount charged, so a discount lowers the partner's share | yes | no | partner courses can't be targeted or discounted | approve a discount-bearing rule (it then belongs in the agreement terms) |
| O33 | Does a refund give a discount use back? (D5) | per-code setting `refundRestoresUse`, default **no** | the default policy | limits vs. customer fairness | yes | n/a | staff choose per code; nothing silent | confirm the default |
| O34 | Referral link storage and consent (D6a) | a link referral lives in page memory only; it is kept in the browser (up to 365 days, still limited server-side by the agreement's period) only with **Marketing** consent; referral visit counting is **deferred** (removed in the simplification); no fingerprinting, no third-party tracker | whether link attribution without Marketing consent should be dropped entirely, or kept per page as now | privacy law vs. attribution accuracy | yes | no (`affiliateProgram` off) | in force from D6a | confirm with the privacy review |
| O35 | Multiple referrals and review signals (D6a) | a code the buyer types beats any link; the most recent link beats older ones; invalid link codes are ignored silently, invalid typed codes are refused with a reason; repeat buyer within 24 h, possible self-referral and more than `AFFILIATE_REVIEW_HOURLY_THRESHOLD` (default 20) conversions an hour only **hold** a conversion; a person clears or rejects | the precedence rule and the review thresholds | fairness between affiliates; fraud control without accusation | yes | no | per-agreement period; configurable threshold | confirm, or set thresholds after the first month |
| O36 | What a page shows after a sponsorship ends (D6b) | nothing: the acknowledgement disappears the day after the end date (or when staff end or withdraw it, or the Sponsor campaign stops being active); the record and its report are kept; the course stays published and learners keep everything | whether some agreements want a lasting "Originally supported by" credit | sponsor relations vs. stale claims | yes | no | in force from D6b | confirm, or approve a per-agreement lasting credit |
| O37 | Sponsored places and scholarships (D6b) | only through a linked D5 discount code (limited to the sponsored courses; its own total and per-customer limits and account list); no free-order checkout; "full access" only describes a course already free | seat allocation rules, eligibility, waiting lists, whether a sponsor may nominate learners | fairness, privacy, accounting | yes | `sponsoredDiscounts` off | the code's existing limits | define the rules before any seat programme |
| O38 | Paystack split settlement for partners (simplification) | **not confirmed:** Kenya supports subaccounts and percentage or fixed splits, and fee allocation (owner-confirmed); USD splits for WSF, marketplace eligibility and international partner settlement are **not** confirmed | whether WSF uses splits, in which currencies | partners could be paid by Paystack directly | yes | **yes**: `paystack_split` is refused on every agreement | `settlement_method` and an optional `paystack_subaccount_code` (reference only) per agreement; split sales are never manually payable | confirm with Paystack for WSF's own account, per currency, before enabling |
| O39 | Recovery after a refund or chargeback once a party was paid (simplification) | flagged as **to recover**; never automatic; netted against the next amount owed to the same party and currency; recorded when received | how recoveries are agreed with partners and affiliates; whether Paystack recovers anything for WSF (not confirmed) | partner and affiliate balances after refunds | yes | no | `recovery_due` in reconciliation and the Settlements tab | put the rule in each agreement |
| O40 | Partial settlement of an amount owed (simplification) | **not offered:** a settlement covers every payable record for one party and currency | whether staff need to pay part of what is owed | simplicity vs. flexibility | yes | no | — | keep whole settlements unless a real need appears |

## Technical debt and carried-over items

**D** = confirmed defect; **R** = risk; **F** = feature request; **V** = verification task.

| Item | Kind | Plan |
|---|---|---|
| `ResourceDownloadToken` (premium Resources) doesn't re-check entitlement when used; learning materials do | **R, security** | **Fixed in Batch E**: re-checked at redemption (see "Batch E final report") |
| Learning editor: shared `Field` labels not linked to controls | **D, accessibility** | **Fixed in Batch E** (`StudioField`) |
| Unlisted video links don't protect paid content (documented in Studio) | R | owner decision O14 |
| Assignments are text only | F | O3 |
| File submissions need malware scanning, limits and retention | F | O3; nothing built without approval |
| Rubric grading | F | O2 |
| Matching questions | F | later, accessibility design first |
| Retention of assessment and assignment records | V/F | O5; HB-C privacy review |
| Completion email sent on the next action after a rule change | known behaviour | O6 |
| No auto-submit when an assessment's time runs out | known behaviour | documented; revisit only if requested |
| Date-dependent `test_circle_payment_activation::…future_end_date` | **D (test only)** | **Fixed at the Batch B checkpoint:** the fixture's "future" end date was hard-coded as 30 November 2026 and expired; it is now 20 days after the test run. Circle payment behaviour unchanged (the service was right: a lapsed period renews from now). |
| Pre-existing lint warnings (mostly `set-state-in-effect`): 69 at the start of hardening, 65 now | debt | don't add new ones; reduce only where touched |
| Production acceptance checklist for the 1 December deployment | **V** | owner confirms; repeated in HB-E |
| Full backend regression | **V** | end of HB-B, HB-C, HB-D and HB-E (see "Batch E test results") |
| Browser Back not blockable under `<BrowserRouter>` | R (mitigated by the safety copy) | Assessed in Batch E: deferred (architecture change; no supported workflow loses saved work) |
| Media fields cleared when **omitted** (Product, Article, Event, Person, Author, Organisation, Job, Opportunity, Newsletter issue; Product gallery). **Resources fixed at the Batch C checkpoint** | R | **Fixed in Batch E** (omitted keeps, null clears; see "Batch E final report") |
| Moving a lesson to another module recreates it (learner progress not carried) | F | HB-E: server-side move that keeps the lesson id (C5/C6) |
| `flask db check` autogenerate drift (indexes, pages unique constraint) | D, pre-existing | HB-E: one reviewed migration after a production schema comparison (C8) |
| Settings editor has no unsaved-changes guard; association-only and short-record saves lack version checks | R | HB-E (Batch B finding) |

## Confirmed issues

**C** = confirmed in code or a test; **R** = potential risk; **O** = optional improvement.

| # | Kind | Issue | Status |
|---|---|---|---|
| A1 | C, data loss | **Mark reviewed replaced the whole editable form** with the server copy (`AdminPageEditor.jsx`, `setForm(toForm(saved))` in the review handler). The next Save stored the old content. This was the production incident (Cookie Policy 70 blocks and Editorial Policy 106 blocks saved as 6). | **Fixed** |
| A2 | C, data loss | The page save also called `setForm(toForm(saved))` after the `await`, so text typed while a save was in flight was overwritten. The Learning Program save had the same pattern. | **Fixed** (both editors) |
| A3 | C, data loss | **An expired session during a save** led to a full reload to `/login` (`redirectToLogin`), or a cleared session that made the Studio route guard leave the editor. Either way the editor and its unsaved work were gone. | **Fixed** for the Page, Article, Learning course/curriculum, People, Author, Event, Resource, Organisation, Learning path and Newsletter issue saves (`keepSessionOnAuthFailure`). Other editors: the per-tab safety copy is offered back after signing in again in the same tab (see the coverage matrix). |
| A4 | C | No unsaved-changes detection or navigation protection in the page editor: refresh, links, Back. | **Fixed** (Pages); extended to every editor in the coverage matrix (Batch B). |
| A5 | C, publishing | **"Save draft" on a published page called the status endpoint with `draft`,** taking a live legal page offline whenever someone saved text. | **Fixed:** "Save changes" keeps the status; going offline is a separate, confirmed action. |
| A6 | C | Content and its revision snapshot were committed separately, so a save could exist without its revision (create, update, status). | **Fixed:** one transaction. |
| A7 | C | No concurrency protection: two tabs or two admins silently overwrote each other. | **Fixed (Pages):** optional `expectedUpdatedAt` gives 409 `edit_conflict`; the editor shows a conflict panel. Backward compatible. |
| A8 | C | **Learning Outcomes:** the 12-item limit wasn't shown before saving (the production 422). The textarea dropped empty lines on every keystroke, so **Enter didn't start a new line**. | **Fixed:** live `n/12` counter, per-line limit (300 characters), save blocked before any request, Enter works. |
| A9 | C, silent truncation | **Skills were silently cut to 12** (`slice(0, 12)`). | **Fixed:** counter and blocking message (12 items, 60 characters each). |
| A10 | C | The page editor showed no limits (title 200, slug 140, internal name 200). | **Fixed:** counters and validation. |
| B1 | C | Revision history shows metadata only; there is no way to view or restore old content (`page_revisions.data` holds full snapshots). Seeded pages had no snapshot of their current state at all. | **Fixed (B1):** view, compare, load into the editor, save as a new version; the untracked current state is recorded before the first change. |
| B2 | R | Other Studio editors (Articles, People, Learning curriculum, Products, Homepage, …) haven't been checked for the A1–A4 patterns. | **Fixed:** Articles (B2a), Learning (B4a), every other record editor (B4b), Newsletter issues (checkpoint). See the coverage matrix. |
| B2a | C, data loss | **Article editor:** every workflow action (Submit for review, Request changes, Move to draft, Approve, Schedule, Reschedule, Unschedule, Publish now, Archive) did `setForm(toForm(saved))`, replacing unsaved edits; the save did the same after the `await`. No unsaved-changes guard, no concurrency check, an expired session redirected to `/login`. | **Fixed (B2):** workflow actions disabled (reason shown) while there are unsaved edits; stale-save fix; guard and dialog; per-tab safety copy with recovery (workflow state never restored from it); `expectedUpdatedAt` → 409 `edit_conflict` with load-newer / keep-mine; session kept on auth failure; a slug change now moves the editor to the new URL. |
| B3 | C, silent truncation | Sanitiser limits (knowledge checks 5 questions, options 6, prompt 300, …) were enforced by silently cutting content; Studio list fields dropped lines while typing; `maxLength` inputs cut pastes. | **Fixed (B3):** see `STUDIO_CONTENT_LIMITS.md`. |
| B4 | C, publishing | **"Save draft" took live records offline** in 12 record editors, and the course editor; status menus were ignored. | **Fixed (B4a/B4b):** `PublishingActions`. |
| B5 | C, workflow | **Newsletter issues:** "Save draft" moved a *ready* (or archived) issue back to draft on every save; the status menu was ignored; no unsaved-changes guard; the save response replaced typing. An ordinary API save of a *sent* issue reset its status (the input schema has no "sent"), taking it out of the public archive while its send record stayed. | **Fixed (checkpoint):** "Save changes" keeps the status; "Mark ready to export" and a confirmed "Move back to draft" are explicit; Archive waits for a save; guard, safety copy and conflict check; the API refuses to save a sent issue (409 `already_sent`; Archive still works). Sending, export, consent and suppression untouched. |
| B6 | C, concurrency | **The version check was not atomic.** It read `updated_at`, compared, then wrote; under read committed, 8 simultaneous saves carrying the same version **all succeeded** (scripted race against the local server, 3 runs of 8/8). | **Fixed (checkpoint):** `SELECT … FOR UPDATE` before comparing (`edit_conflicts.lock_for_update`), also for the curriculum hash. The same race now gives exactly 1 × 200 and 7 × 409 for articles and pages, and 1 × 200 + 5 × 409 for the curriculum. |
| B7 | C, silent truncation | Ten save paths still used the bare sanitiser: organisation, product, job and opportunity descriptions, newsletter content, the Community intro, the Advertise intro and "why" sections, Circle plan descriptions, and mentorship full descriptions. A **newsletter Button label over 80 characters was cut silently**, and an unsafe link was silently reduced to its text. | **Fixed (checkpoint):** all use `sanitize_editor_blocks` (limit check + unsafe-link check, then the same sanitiser). A source test fails if any API module calls the bare sanitiser again. |
| B8 | C, concurrency | Record editors (People, Authors, Events, Resources, Organisations, Learning paths, Newsletter issues) silently overwrote each other. | **Fixed (checkpoint):** optional `expectedUpdatedAt` → 409 with keep-mine / load-newer in `useStudioEditorSafety`. Other editors: deferred with reasons (coverage matrix). |
| B9 | C, data loss | **Navigation** menu edits were unguarded until "Save & publish". | **Fixed (B4b).** |
| C1 | C | The legal technology inventory lacks the Phase 5 audio embeds, protected materials, assessment and assignment records. | Batch C (Phase 8) |
| C2 | C | Production audit: email footer postal address missing (Studio → Settings → Site Identity). Don't invent one. | Batch C |
| E1 | R | Notifications `unread-count` 401 at startup (timing). | Batch E (Phase 13) |

## Completed: Batch A

**Backend** (`backend/app/api/v1/pages.py`):
- `PUT /pages/<id>`, `PUT /pages/<id>/status` and `PUT /pages/<id>/review` accept an optional `expectedUpdatedAt` (ISO). If the page changed since, they return **409 `edit_conflict`** with `details.currentUpdatedAt` and `updatedBy`.
  - It's removed from the payload before schema loading, so older clients are unaffected. A malformed value gives 422.
- Create, update and status: the page change and its `PageRevision` snapshot are **one commit**.
- Review stays metadata-only (no content revision). It also refuses a stale version, so nobody records approval of content they haven't seen.

**Frontend:**
- `pages/admin/AdminPageEditor.jsx` (rewritten state handling):
  - draft `form` and saved `baseline` are kept separately; dirty is a structural comparison (`utils/editorState.js`);
  - **review is disabled while there are unsaved changes**, with the reason, and only updates review metadata;
  - a save adopts the server copy only if nothing changed during the request; one save at a time (`busyRef`);
  - "Save changes" keeps the status; "Save and publish" and "Switch to draft (take offline)" are explicit, and the latter is confirmed;
  - partial success is reported precisely ("Your changes were saved, but the page was not published…");
  - a status line shows: all changes saved / unsaved / saving / save failed / newer changes on the server / draft recovered, plus the last-saved time;
  - conflict panel: load the newer version (discarding yours, confirmed) or keep yours and replace theirs (confirmed; the old version stays in revisions);
  - block count, word count and field counters.
- `hooks/useUnsavedChangesGuard.js`: the native `beforeunload` prompt, and interception of in-app link clicks. WSF uses `<BrowserRouter>`, which has no `useBlocker`, so clicks are intercepted at the document in the capture phase.
- `components/cms/UnsavedChangesDialog.jsx`: Save and continue / Discard / Keep editing (Escape keeps editing).
- `utils/editorDrafts.js`: a **per-tab safety copy** in `sessionStorage`, key `wsf-editor-draft:<user>:<type>:<id|new>`.
  - It contains only the form. It's deleted on save or discard, or by the browser when the tab session ends, and after at most 7 days.
  - It's offered back after a refresh, Back or a sign-in expiry (Restore / Discard), with a warning if the page was saved since.
  - A full or blocked storage is reported ("could not keep a safety copy: save soon"), never thrown.
- `utils/editorErrors.js`: specific messages for 401, 403, 409, 413, 422 (with field details), 429, 5xx and network loss. **The draft is kept in every case.**
- `api/client.js`:
  - requests flagged `keepSessionOnAuthFailure` don't clear the sign-in, redirect, or null the token when a refresh fails;
  - the editor reports it; after signing in again in another tab, the next save in this tab succeeds (shared refresh cookie).
  - All other requests behave as before.
- `api/pages.js`: editor writes send `expectedUpdatedAt` and use that flag.
- `components/cms/LineListField.jsx` and `utils/lineList.js`: line lists with `n/max` counters and per-line limits. Used for Learning Outcomes (12 × 300), Skills (12 × 60) and Prerequisites.
- `pages/admin/AdminLearningProgramEditor.jsx`:
  - blocks saving over a limit before any request (all text kept);
  - stale-response fix;
  - field-specific server errors in the toast.
- `utils/learningProgramPayload.js`: blank lines are trimmed and removed only in the payload.

**Legal inventory** (`backend/app/services/legal_audit.py`): new entry `wsf-editor-draft:*` (essential, sessionStorage, Studio staff only, duration as above). The existing storage-inventory test enforces that it's listed.

**Staff documentation:** `STUDIO_EDITOR_SAFETY.md`.

## Tests run for Batch A

| Test | Result |
|---|---|
| `backend/tests/test_page_editor_reliability.py` (new): 70-block Cookie Policy and 106-block Editorial Policy persist in full, with subtitle, SEO and effective date; the revision holds the full content; review changes nothing else; public API; stale tab gets 409 and the newer save survives; stale review and status refused; older clients without the token work; bad token 422; every change has exactly one revision; review writes none; permissions; system page undeletable and slug fixed | **4 / 4** (5 cases) |
| Related backend suites: pages CMS, legal audit (storage inventory), auth, general page shell | **63 passed** |
| `frontend/src/utils/editorReliability.test.js` (new): structural comparison; draft scoping, TTL and quota; error messages for each status; outcome and skill limits; editor invariants (review never touches the form, functional `setForm`, guard, no concurrent saves, partial success, `suppressAuthRedirect`) | **5 / 5** |
| Full frontend suite | **336 / 336** |
| Lint (oxlint) | 69 warnings, 0 errors (= baseline) |
| Production build | passes |
| **Browser** (Chromium, local seed reproducing production: pages 5 and 6 with 6 blocks; script kept with the test outputs) | **42 / 42** |

The browser test covers the incident end to end, for both 70 blocks (Cookie Policy) and 106 blocks (Editorial Policy), adding blocks through the real editor UI:
- open; edit subtitle, SEO and effective date;
- Mark reviewed is disabled (a forced click sends nothing);
- leaving via a link asks; Keep editing keeps everything;
- refresh, then the restore offer, then all blocks back;
- Save, then the database holds every field and the page stays published;
- reload shows no stale recovery offer;
- Mark reviewed changes neither content nor date;
- the public API serves the full policy.

Also covered:
- **save failures** (401 with failed refresh, network loss, 500, 413): still in the editor, draft intact, accurate message;
- **two-tab conflict:** detected, nothing overwritten, an informed "keep mine" saves;
- **Learning Outcomes:** Enter works, 13/12 shown, save blocked before any request, text kept;
- no page errors.

## Batch B progress

**B1: page revisions (commit `3a12166`).**
- `GET /pages/<id>/revisions/<rid>` returns the full restorable snapshot (title, internal name, subtitle, content, hero image, SEO, effective date) plus status, block count and which images have since been deleted. Same-page check; `pages.manage`.
- The revision list shows block count and status. Before the first change to a page whose history lacks its current state, a "Version before this change (recorded automatically)" snapshot is written, so seeded pages can always be returned to.
- In the editor: View (rendered preview, what differs, missing images), then "Load this version into the editor", disabled while there are unsaved changes and confirmed first. Nothing changes on the site until Save; restore is a normal save (new revision, nothing deleted, slug and status never restored). No separate restore endpoint was needed.

**B2: Article editor (this checkpoint).** See issue B2a.
- Backend: shared `app/services/edit_conflicts.py` (`pop_expected_version`, `check_version`), used by Pages and the Article PUT. Optional, so older clients still work.
- Frontend: `utils/articleEditorState.js` (workflow fields excluded from dirty comparison and from recovery), `ArticleWorkflowPanel` `disabledReason`, `api/articles.js` editor flags and version token.
- Not changed: article workflow endpoints themselves (they act on the saved article and have no content payload), article revision history UI (articles keep revisions server-side; a viewer like B1's is a B4 candidate).

**Tests (B1 + B2):**
- backend `test_page_editor_reliability.py`, `test_pages_cms.py`, `test_articles.py`, `test_article_workflow.py`: 81 passed;
- frontend `editorReliability.test.js` 7/7; lint 69 warnings, 0 errors (unchanged); build OK;
- browser (local seed server, never production): B1 8/8, B2 10/10. B2 covers: unsaved edits disable workflow actions with the reason; safety copy written; a save from elsewhere gives a conflict and the edit stays; "keep mine" saves all 40 blocks; Submit for review then changes only the status; reload offers the draft back with the server's workflow status kept.

**B3: content limits and silent truncation (this checkpoint).** Full table in `STUDIO_CONTENT_LIMITS.md`.
- Server: `app/services/content_limits.py` checks raw content before the sanitiser and refuses anything over a limit with a 422 naming module, lesson, block and field (`errors.details.limits` lists up to 20). Wired into `sanitize_editor_blocks` (lessons, pages, articles, people, authors, events, resources, learning paths, taxonomies), module assessments, the final assessment and its settings. Out-of-range quiz settings and assignment word limits are refused instead of silently reset.
- Studio: `constants/contentLimits.js` (mirror, checked by a backend test), `utils/contentLimits.js` pre-save checks in the curriculum, course (overview, final assessment), page and article editors with a full `LimitProblemList`; `LimitedInput`/`LimitedTextarea` counters replace `maxLength` in block, question and assessment fields; `LinesField` now uses `LineListField`; transcripts show 50,000; Studio-wide paste guard for remaining `maxLength` fields; homepage/newsletter benefit lists fixed; Media Library states and pre-checks 10 MB.
- Older vs current engine: both final assessment and quiz engine are 25 questions; knowledge checks 5.
- Not changed: blocks editors outside Studio (none); organisation, product, job, opportunity, newsletter, Circle, community, advertise and mentorship descriptions still use `sanitize_content_blocks` directly. They contain no structured learning blocks in practice, but switching them to `sanitize_editor_blocks` is a B4 item.
- Tests: backend `test_content_limits.py` plus learning phases 2/3/5/6/7, learning CMS, media persistence, admin phase 6, page editor: 101 passed. Frontend `contentLimits.test.js` 4/4; full frontend 342/342; lint 69 warnings, 0 errors (unchanged); build OK.

**B4a: Learning course editor (details + curriculum).** Confirmed defects fixed:
- **"Save draft" on a published course took it offline**, and the status menu in the Publishing panel was ignored by every button (the A5 pattern). Now: "Save changes" keeps the saved status; Publish / Switch to draft (take offline) / Archive are separate, confirmed actions; the status is shown, not a dead menu.
- **No unsaved-changes protection for the course or its curriculum** (20–72 lessons edited in one session could be lost by a link, refresh or Back). Now one guard covers details and curriculum together, with a dialog that can save both, plus a per-tab safety copy (`wsf-editor-draft:<user>:learning-program:<id>`, form + modules) offered back on return.
- **No concurrency protection.** Course details: `expectedUpdatedAt` on PATCH. Curriculum: saving it doesn't change the program row, so a new `curriculumVersion` (hash of every module/lesson field the curriculum save writes, `app/services/curriculum_version.py`, admin payloads only, no migration) is sent as `expectedCurriculumVersion`; a reorder, rename or removal elsewhere gives 409 `edit_conflict` with load-newer / keep-mine. Both optional for older clients.
- **Saving the course details replaced the curriculum state** (`setModules(modulesToForm(saved))`) and the curriculum editor ignored later server copies; the curriculum is now controlled by the course editor and only replaced by its own save (functional, never over newer edits).
- **New lessons could be sent twice**: editing during an in-flight curriculum save kept id-less lessons. The curriculum is `inert` while saving.
- Session expiry keeps the editor (editor request flags on create/patch/curriculum).
- Verified unchanged: lesson ordering and nested blocks (24 lessons, order and content kept), module assessments, media references (the curriculum payload still sends every block and thumbnail id), removal confirmation for lessons with learner progress.
- Tests: `test_learning_editor_reliability.py` 2 new; learning CMS, enrollments, phase 6/8, text-first/paths: 138 passed. Frontend 8/8 in `editorReliability.test.js`. Browser: 11/11 (published 24-lesson course: counts, no "Save draft", curriculum flagged, safety copy, leave dialog, conflict keeps rename, keep-mine saves 24 lessons in order, details save keeps published).

**B4b: every other Studio record editor.** Confirmed defects fixed:
- **"Save draft" took live records offline** in 12 editors: Authors, Circle plans, Events, Jobs, Opportunities, Organisations, People, Products, Resources, Series, Topics and Learning paths. This is the same pattern as the course editor. Each also had a status menu that the buttons ignored. The shared `components/cms/PublishingActions.jsx` now provides:
  - for a new record: Save draft / Publish;
  - for an existing record: "Save changes", which keeps the saved status, plus a separate Publish when the record isn't live, a confirmed "Switch to draft (take offline)", and the editor's other explicit status buttons, which are unchanged.
- **No unsaved-changes protection, no safety copy, and stale overwrites** in all of the above, plus Mentorship programmes, Sponsors, the Community and Advertise pages, Homepage Builder, Navigation, Footer and Women Who Shaped History.
  - The shared `hooks/useStudioEditorSafety.jsx` adds:
    - the baseline and dirty state;
    - the guard with a Keep editing / Discard dialog;
    - the per-tab safety copy `wsf-editor-draft:<user>:<type>:<id|new>`, offered back on return. The workflow status is never restored from it.
  - Saves are functional: a response never replaces newer typing.
- **Navigation** keeps every menu's edits in memory until "Save & publish", and that publishes one menu at a time. Nothing guarded those edits, and the save response could replace typing done during the save. Now only the saved menu counts as saved (menus are merged in place, order kept); unsaved edits to the other menus stay guarded, and typing during a save is kept (the hook's `markSaved` accepts an updater).
- **The Community and Advertise status buttons replaced unsaved edits.** Publish/Unpublish now refuses while there are unsaved changes and says why ("Save your changes first…").
- Not changed:
  - **Settings** uses `useSettingsSection`, which saves one section at a time.
  - **Newsletter issues:** "Save draft" still moves a *ready* issue back to draft. Nothing is published by it, but it is a workflow risk to revisit in Batch C.
  - Concurrency tokens (`expectedUpdatedAt`) for these record APIs are not added yet. The safety copy and the guard cover the main loss paths; per-record 409s are a Batch E candidate.
  - Organisation, product, job, opportunity, newsletter, Circle, community, advertise and mentorship descriptions still use `sanitize_content_blocks`, as noted under B3.
- Tests:
  - Frontend `editorReliability.test.js` 9/9, with a new invariant test across the 20 editors. Full frontend suite 344/344.
  - Lint: 65 warnings, 0 errors (baseline 69). Build OK.
  - Browser, local seed only: 11/11. The run checked that:
    - all 18 protected editors load;
    - a published profile shows no "Save draft";
    - leaving with edits is held by the dialog;
    - "Save changes" keeps the profile published and saves the edit;
    - an Advertise status change is refused while edits are unsaved, and the edit stays;
    - Navigation: leaving with an unsaved menu is held; Keep editing stays; Discard leaves.
  - The backend is unchanged.

**B4c: Article revision view and restore.** Feasible with no migration: articles already saved a full snapshot on every save and workflow change, but there was no way to see one.
- Backend:
  - `GET /articles/<slug>/revisions` now also returns the block count and status (latest 50).
  - New `GET /articles/<slug>/revisions/<id>` returns the full snapshot and the images deleted since. It checks the same article and the editor's permission (`_can_edit`).
  - Before a change to an article with no snapshot of its current state, "Version before this change (recorded automatically)" is written.
  - The missing-image check is shared with pages (`app/services/revision_media.py`).
- Studio: a "Revision history" panel in the Article editor (`ArticleRevisionPanel`, `utils/articleRevisions.js`).
  - View shows the rendered version and which fields differ from the saved article.
  - "Load this version into the editor" is refused while there are unsaved edits, and is confirmed. It fills only the writing: title, subtitle, excerpt, body, sources, hero image and SEO.
  - It never restores the slug, status, schedule, approval, byline, taxonomy, sponsorship or AI disclosure. Deleted images are left empty, and the editor is told.
  - Nothing changes on the site until Save, which is a normal save: validation, conflict check, and a new revision. Nothing is deleted.
- Tests:
  - Backend: `test_article_revisions_show_full_content_and_restore_through_a_normal_save`. With the page, article and workflow suites: 82 passed.
  - Frontend: restore-field test; full suite 345/345.
  - Browser: 7/7. The history lists 40- and 3-block versions; the view shows the differences; loading saves nothing; saving restores 40 blocks and the subtitle with the status and slug unchanged; the restore is a new revision.

## Batch B checkpoint

### Remaining gaps reviewed

**1. Newsletter "Save draft" reversing a ready issue.** Intended workflow, confirmed in `newsletter.py`:
- **draft:** may be incomplete.
- **ready:** subject and content present, ready to export. WSF never sends on a schedule, so "ready" triggers nothing.
- **sent:** set only by recording an external send, and it appears in the public archive.
- **archived:** hidden.

Verdict:
- **A workflow defect, not content loss.** Reversing ready to draft deleted nothing, but every save silently undid a workflow decision, and archived issues were un-archived the same way.
- **One genuine data-integrity defect in the API.** Any ordinary save of a sent issue reset its status.

Both are fixed (B5). Delivery, export, consent, double opt-in and suppression code are unchanged.

**2. Optimistic concurrency on the other record editors.** The cost per editor is small: two lines on the server and the shared hook in the editor. It was implemented where a silent overwrite destroys substantial writing (B8):
- People and Author bios;
- Event, Resource and Organisation descriptions;
- Learning paths;
- Newsletter issues.

Deferred, each with a reason:
- **Topics, Series, Jobs, Opportunities, Products, Circle plans, Mentorship programmes, Sponsors:** short records, edited by one small team. A conflict costs at most one short form, and the safety copy plus the guard cover the main loss paths. Adding the check later is mechanical and the same for each.
- **Community and Advertise pages, Homepage Builder, Navigation, Footer, Women Who Shaped History, Settings:** single configuration documents, usually edited by one administrator. The status actions already refuse while there are unsaved edits.

Two more limits:
- **Atomicity:** the comparison and the update are now one locked step (B6).
- **`updated_at` only moves when a column of the main row changes.** A save that changes only links in a separate table, such as topics or series, doesn't move the version. A concurrent change of that kind isn't detected. This is acceptable for these records; record it if an editor ever relies on it.

**3. Remaining bare-sanitiser paths.** Ten were found and all were switched (B7). Truncation was reachable in practice only for the newsletter Button label (over 80 characters). The other editors offer only block types with no length limits: paragraph, heading, list, quote, image, highlight and divider. Silent link stripping was reachable in all ten.

Unsafe HTML protection is unchanged: the same `sanitize_content_blocks` still runs on every save. The editor path adds a clear refusal first.

Two existing tests asserted the old behaviour, a `<script>` silently stripped with a 200. They now assert the stricter behaviour: a 422 naming the block, nothing stored, and safe formatting still saved.

### Draft recovery: what is supported where

| Capability | Where | Notes |
|---|---|---|
| Refresh / tab-close warning | every editor in the matrix | browser `beforeunload` prompt while there are unsaved edits |
| Internal navigation protection | every editor in the matrix | Studio links are held by a Keep editing / Discard (or Save) dialog. **Browser Back is not intercepted** (`BrowserRouter`); the safety copy is offered on return. |
| Tab-scoped recovery (safety copy) | every editor in the matrix | `sessionStorage` key `wsf-editor-draft:<user>:<type>:<id\|new>`, written 0.5 s after typing stops, cleared on save or discard, expires after 7 days. The workflow status is never restored from it. |
| Recovery after closing the tab or a browser crash | **not supported, by design** | `sessionStorage` ends with the tab. A restored session ("reopen closed tab") may bring it back, but that isn't guaranteed. Unpublished text is **not** kept in `localStorage` or on the server without an explicit save: confidentiality on shared computers, and no automatic saving or publishing without the administrator. |
| Session expiry during a save | Page, Article, course + curriculum, People, Authors, Events, Resources, Organisations, Learning paths, Newsletter issues | the session is kept and the editor shows the error. Elsewhere the default sign-in redirect applies; the safety copy is offered back after signing in again **in the same tab**. |
| Stale save-response protection | every editor in the matrix | a response never replaces text typed during the save |
| Concurrent editing protection | Page, Article, course details, curriculum, People, Authors, Events, Resources, Organisations, Learning paths, Newsletter issues | optional `expectedUpdatedAt` (`expectedCurriculumVersion`), row-locked, 409 with keep-mine / load-newer |
| Revision preview and restore | Pages (B1), Articles (B4c) | other records keep no revision history; adding it means new tables (a migration), so it's deferred |

### Editor coverage matrix

Status codes:
- **IT:** implemented and tested, including in a browser.
- **IA:** implemented, with automated tests, not browser-tested beyond the editor loading.
- **EV:** existing behaviour verified.
- **NA:** not applicable.
- **DF:** deferred; the reason is in the last column.

Columns:
1. Dirty-state tracking.
2. Navigation protection.
3. Draft recovery (tab safety copy).
4. Failed-save protection (the form is kept on any error).
5. Authentication interruption (session kept on 401).
6. Stale-response protection.
7. Optimistic concurrency.
8. Publication-status protection.
9. Field validation.
10. Silent-truncation protection.
11. Revision preview.
12. Revision restoration.

The last two columns are the tests that cover each editor and its known limitations.

| Editor | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | Tests | Limitations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pages (system and custom) | IT | IT | IT | IT | IT | IT | IT | IT | IT | IT | IT | IT | backend page reliability, frontend, browser A + B1 | Back not intercepted |
| Articles | IT | IT | IT | IT | IT | IT | IT | IT (workflow actions refused while dirty) | IT | IT | IT | IT | backend article/workflow, browser B2 + B4c | Back not intercepted |
| Learning course details | IT | IT | IT | IT | IT | IT | IT | IT | IT | IT | DF | DF | backend course reliability, browser B4a | no course revision history (needs a migration) |
| Curriculum: modules, lessons, assessments | IT | IT | IT | IT | IT | IT | IT (curriculum hash) | NA (saved with the course) | IT | IT | DF | DF | as above (24 lessons) | as above |
| People | IT | IT | IA | IA | IA | IA | IT | IT | EV | IA | DF | DF | backend conflict, browser B4b | no revision history |
| Authors | IA | IA | IA | IA | IA | IA | IA | IA | EV | IA | DF | DF | backend conflict, frontend invariants | as above |
| Organisations | IA | IA | IA | IA | IA | IA | IA | IA | EV | IA | DF | DF | backend conflict | as above |
| Events | IA | IA | IA | IA | IA | IA | IA | IA | EV | IA | DF | DF | backend conflict | as above |
| Resources | IA | IA | IA | IA | IA | IA | IA | IA | EV | IA | DF | DF | backend conflict | file upload and save are separate actions (upload first) |
| Learning paths | IA | IA | IA | IA | IA | IA | IA | IA | EV | IA | DF | DF | backend conflict | as above |
| Newsletter issues | IT | IA | IA | IA | IA | IA | IA | IT (ready kept; sent locked) | EV | IA (Button label) | DF | DF | backend newsletter, browser B4b | sending is external; unchanged |
| Topics, Series | IA | IA | IA | IA | DF | IA | DF (short records) | IA | EV | IA | DF | DF | frontend invariants | default sign-in redirect on expiry |
| Jobs, Opportunities, Products, Circle plans | IA | IA | IA | IA | DF | IA | DF (short records) | IA | EV | IA | DF | DF | frontend invariants | as above |
| Mentorship programmes, Sponsors | IA | IA | IA | IA | DF | IA | DF | EV (status is separate) | EV | IA | DF | DF | frontend invariants | as above |
| Community page | IA | IA | IA | IA | DF | IA | DF (one document) | IA (refused while dirty) | EV | IA | DF | DF | backend community, frontend | not initialised in the local seed, so not browser-tested |
| Advertise page | IT | IT | IA | IA | DF | IA | DF (one document) | IT (refused while dirty) | EV | IA | DF | DF | backend advertise, browser B4b | — |
| Homepage Builder | IA | IA | IA | IA | DF | IA | DF (one document) | NA (publishes on save) | EV | IT (benefits list) | DF | DF | frontend | — |
| Navigation | IT | IT | IA | IA | DF | IA | DF (one document) | NA (publishes per menu) | EV | NA | DF | DF | frontend, browser B4b | saving publishes that menu immediately (as designed) |
| Footer | IA | IA | IA | IA | DF | IA | DF | NA | EV | NA | DF | DF | frontend | — |
| Women Who Shaped History | IA | IA | IA | IA | DF | IA | DF | NA (picks published stories) | EV | NA | DF | DF | frontend | — |
| Settings sections | DF | DF | DF | EV | DF | EV | DF | NA | EV | IT (paste guard) | NA | NA | existing | short per-section forms; guard deferred (low impact) |

"Silent truncation" for every editor also includes the Studio-wide paste guard (B3): a paste that won't fit a `maxLength` field is refused with the limit stated.

### Batch B deployment readiness

| Item | Result |
|---|---|
| Branch | `claude/eloquent-mendel-b4cuif` |
| Latest commit | see the final commit of the checkpoint (reported in the hand-off) |
| Subphases | A (`984b558`), roadmap reconciliation (`ca13526`), B1 (`3a12166`), B2 (`d0bd7b1`), B3 (`6921347`), B4a (`089f504`), B4b (`ee06e98`), B4c (`0d7d6fd`), checkpoint (this commit) |
| Confirmed defects corrected | A1–A10, B1, B2a, B3–B9 (table above) |
| Backend tests | **Full run** (5 isolated databases, 166 files, code at B4c `0d7d6fd`): **4,372 passed, 1 failed, 0 errors, 0 skipped** (baseline 4,359 passed + 1 failed; +13 new Batch A/B tests). The one failure is the known date-dependent Circle test (now fixed, module 29/29). **Targeted rerun on the final checkpoint code** (`1bb4d91`; the 101 files that touch every endpoint changed after `0d7d6fd`, including all changed test files and the Circle module): **2,880 passed, 0 failed, 0 errors, 0 skipped**. No regressions; no pre-existing failures remain. |
| Frontend tests | 347/347 (`node --test`) |
| Browser tests (local seed server only, never production; 94/94) | Batch A 42/42, B1 8/8, B2 10/10, B4a 11/11, B4b 16/16, B4c 7/7. Race scripts: article 1×200 + 7×409, page 1×200 + 7×409, curriculum 1×200 + 5×409. |
| Build | OK (Vite) |
| Lint | 65 warnings, 0 errors (baseline 69, none added) |
| Migrations | **none** (no Alembic revision since production head `e0a2c4e6f8b0`) |
| Dependencies | **none** added or changed (backend requirements, `package.json`) |
| Environment variables | **none** |
| Nginx | **none** for A/B (the LE 4/5 material-upload block, O1, is still pending from the 1 December deployment) |
| CSP | **none** |
| Deployment order | backend and frontend together, in one release. The new frontend sends `expectedUpdatedAt` / `expectedCurriculumVersion`, which the deployed backend's schemas would reject (422). The new backend accepts saves from the old frontend (the tokens are optional), so a short window where the new backend serves the old frontend is safe; the reverse is not. |
| Rollback | redeploy `0f7de55` for both. Nothing to revert in the database: the only new rows are ordinary revision snapshots ("Version before this change (recorded automatically)"), which the old code reads normally. |
| Compatibility with the production database | read-compatible. Behaviour differences on save that administrators may notice: (1) content containing a link the sanitiser would have dropped, or a field over a Studio limit, is now **refused with a message** instead of being cut; production content was sanitised on its last save, so normal resaves are unaffected, but directly seeded or imported content could hit it. (2) Saving a *sent* newsletter issue is refused (archive still works). (3) Simultaneous saves now give one winner and a conflict, not a silent overwrite. |

**Verdict: Batch A and Batch B together are suitable for a standalone production deployment** before the larger roadmap continues. Conditions:
- deploy the backend and frontend together, in one release;
- no migration to run;
- afterwards, run the production acceptance checklist (deployment report §10) and a Studio smoke test: open and save a page, an article, a course and a newsletter issue; confirm a stale tab gets the conflict notice.

The 1 December items (O1 Nginx upload block, acceptance confirmation) are independent and still open.

*(Historical.)* Production was on `0f7de55` at the checkpoint; the owner deployed Batch A + B at `e47b908` on 6 December 2026.

**Test-fixture notes (not defects):**
- The browser scripts share the local seed database. Batch A leaves page 5 at 70 blocks and page 6 at 106, B1 expects 6, and an interrupted run leaves page 3's subtitle saved. `scratchpad/hard/reset_pages.py` restores pages 3, 5 and 6 through normal saves before a run.
- B1's history check is now relative (one new revision, nothing deleted) instead of assuming exactly 3 revisions.
- The PostgreSQL service stopped once when the session's worker restarted; the affected run was repeated after restarting it.

**Remaining Batch B limitations:**
- Browser Back is not intercepted (`BrowserRouter`). Mitigated by the safety copy; a data-router move is assessed in Batch E.
- There is no recovery after the tab is closed, by design.
- Concurrency checks are deferred for the short records and the single-document pages listed above.
- Revision history exists for Pages and Articles only.
- A save that changes only linked tables doesn't move `updated_at`.
- Settings sections have no unsaved-changes guard.
- The date-dependent Circle test: see the regression notes.

## Batch D progress

Plan: `BATCH_D_ARCHITECTURE.md` (D0). Nothing here is deployed or commercially activated. Every new revenue stream is behind an owner switch (`commerce_activation`), and every switch is **off**.

### D0 Architecture and plan: complete

The audit, reuse map, data-model plan, calculation sequence, activation controls and traceability are in `BATCH_D_ARCHITECTURE.md`. The owner decision register is above.

Audit finding: a partner program can currently be `circle_only`, and Circle then opens it. Existing access is not changed (it would remove entitlements). New partner `circle_only` saves are refused without an approved agreement (D2), and reconciliation lists existing ones (O27).

### D1a Partner records and versioned agreements: complete (backend)

- **Tables:**
  - `partner_profiles` (one per Organization; lifecycle inquiry → applied → under_review → approved → active ↔ suspended → terminated → archived; a reason is required for suspend, terminate and archive);
  - `partner_members` (organization-scoped roles owner, content_editor, finance_viewer, reporting_viewer; no global permission);
  - `partner_agreements` and `partner_agreement_programs`.
  - Migration `d1a0b2c4e6f8` (additive).
- **Agreements:**
  - Versioned by `(partner, reference, version)`.
  - Lifecycle draft → approved → active ↔ suspended → terminated. Activating version N+1 supersedes version N.
  - "Expired" is computed from `effective_to`.
  - At most one active version per reference (partial unique index), and a program is covered by at most one active agreement.
  - **No default revenue share:** both share columns are NULL until entered. Basis points 0–10000, and the DB enforces partner + WSF = 10000.
  - Approval lists what is missing and supplies nothing.
  - Circle and Lifetime inclusion is refused until a compensation model exists (O22).
  - Approve, activate, suspend, resume and terminate need `finance.approve`. Self-approval is allowed but recorded in the audit log. `FINANCE_REQUIRE_SEPARATE_APPROVER=true` requires a second approver (O25).
- **Frozen terms:**
  - The service refuses edits to a non-draft version (409 `agreement_locked`).
  - A PostgreSQL trigger (`trg_partner_agreement_freeze`) refuses any UPDATE of a commercial column, or a return to draft, once a version leaves draft. This was tested by writing directly to the DB.
- **Termination:** terminating a partner ends its open agreements. Agreements, ledger and access are kept.
- **Permissions (new, need `flask seed-roles` on deploy):**
  - `partners.manage` and `finance.view` go to admin.
  - `finance.manage` and `finance.approve` go to super_admin and the new `finance_manager` role.
- **Activation switches:**
  - `GET/PUT /api/v1/admin/commerce/activation` (`finance.manage`), audited.
  - All off by default. `partnerBundles` is blocked in code until O11.
- **New optional config:** `COMMERCE_REPORTING_TIMEZONE` (default `UTC`) and `FINANCE_REQUIRE_SEPARATE_APPROVER` (default off). Neither is required.
- **Tests:**
  - `tests/test_partners_d1a.py` 17/17 passed.
  - Migration `e0a2c4e6f8b0` → head → `e0a2c4e6f8b0` → head on an isolated DB: existing rows in 13 tables preserved.
- The Studio screens for D1 come with D1c.

### D1b Append-only ledger and revenue allocation: complete

- **Tables:**
  - `partner_sales`: one per verified payment. It holds the agreement version, a frozen `terms_snapshot`, list/discount/charged amounts, partner/WSF/affiliate shares, fee and tax reconciliation status, dispute status and `available_at`. DB checks: charged = list − discount, and shares sum to charged.
  - `sale_adjustments`: refunds and chargebacks, each with a unique external reference.
  - `ledger_entries`: signed `amount_minor` and `reserved_minor`, a unique idempotency key, and reversals linked one-to-one.
  - `resource_payments.commercial_snapshot`: nullable JSON, so existing rows are unaffected.
  - Migration `d1b0c2e4f6a8` (additive).
- **Immutability in PostgreSQL:**
  - `wsf_append_only` refuses UPDATE and DELETE on ledger entries and adjustments. The only change allowed is nulling `created_by_id`/`recorded_by_id` for account-deletion SET NULL.
  - Partner sales may change only their reconciliation columns and can't be deleted.
- **Allocation:**
  - Integer minor units, with floor rounding and the remainder kept by WSF.
  - Fee and tax are deducted only when the agreement lists them **and** the actual amount is known: Paystack's verified `fees` (now captured by `verify_transaction`), or staff entry. Until then the sale is held, not payable.
  - Partner-borne or shared affiliate commission comes off the partner base.
  - Refund and chargeback reversal follows the agreement rule: `pro_rata`, `partner` or `wsf`.
  - Sale-linked entries are re-truing deltas, so replays are no-ops.
- **Recording:**
  - Refunds and chargebacks are recorded only. Nothing is executed in Paystack.
  - The total returned can't exceed the amount charged, and each sale has at most one chargeback.
  - A dispute won restores the earnings.
  - Manual adjustments need a reason and an idempotency key; reusing a key with a different amount → 409.
  - Only manual adjustments can be reversed.
- **Not yet wired:** `recognize_partner_sale` is called from checkout only in D2, and partner checkout stays switched off.
- **Tests:** `tests/test_ledger_d1b.py` 20/20 passed. Together with `test_paystack_client.py` and `test_resource_webhook.py`: 67/67.

### D1c Balances, manual payouts, statements and Studio screens: complete

- **Balances**, per partner and currency: gross sales, discounts, refunds, chargebacks, earnings, deductions, held, reserved, paid, outstanding, **eligible = outstanding − held − reserved**, and a negative-balance flag. KES and USD are never combined.
- **Manual payouts** (`payouts`, migration `d1c0d2f4a6b8`): propose → approve → record payment → reconcile; reject, cancel and fail are also available.
  - Needs the `partnerPayouts` switch (off) and a partner marked payout-eligible.
  - Amount must be ≤ eligible and ≥ the agreement minimum, if one is set.
  - Approval re-checks the balance under a row lock and reserves the amount.
  - A partial unique index allows one open payout per party and currency. Four concurrent proposals → exactly one 201 (tested).
  - Completion needs the external reference (unique per currency), a date paid that isn't in the future, and an explicit confirmation.
  - No bank details are stored.
- **Statements** (`financial_statements`, append-only):
  - Monthly per party and currency, in `COMMERCE_REPORTING_TIMEZONE`.
  - Preview is computed live. Finalize (`finance.approve`) applies to ended months only and is idempotent.
  - Recomputing the period later gives the same figures (tested).
  - CSV: amounts labelled as minor units, with a formula-injection guard.
  - No customer PII.
- **Partner portal API** (`/api/v1/partner/...`):
  - Lists only the caller's memberships. Balances, payouts and finalized statements are scoped by member role.
  - A non-member gets 404; a member with the wrong role gets 403.
- **Studio:**
  - *Revenue → Learning partners* (`/admin/partners`, `/admin/partners/:id`): profile, status transitions, team members, the agreement editor and lifecycle actions, and balances.
  - *Revenue → Finance* (`/admin/finance`): tabs for sales (reconcile fee/tax, record refund, chargeback or dispute outcome), ledger with manual adjustments and reversal, payouts, statements (preview, CSV, finalize) and activation switches.
  - Money is typed as text and parsed to minor units without floating point (`utils/commerceInput.js`). The agreement editor never pre-fills a share, minimum or holding period.
- **Docs:** `PARTNER_FINANCIAL_OPERATIONS.md` covers the calculation, rounding, ledger types, refunds, balances, payouts and statements, with fictional examples.

**D1 checkpoint results (actual):**

| Check | Result |
|---|---|
| Batch D backend (`test_partners_d1a`, `test_ledger_d1b`, `test_payouts_statements_d1c`) plus affected payment suites (`test_paystack_client`, `test_resource_webhook`) | 98 / 98 passed; the three D1 files rerun after the snake_case query fix: 51 / 51 |
| RBAC-adjacent suites (admin audit, dashboard, users, article workflow, contact, directory, learning enrollments, navigation, site settings) | 343 / 343 passed |
| Frontend `node:test` | 377 / 377 (baseline 372 + 5 new; an earlier note said 380 because the run command listed some files twice) |
| Lint (oxlint) | 65 warnings, 0 errors (baseline unchanged; none in new files) |
| Production build | succeeded |
| Browser (`scratchpad/hard/e2e_d1.js`, local fixture server, fictional data) | 21 / 21: create a partner from the organization picker; the agreement editor pre-fills nothing; an invalid share is refused; 62.5 % stored as 6250 bps with nothing else invented; approval of an incomplete draft refused with reasons; all 9 switches off; partner bundles blocked; payout refused while switched off; statement preview; phone width; no page errors |
| Migration `e0a2c4e6f8b0` → `d1c0d2f4a6b8` → `e0a2c4e6f8b0` → head on isolated DB `wsf_mig` | `MIGRATION_OK`; existing rows in 13 tables preserved; all 5 triggers present; a direct UPDATE of `ledger_entries` was refused |

Found and fixed while doing this: the shared `apiClient` converts query parameter names to snake_case, so the finance list filters must read `party_type`, `party_id` and `partner_id`. Before the fix, filters sent from the browser were silently ignored. The tests now use the snake_case names.

**Migration review:**
- `d1a0b2c4e6f8`, `d1b0c2e4f6a8` and `d1c0d2f4a6b8` only create new tables, indexes and triggers, plus one nullable column (`resource_payments.commercial_snapshot`). No existing row is rewritten.
- Trigger SQL is frozen inline in each migration.
- Downgrade drops the new tables. It is only safe before any partner sale exists, and each docstring says so.

**Security review (D1):**
- Every finance route is permission-gated (`finance.view` / `finance.manage` / `finance.approve`). The partner portal checks membership and role per partner.
- Input allowlists refuse unknown fields. Amounts must be integers: booleans and floats are refused.
- Payouts are idempotent and safe under concurrency; ledger and statement immutability is enforced by the DB.
- Payloads and CSV carry no customer PII, and CSV cells are formula-guarded.
- Internal notes warn against recording bank details.
- No real payment, refund or payout path exists. Paystack configuration is unchanged.

### D2 Partner checkout through the existing course pipeline: complete (switched off)

- **No second checkout.** A partner programme is sold through the same `ResourcePayment` → verification → `consume_verified_resource_payment()` path as a WSF course (`app/services/partner_checkout.py`).
- **Gate.** `course_ineligibility()` allows a partner programme only when all of these hold:
  - `partnerCheckout` is on (it is **off**);
  - the partner is `active` and financially eligible;
  - an active, in-date agreement covers the programme, with a revenue model (hosted or co-created) and a configured share;
  - the price currency is in the agreement;
  - the buyer disclosures (purchasing arrangement, support contact, refund terms page) are present.
  Every existing course rule (published, Product access, active digital Product, price) still applies.
- **Frozen terms.** Checkout start stores `commercial_snapshot`: the agreement terms, list price and disclosures. The sale is recognised with exactly those terms inside the same locked transaction that creates the purchase. Replays, the webhook and polling all find the one existing sale. A new agreement version applies only to purchases started after it (tested).
- **Fees.** The actual Paystack fee is deducted only when the agreement lists processing fees (tested with a fictional fee). Otherwise nothing is deducted.
- **Refunds.**
  - Finance → Sales records a refund under the agreement rule. For a **full** refund, staff can also end the buyer's access: the purchase is marked refunded, while the enrolment and its progress are kept and any other active purchase still grants access.
  - Ending access after a partial refund is refused (`partial_refund_keeps_access`).
  - Digital orders refuses a "refunded" revoke on a partner sale (`partner_refund_via_finance`), so the partner ledger can't be skipped.
  - WSF never executes refunds.
- **Certificates.** A partner programme issues a certificate only when its active agreement explicitly approves it **and** names the issuer. The certificate carries that issuer, and the PDF states it is a completion certificate, not an accreditation or qualification. Approval now refuses `certificateEligible` without an issuer.
- **Circle and Lifetime.** Partner programmes stay excluded from Lifetime (unchanged) and are never sold as included. A programme can't **newly** become partner + Circle-only (`partner_circle_not_allowed`, O22). The check runs before any field changes. Existing ones keep their access and are listed under *Partner programmes to review* (`GET /admin/commerce/reconciliation/programs`, O27). Nothing is changed automatically.
- **Disclosures.** The course page and the purchase-first checkout summary show: provider, purchasing arrangement, support contact, refund terms link (https or same-site path only), certificate status, and "Not included in WSF Circle or WSF Lifetime".
- **Security fix in D1a validation.** The refund-terms link previously accepted protocol-relative values (`//host`, `/\host`) as "site paths". These are now refused server-side, and the browser renders only https or same-site links.

**D2 checkpoint results (actual):**

| Check | Result |
|---|---|
| `tests/test_partner_checkout_d2.py` | 19 / 19 passed |
| Affected suites, shard A (course purchases, guest checkout, resource purchase, certificates ×3, Circle/Lifetime ×4, checkout phase 1, webhook, Paystack client) | 437 / 437 passed |
| Affected suites, shard B (learning admin/expansion phases 2–8, imports ×2, text-first/Lifetime, D1a/D1b/D1c) | 173 / 173 passed |
| Frontend `node:test` | 378 / 378 (372 + 5 D1 + 1 D2) |
| Lint | 65 warnings, 0 errors (baseline unchanged) |
| Build | succeeded |
| Browser `e2e_d2.js` (fictional partner course seeded into the local fixture DB) | 7 / 7: disclosure box with provider, arrangement, support, refund link, no certificate, not in Circle/Lifetime; Studio partner list; no review needed for a fully set-up programme; no page errors |
| Browser `e2e_d1.js` rerun at D2 (fresh fixture DB) | 21 / 21 |

**Migrations:** none in D2.

**Security review (D2):**
- Price, currency and terms come from the server only, never from the request.
- The sale is recorded in the purchase's locked transaction and is idempotent. If the amount doesn't match its snapshot, nothing is committed and the payment stays verified for reconciliation.
- The switch is off by default, and enabling it is audited.
- Disclosure links are validated on both server and client.
- No customer PII is added to finance payloads.
- No real payment, refund or payout is possible from this code.

### D3a Partner course authoring, staff review and scoped media: complete (backend)

Full description: `PARTNER_CONTENT_WORKFLOW.md`. The browser screens (partner dashboard, staff review UI) and aggregate partner reporting follow in D3b.

- **Partner portal authoring** (`/api/v1/partner/partners/<pid>/programs…`, `app/services/partner_content.py`). Owners and content editors can create drafts, edit details and curriculum, import, upload media and materials, and submit or withdraw. Reporting viewers have read-only access; finance viewers have none.
  - Every save reuses the Studio schema, sanitiser, curriculum checks, edit-conflict checks and import validator.
  - A partner member never uses a Studio endpoint and never gains a global permission.
- **Locked commercial settings.** Status, access type, product, checkout, Lifetime, featured, certificate, external URL, instructor and provider can't be set by a partner (422 `field_not_allowed`), and imports drop them. A partner draft is always an unpublished paid-product draft with no product and certificates off.
- **Isolation.**
  - A partner sees only their own organization's partner-authored courses. Another partner's courses and WSF-built courses (even ones naming the organization) return 404.
  - Media: `media.organization_id` tags partner uploads. A save that references any other media, by id or by public path, is refused (422 `media_not_owned`).
- **Review lifecycle**: draft → submitted → approved | changes_requested; published.
  - Partner editing is locked while submitted or approved.
  - Approval is an explicit `learning.manage` action and records the content hash.
  - Studio can publish a partner course only when its current content equals the approved version (409 `partner_review_required`, checked before any field changes).
  - The history is kept in `learning_program_reviews`, which is append-only.
  - Studio review API: `/api/v1/admin/commerce/reviews…`, with a checklist.
- **Published courses (conservative, documented limitation).** There is no side-by-side revision. A partner can't edit a live course. WSF edits it itself, or unpublishes it and sends it back for changes, after which it needs review again. Learner enrolments and progress are never touched.
- **D3.8 suspension, termination and removal.**
  - A removed member loses access immediately.
  - A suspended or terminated partner is read-only, with no new sales.
  - When an agreement expires, new sales stop.
  - Existing learners keep their access, and the ledger and statements are kept.
- **Fix found by this checkpoint's regression (pre-existing since D1).**
  - The account-deletion registry (`account_privacy.FK_TREATMENT`) didn't cover the 15 Batch D user links. They are now registered: actor links are detached and records kept; a partner membership ends with the account.
  - `wsf_append_only()` refused the account-deletion SET NULL of `financial_statements.finalized_by_id`, so deleting an account that had finalized a statement would have failed. The function now tolerates exactly that column too (tested: the record is kept, any other change is still refused).
- `media.organization_id` uses `use_alter`: organizations → media (logo) made this a foreign-key cycle.

**D3a checkpoint results (actual):**

| Check | Result |
|---|---|
| `tests/test_partner_content_d3a.py` (two fictional partners, D3.9 list) | 23 / 23 passed |
| `tests/test_account_privacy.py` | 13 / 13 passed (registry 67 → 82) |
| Affected suites, shard A (account privacy, imports ×2, learning CMS, learning media persistence, media JSON guard, organizations) | 135 / 136 at first run; the one failure was the registry gap above, fixed and re-run |
| Affected suites, shard B (D1a, D2, partnerships CMS, resource media contract, learning privacy, certificate privacy) | 81 / 81 passed |
| D1b ledger + D1c payouts/statements (rerun after the trigger change) | 34 / 34 passed |
| Migration round trip (`mig_test.sh`: upgrade, downgrade, upgrade on seeded baseline) | MIGRATION_OK; counts preserved for 13 tables |

**Migration `d3a0e2f4b6c8`** (down `d1c0d2f4a6b8`):
- Additive: `learning_programs.review_status` and `approved_content_hash`, `media.organization_id`, and the `learning_program_reviews` table with its append-only trigger.
- Replaces the body of `wsf_append_only()`. Downgrade restores the D1b body byte for byte.
- All existing rows keep NULLs, so existing courses and media are unchanged.

**Security review (D3a):**
- Authorization uses membership + role + organization ownership on every route. There's no path from a partner role to a Studio or finance endpoint (tested, including direct API requests).
- Commercial fields can't be set by a partner, and approval and publishing stay WSF actions.
- There's no cross-organization media claim (by id or by path), and storage paths are never returned.
- Uploads use the existing strict media service and protected-material storage, and are rate-limited.
- Review history can't be edited.

### D3b Partner dashboard, staff review screen and aggregate reporting: complete

Details: `PARTNER_CONTENT_WORKFLOW.md` sections 6–8.

**Partner dashboard** (`/account/partner`, inside the account shell): tabs for overview, courses, earnings & payouts, reports and organization, shown by role (mirrors `partner_access.CAPABILITIES`).
- Only real records are shown, with plain empty states and no example figures.
- The account menu shows "Learning partner" only to members.

**Partner course editor** (`/account/partner/<pid>/courses/<id>`).
- It reuses the Studio `CurriculumEditor`, `LearningMaterialsSection` and `MediaPicker` through the new `LearningEditorApiContext`. Studio is the default, so Studio behaviour is unchanged; the C5, C6 and C7 browser scripts were re-run and pass.
- The shared form mappers and constants moved to `utils/learningProgramForm.js` and `constants/learningEditor.js`.
- The editor has no commercial, publishing, instructor or certificate controls.
- Submit and withdraw are available, along with requested-changes notes and the review history.

**Studio review screen** (`/admin/partner-reviews`, Learning → Partner course reviews, `learning.manage`): queue with filters; detail with the checklist; explicit "Approve this version" (with confirmation) and "Request changes" (notes required); history with content-version tags.

**Aggregate reporting API.**
- New routes `GET /api/v1/partner/partners/<pid>/overview|reports|organization`.
- Reports contain counts and sums only. Rates are integer percentages, withheld below 5 learners.
- Money appears only for finance roles and is kept per currency.
- No learner identities appear (tested).
- Staff names are replaced with "WSF" in the partner-facing review history.

**D3b checkpoint results (actual):**

| Check | Result |
|---|---|
| `tests/test_partner_reports_d3b.py` | 3 / 3 passed |
| `tests/test_partner_content_d3a.py` (rerun after the history change) | 23 / 23 passed |
| Frontend `node:test` | 382 / 382 (378 + 4 D3b; one source-inspection assertion re-pointed to the moved mapper, same assertion) |
| Lint | 65 warnings, 0 errors (baseline unchanged) |
| Build | succeeded |
| Browser `e2e_d3.js` (fresh fixture DB, `seed_d3.py`) | 19 / 19: membership redirect, menu item, overview, five tabs, course list, editor without commercial controls, reused curriculum editor, details save, own-org media picker, submit locks editing, reports with withheld small-cohort rate, zero balances with empty states, organization, Studio queue, checklist, approval, partner sees "Approved by WSF" without staff names, no page errors |
| Studio editor regression (browser `e2e_c5`, `e2e_c6`, `e2e_c7`) | 38/38, 28/28, 20/20 |

**Migrations:** none in D3b.

**Security review (D3b):**
- Every new route goes through `require_partner` with the capability for the data it returns. Finance figures are gated by the finance roles server-side, not just hidden in the UI.
- Team emails go to owners only.
- Draft agreements are never shown to partners.
- No customer or learner personal data is returned.
- The partner UI never sends commercial keys (unit-tested), and the server refuses them anyway.

### D3c Partner editor gaps closed: complete

Full description: `PARTNER_CONTENT_WORKFLOW.md`, sections 2, 3 and 8.

- **D3C.1 Final assessment.** The partner editor reuses Studio's
  `FinalAssessmentSection`, which is now extracted and exported, with the
  same client and server limits. A partner JSON import keeps the final
  assessment. Certificates and `completionRulesApplyTo` are refused (422
  `field_not_allowed`). No partner route reads attempts, submissions or
  enrolments.
- **D3C.2 Completion rules.** The partner editor reuses Studio's
  `CompletionRulesSection` in partner mode, with no apply-to choice. Rules
  apply to new learners only, so completed learners, unfinished learners'
  rules and certificates are untouched. Imported completion rules are
  carried over and validated, never silently dropped.
- **D3C.3 Files.**
  - New partner routes: `PATCH|DELETE /media/<id>` and
    `PATCH|DELETE /programs/<id>/materials/<mid>`.
  - Deletion is refused while the file is referenced. Another
    organization's or WSF's file returns 404.
  - Rename changes the title or alt text and caption only, so ids,
    stored files and placements are kept.
  - **Fixed:** partner media payloads exposed `file_path` and
    `stored_filename` (since D3a). They are now stripped.
  - There is no Media Library administration for partners.
- **D3C.4 Reopened published courses.** Learner endpoints required
  `status == "published"`, so a course unpublished for revision locked out
  existing learners. The fix is `in_partner_revision()`,
  `open_to_enrolled()` and `continuing_learner()` in
  `learning_access.py`, used by:
  - the public detail page (404 to everyone else; `underRevision` flag and
    `noindex`);
  - curriculum access state, lesson progress and My Learning
    (`program_available`);
  - pending assessments, material downloads (no public files while under
    revision) and the knowledge check.
  - New enrolment, the catalogue and previews are unchanged
    (published only).
  - Archived and WSF-owned unpublished courses keep the old rule.
  - **Trade-off:** existing learners see working edits while a course is
    reopened. This is recorded as owner decision O28.
- **D3C.5 Approval hash** now also covers:
  - completion rules and the cover image;
  - each lesson's preview flag, transcript, captions, thumbnail and video
    provider;
  - materials (id, title, stored file, size, format).

  It already covered details, overview, curriculum, blocks, quizzes, module
  and final assessments with settings, and sequential unlocking. Tests prove
  that each of eight change types invalidates an approval.

**D3c checkpoint results (actual):**

| Check | Result |
|---|---|
| New `tests/test_partner_content_d3c.py` (two fictional partners) | 17 / 17 |
| Affected backend files (31 files: every `test_learning_*`, `test_partner_*`, `test_course_purchases`, `test_media*`) | 444 passed, 0 failed |
| Frontend `node:test` | 383 / 383 (382 + 1 D3c) |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Browser: partner editor D3c (`e2e_d3c.js` + `seed_d3c.py`) | 14 / 14 |
| Browser: partner D3 regression (`e2e_d3.js`) | 19 / 19 |
| Browser: Studio editor regression (`e2e_c5/c6/c7.js`) | 38 / 38, 28 / 28, 20 / 20 |

The full backend suite was not re-run for D3c (it runs in D7).

**Migrations:** none in D3c. The head is still `d3a0e2f4b6c8`.

**Owner decision raised (O28, register above):** while WSF has reopened a published
partner course for revisions, its existing learners keep access and see the
working copy before re-approval. Alternatives are full draft/live
versioning, or locking those learners out. The current behaviour is the
interim default; please confirm.

**Limitation:** the approval hash formula changed. No production approvals
exist, because Batch D isn't deployed.

### D4 Course bundles: complete

Full description: `COURSE_BUNDLES.md`.

- **D4.1 Model.** A bundle is a Shop Product with destination `bundle`. It
  uses the same `ResourcePayment`/`ResourcePurchase` pipeline as a course,
  with no second checkout. There are new tables for bundles, ordered courses,
  per-currency prices, grants and partial refunds (migration `d4b0c2e4f6a8`).
- **D4.2 Staff editor.** The bundle section sits in the product editor and
  saves to `PUT /products/<slug>/bundle`.
  - Ordered courses, 2 to 20, with no duplicates.
  - KES/USD prices in minor units, converted without floats.
  - Checkout mode, availability window (UTC), access terms and disclosures.
  - Version check, audit log, and a not-on-sale reason.
- **D4.3 Eligibility.** WSF-owned courses with `access_type = product` only.
  Partner courses are refused (`partner_bundle_disabled`, O29). All courses
  must be published for the bundle to be on sale.
- **D4.4 Snapshot and grants.** The snapshot is taken at checkout start and
  grants are created from it at verification, exactly once. Grants are
  append-only. A bundle changed mid-checkout doesn't change what the buyer
  gets. Access sources are independent, so enrolment and progress are never
  overwritten.
- **D4.5 Payment.** The server sets the price. Verification checks the amount,
  currency, email and reference. Consume is locked and idempotent, including
  webhook replay and concurrent consume. Guest checkout, claim and recovery
  are supported. The receipt email lists the courses.
- **D4.6 Ownership and refunds.**
  - Owned courses need explicit confirmation, with no proration (O31). All
    owned, or this bundle owned: refused.
  - A full refund ends only that purchase's grants. Another purchase, another
    bundle or Lifetime keeps a course open.
  - Partial refunds are an append-only, idempotent ledger note that never
    reaches the amount paid. Access is unchanged (O30).
- **D4.7 UI.**
  - Shop card and product page show the bundle prices, courses, owned badges,
    terms, disclosures and the "not a path or certificate" note.
  - Overlap confirmation; guest form `/checkout/bundles/:slug`.
  - Confirmation page ("Your courses are ready" / courses included).
  - Account purchases list the courses; the activation page handles bundles.
  - Studio digital orders: a *Course bundles* filter, the bundle courses as
    bought, and *Record partial refund*.
- **Activation.** Bundle checkout obeys the existing commerce activation flag
  `bundles`, which is **off on deploy**. While it is off, nothing is listed
  for sale and checkout is refused before Paystack. A payment already started
  still completes. This gate was missing in the first D4 draft and was found
  and fixed before the checkpoint.

**D4 checkpoint results (actual):**

| Check | Result |
|---|---|
| New `tests/test_course_bundles_d4.py` | 15 / 15 |
| Commerce, privacy and learning regression (45 files: purchase, checkout, product, shop, payment, privacy, finance, partner, order, commerce, resource, entitlement, Lifetime, Circle, learning access/enrolment) | 1,576 passed, 2 failed. Both fixed, and the affected files re-run clean (below) |
| Re-run after fixes and the activation gate: `test_account_privacy`, `test_course_purchases`, `test_course_bundles_d4`, and the 9 product/shop/checkout/guest files | 13 + 26 + 323 passed, 0 failed |
| Frontend `node:test` | 386 / 386 (383 + 3 D4) |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Browser `e2e_d4.js` + `seed_d4.py` + `serve_bundle.py` (Paystack stubbed, fictional data) | 16 / 16 |
| Migration round trip `e0a2c4e6f8b0` → `d4b0c2e4f6a8` → down → up | MIGRATION_OK, counts preserved |

**Regression found and fixed:** the Studio digital-orders list returned 500
for course orders. `dict.get(kind, item.type)` evaluates its default
eagerly, and a LearningProgram has no `type`. It was caught by
`test_course_purchases::test_studio_checkout_mode_rules_and_course_orders` and
fixed in `admin_purchases._row`.

**Test change, with its reason:**
`test_account_privacy.py::test_every_foreign_key_to_users_has_a_deletion_decision`
counts user foreign keys. It went from 82 to 83 for
`purchase_partial_refunds.recorded_by_id`, which is registered as SET NULL
(staff reference; the refund record is kept for accounting). This is the
intended tripwire, not a weakened test.

**Migrations:** `d4b0c2e4f6a8_course_bundles` (down-revision
`d3a0e2f4b6c8`) is the new head. It is additive and its downgrade refuses
while bundle data exists. Not run in production.

**Owner decisions raised:** O29 (partner bundle allocation), O30 (partial
refund access policy), O31 (no proration for owned courses).

**Limitations:**
- No proration.
- No partner bundles.
- Partial refunds don't revoke access.
- Discounts on bundles arrive with D5.
- The availability window is entered in UTC.

### D5 Discount codes: complete

Full description: `DISCOUNT_CODES.md`.

- **D5.1 Configuration.**
  - Codes can be percentage (basis points 1–9999) or fixed (per-currency
    minor units).
  - Scope is all WSF resources, courses and bundles, or selected items.
  - Rules: currency limits, dates, total and per-customer limits, minimum
    purchase, first purchase only, specific accounts, and a per-code refund
    policy.
  - Codes are created disabled, and the activation flag `discountCodes` is
    off on deploy.
- **D5.2 Money.**
  - Integer arithmetic only; a percentage is rounded down in minor units.
  - A KES amount is never used for USD.
  - A discount that leaves zero or less is refused, so no zero-amount
    Paystack transaction is ever created. Free-order checkout is
    deliberately not built (see the document).
  - Prices are never rewritten.
- **D5.3 Checkout.**
  - A code field appears in the signed-in course, resource and bundle
    checkouts and in the guest form.
  - The server preview shows the price, discount and amount to pay.
  - Checkout start re-validates the code under the code row lock, writes
    `discount_snapshot` and the reduced `amount_subunits`, and Paystack must
    report exactly that amount.
- **D5.4 Redemptions.** The states are reserved, redeemed, released and
  refunded, with expiry computed on the fly.
  - Locking means 4 concurrent buyers yield exactly 1 use of a last-use code.
  - Failed, abandoned or uninitialized checkouts and expired reservations
    give the use back.
  - A late payment is honoured and flagged.
  - A refund keeps the use unless the code says otherwise (O33).
  - Housekeeping: `flask discounts-release-expired`.
- **D5.5 Guests.** Codes that need identity (first purchase, account list,
  per-customer limit) require a signed-in buyer. No fingerprinting.
- **D5.6 Stacking and partners.**
  - One code per checkout.
  - Partner courses are never discounted (`partnerPromotions` is blocked in
    code, O32).
  - Circle and Lifetime are untouched.
- **D5.7 Studio.** Studio > Shop > Discount codes: create, edit, enable and
  disable, targets, redemptions with states, totals per currency, and a CSV
  without personal data. Viewing needs `finance.view`; changes need
  `finance.manage`.

**D5 checkpoint results (actual):**

| Check | Result |
|---|---|
| New `tests/test_discounts_d5.py` (8 tests: percentage, fixed, currency mismatch, expired, future, disabled, ineligible, minimum, per-user, total, first purchase, guests, accounts, 4-way concurrency, failed / abandoned / init-failed / expired, late payment, duplicate callbacks, refunds and policy, price mismatch, client tampering, snapshot after edit, rename refused, partner block, no-code regression) | 8 / 8 |
| Commerce, privacy and learning regression (46 files) | 1,587 passed, 0 failed (5 shards on isolated PostgreSQL) |
| Frontend `node:test` | 388 / 388 (386 + 2 D5) |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Browser `e2e_d5.js` (Studio creates a code; learner previews, pays KES 4,410.00 for KES 4,900.00; Studio sees the redemption) | 8 / 8; the DB confirms 441000 charged |
| Browser `e2e_d4.js` re-run (bundle panel now has the code field) | 16 / 16 |
| Migration round trip `e0a2c4e6f8b0` → `d5c1e3f5a7b9` → down → up | MIGRATION_OK; drift 17 (pre-existing baseline, none from D5) |

**Test change, with its reason:** the user-foreign-key count went from 83 to
86 (`discount_codes.created_by_id` detach, `discount_code_accounts.user_id`
delete, `discount_redemptions.user_id` detach). Each is registered in
`account_privacy.FK_TREATMENT`.

**Migrations:** `d5c1e3f5a7b9_discount_codes` (down-revision `d4b0c2e4f6a8`)
is the new head. It is additive and its downgrade refuses while redemptions
exist.

**Owner decisions raised:** O32 (partner discounts), O33 (refund restores
use).

### D6b Sponsored learning: complete

Full description: `SPONSORED_LEARNING.md`.

- **D6b.1 Architecture.**
  - The new `program_sponsorships` table links an existing Sponsor campaign to one programme or one learning path.
  - General website sponsorship (placements) is unchanged.
- **D6b.2 Configuration.**
  - Fields: sponsor, target, agreement reference, status (draft, active, ended, withdrawn), dates, approved logo, acknowledgement, disclosure, internal terms summary and access arrangement, an optional linked discount code, and the reporting permission.
  - No amounts or obligations are stored.
- **D6b.3 Models.** Full access, subsidised access, content development, campaign, professional development.
  - Full access is refused on a paid course.
  - Subsidised access only through a linked D5 code, restricted to the sponsored courses. It works only while the sponsorship is live and `sponsoredDiscounts` is on.
  - Prices, Circle and Lifetime eligibility, certificates and payouts are never touched, and no ledger entry is made.
- **D6b.4 Presentation.**
  - Shown only while live: active, in its dates, Sponsor campaign active.
  - Appears on the programme page, the listing card and the path page.
  - The wording must fit the arrangement; only the approved texts are shown, with `rel="sponsored"` on the sponsor link.
- **D6b.5 Independence.** Sponsors get no login, role, publishing, editorial, assessment, certificate or learner-data rights.
- **D6b.6 Reporting.**
  - Aggregate counts per programme and in total for the sponsorship period: enrolled, completed, in progress, active, completion rate and code uses.
  - Counts from 1 to 4 are withheld, and there are no learner rows.
  - There are no prices or other transactions.
  - The report stays available after the end.
- **D6b.7 Expiry.**
  - Hidden after the end date.
  - The linked code is refused for new checkouts.
  - Records, reports, purchases, enrolments and completions are kept, and the course stays published.
  - An activated sponsorship, its Sponsor and its learning path can't be deleted.
- **Studio.** `/admin/sponsorships` (Partnerships). Linking a code also needs `finance.manage`.

**D6b checkpoint results (actual):**

| Check | Result |
|---|---|
| New `tests/test_sponsorships_d6b.py` (10 tests: draft hidden and activation requirements, wording fit, scheduled, paused sponsor and expired hidden, price, access, Circle and certificate unchanged, full access refused on paid course, frozen and ended records kept, sponsor and path deletion blocked, logo media isolation, linked code only while live, flag and finance permission, other courses refused, purchase preserved after end, staff-only permissions and no roles granted, aggregate report with small-group withholding and history after end) | 10 / 10 |
| D6b + privacy + D5 + D6a + sponsor / path / media suites | 83 passed |
| Learning, course, checkout, partner, bundle, discount, media, affiliate, purchase, payment and privacy regression (50 files) | 942 passed, 0 failed (4 shards, 50 commerce, learning, sponsor, discount, privacy and checkout test files; run against the D6b code before the D7 changes). The legal-audit and compliance tests were run separately with the D7 inventory additions: 38 passed |
| Frontend `node:test` | 403 / 403 (398 + 5 sponsorship form) |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Migration round trip `e0a2c4e6f8b0` → `d6b3d5f7a9c1` → down → up | MIGRATION_OK; drift 17 (pre-existing baseline, none from D6b) |

**Test change, with its reason:** the user-foreign-key count went from 93 to 95 (`program_sponsorships.created_by_id` and `activated_by_id`, both detached). Each is registered in `account_privacy.FK_TREATMENT`.

**Migrations:** `d6b3d5f7a9c1_program_sponsorships` (down-revision `d6a2c4e6f8b0`) is the new head. It is additive, and its downgrade refuses while non-draft sponsorships exist.

**Owner decisions raised:** O36 (display after the end), O37 (sponsored places). O12a (each sponsor's terms) stays open.

**Limitations:**
- No seat or scholarship management beyond the discount code's limits.
- A path sponsorship is shown on the path page only.
- The report counts by enrolment date and doesn't separate sponsored learners.
- No browser fixture for D6b.

### D6a Affiliates: complete

Full description: `AFFILIATES.md`.

- **D6a.1 Onboarding.**
  - Affiliates apply (or staff create one for an existing account) and go through applied, approved, suspended, terminated or rejected.
  - Approval grants no partner, Studio or staff rights.
  - Suspension, termination and rejection need a reason.
  - Termination ends the agreement and retires the codes.
- **D6a.2 Agreements.**
  - Agreements are versioned and cover: percentage (bps) or fixed per-currency amount, the amount-paid basis, currencies, scope or targets, partner-course eligibility, attribution and holding days, minimum payout, payout terms and a signed-document reference.
  - Nothing has a default: activation refuses incomplete terms and needs `finance.approve`.
  - Recurring commission is constrained to false.
  - Active agreements are frozen, so a change means a new version.
- **D6a.3 Codes and links.**
  - Codes are random or staff-chosen, contain no personal data, and refuse 7+ digit runs.
  - Links are internal only, so there is no open redirect.
  - The referral payload can't carry a price or a commission.
- **D6a.4 Attribution** (O34, O35).
  - A typed checkout code beats any link, and the most recent link beats older ones.
  - Without consent a link lives in page memory only; it persists only with Marketing consent.
  - Visit counts are aggregate per code and day, and only with Analytics consent.
  - No fingerprinting.
- **D6a.5 Conversions.**
  - A conversion is created only from a verified payment, inside the existing pipeline, and only once per payment.
  - Each conversion keeps the agreement id, version and terms snapshot; a DB trigger freezes its financial fields.
  - Integer arithmetic only, rounded down.
  - Commission is capped at the bearer's revenue and flagged when capped.
  - Partner courses need both agreements to allow it, and partner + WSF + commission = charged still holds.
- **D6a.6 Ledger.**
  - Each change posts a `commission_allocation` or the new `commission_reversal` entry, with its own idempotency key and `affiliate_conversion_id`.
  - Refunds (full, partial, bundle partial, partner sale) and chargebacks re-derive the commission pro rata.
- **D6a.7 Review.**
  - Signals (affiliate not active, possible self-referral, repeat buyer, high volume) only hold a conversion.
  - Staff hold, clear or reject, with a note.
  - Rejection is final.
  - Exact self-referral is refused at checkout.
- **D6a.8 Dashboard** (`/account/affiliate`).
  - Shows the affiliate's own aggregate data: agreement summary, disclosure, link generator, codes, visits, conversions without buyer data or payment references, balances, payouts and statements (CSV).
- **D6a.9 Payouts.**
  - The D1c manual process, with per-currency balances, minimum, holding period, approval, reservation and a completion reference.
  - Also needs `affiliatePayouts`, an approved affiliate and `payout_eligible`, which only finance can set.
  - No transfer is ever made.
- **D6a.10 Disclosures.** Staff write the text; it appears in the referral notice and the dashboard. No automatic price or commission claims.
- **Studio.** `/admin/affiliates` covers the list, create, detail, agreements, codes, conversion review, report and disclosure. Studio Finance ledger, payouts and statements accept affiliates as a party.

**D6a checkpoint results (actual):**

| Check | Result |
|---|---|
| New `tests/test_affiliates_d6a.py` (18 tests: approval rights, no default terms, activation by finance, price never changed by a referral, failed payment, duplicate callbacks, invalid, expired, ineligible and disabled codes, link period, expired agreement and suspended affiliate, self-referral, full and partial refunds, partner-course commission and cap, cap arithmetic over every split, currencies, later agreement version, repeat buyer held, chargeback held and restored, dashboard isolation, link generator, aggregate visits, payout gating, minimum and reservation) | 18 / 18 |
| Commerce and privacy regression (30 files: checkout, payments, purchases, ledger, payouts, finance, partners, discounts, bundles, refunds, resources, privacy, affiliates) | 702 passed, 0 failed (3 shards on isolated PostgreSQL) |
| Frontend `node:test` | 398 / 398 (388 + 6 referral + 4 affiliate form) |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Migration round trip `e0a2c4e6f8b0` → `d6a2c4e6f8b0` → down → up | MIGRATION_OK; drift 17 (pre-existing baseline, none from D6a) |

**Test changes, with their reasons:**
- The user-foreign-key count went from 86 to 93 (`affiliates.user_id` retained and detached; six staff-actor columns detached). Each is registered in `account_privacy.FK_TREATMENT`.
- `consentScope.test.js` now lists `utils/referral.js` (Marketing persistence) and `components/referral/ReferralNotice.jsx` (Analytics visit count) as consent readers. Checkout itself still never reads consent; that test is unchanged and passes.

**Migrations:** `d6a2c4e6f8b0_affiliates` (down-revision `d5c1e3f5a7b9`) is the new head. It is additive, and its downgrade refuses while conversions or affiliate ledger entries exist.

**Owner decisions raised:** O34 (referral storage and consent), O35 (multiple referrals and review signals). O12 (rates, period, bearer) stays open.

**Limitations:**
- A rejected partner-borne commission doesn't rewrite the partner sale's split; staff post a manual adjustment.
- The affiliate display name is kept after account deletion.
- There is one commission basis (amount paid).
- The browser fixture was not extended for D6a; the UI is covered by the build, node tests and API tests.

**Correction after the D6a push (`75bfa38`):**
- That commit failed two tests in `tests/test_legal_audit.py`, which the 30-file regression subset did not include:
  - the new `wsf_referral` key was missing from the technology inventory;
  - the account-deletion retain count was still 5.
- Fixed in `366102f`: both D6a browser technologies are listed with activation and withdrawal, and the retain count is now 6.
- The final D7 run uses the full backend suite, not a subset, so this kind of gap is caught.

### D7 Final verification, reporting and reconciliation: complete

Full description: `COMMERCE_REPORTING.md`.

- **D7.1 Navigation.**
  - Studio > Revenue holds Partnerships, Learning partners, Affiliates, Finance, Sponsors, Programme sponsorships and Advertising.
  - Discount codes are under Shop; Partner course reviews are under Learning; bundles are edited on their product.
  - Every item is gated by the same permission as its backend.
  - Finance now opens on **Report**, followed by **Reconciliation**, Sales, Ledger, Payouts, Statements and Activation.
- **D7.2 Platform commerce report.**
  - `GET /api/v1/admin/finance/report` (`finance.view`).
  - Reported per currency (never mixed): verified sales by kind (resources, WSF courses, partner courses, bundles), discounts, refunds, chargebacks, net sales, known provider fees, partner earnings, affiliate commissions, WSF retained before unreconciled fees, outstanding obligations, payouts in progress and completed payouts.
  - Gross is kept separate from WSF's share. Partner and affiliate amounts are labelled liabilities.
  - Unpaid, pending and failed orders are excluded.
  - A pending or approved payout is never shown as paid.
  - Sponsorship metrics stay in each sponsorship's aggregate report.
- **D7.3 Reconciliation.**
  - `GET /api/v1/admin/finance/reconciliation` (`finance.view`) runs 11 read-only checks.
  - A test proves that it writes nothing.
  - Repairs go only through the existing audited, idempotent actions.
- **D7.4 Security.**
  - `test_commerce_security_d7.py` sweeps every method of every Batch D staff, partner and affiliate route, taken from the live URL map.
  - It found and fixed one defect: a bare POST to the partner review route raised a 500 and now returns 404.
- **D7.5 Privacy.**
  - The legal inventory and the processing register list every Batch D record, with no invented retention period (O26).
  - The account export adds partner memberships, discount uses and the affiliate record (no buyer or staff data).
  - Deletion behaviour is unchanged and fully registered (95 user foreign keys).
- **D7.6 Migrations.**
  - The D1a, D1b, D1c and D3a downgrades now **refuse** while financial or audit history exists, as D4 onwards already did.
  - Proven on an isolated database: a fictional ledger row blocked the downgrade, and PostgreSQL rolled the whole downgrade back.
- **D7.7 Activation.**
  - A fresh deployment has every flag off; this is tested.
  - `partnerBundles` and `partnerPromotions` stay blocked in code.
- **D7.8 UX and accessibility.**
  - Report tables have captions and row headers. Liabilities are labelled in text, not only by colour.
  - Errors use `role="alert"`, and the reconciliation result is `aria-live`.
  - No horizontal scroll at 390 px.

## Dear Sis, editorial series and Life Beyond Work topics

Not deployed; no content published. Full audit, changes, manual CMS steps and deployment checklist: `docs/DEAR_SIS_EDITORIAL_SERIES.md`. Briefs: `docs/editorial/DEAR_SIS_CONTENT_BRIEFS.md`.

- **Reused, no migration:** Series, Topics, Media library, article workflow, Homepage Builder `series_feature`, CMS navigation.
- **Fixed:** portrait (4:5) images were cropped to 3:2 in article bodies; scheduled articles skipped the publish checks; empty published series were indexed and listed in the sitemap; editor previews kept the article's robots value; the homepage Series section ignored its subheading.
- **Added:**
  - archive pagination, topic filters and related coverage;
  - poster-aware cards;
  - homepage Series eyebrow, background, link label and featured picks, with server first-paint parity;
  - poster placeholders that block publication;
  - `flask dear-sis-drafts` (dry run by default; reuses existing topics; creates the series, new topics and three articles as drafts only).
- **Tests:**
  - backend `test_dear_sis_series.py` 19/19;
  - backend regression 867 passed with 2 change-caused failures, fixed and re-run 147/147;
  - frontend 564/564; oxlint 0 errors; build OK;
  - browser 33/33 at desktop and mobile on a local fixture with generated test posters;
  - full backend suite on `621f00f`: 4,877 passed, 1 failed (`test_opportunities.py::test_event_create_with_speakers_and_sponsors`: pre-existing, its fixed event date 14 Dec 2026 has passed; fails identically on `305e716`);
  - screenshot run 38/38 with posters chosen through the Studio editor; screenshots in `docs/screenshots/dear-sis/`.
- **"Start here" poster fix (1 Jan 2027):** the series page's featured story used the horizontal card's square `object-cover` thumbnail, cropping 4:5 posters. The horizontal card now honours `posterAware` through the existing `isPortraitMedia` rule (4:5, `object-contain`); landscape or dimension-less images keep the square crop, and other horizontal cards are unchanged. Tests: frontend 567/567 (3 new), backend `test_dear_sis_series.py` 22/22 (3 new media-workflow tests), full backend suite 4,880 passed, 1 failed (the same pre-existing date-dependent test), browser 48/48 with new close-ups.
- **Before deployment:** run the read-only VPS check in `docs/DEAR_SIS_EDITORIAL_SERIES.md` section 7; it finds the checkout from the running service rather than assuming `/var/www/womenshapingfutures`. The live frontend bundles already match `305e716` byte for byte; the backend revision is still unverified.
- **Review PRs (drafts):** celestyne-dev/WSF#1 (Phase 5.1 into `main`), celestyne-dev/WSF#2 (Dear Sis, stacked on #1).

## AdSense Phase 5.1: Google consent message (CMP) integration audit (Dec 2026)

Full report: `docs/ADSENSE_PHASE51_CMP_AUDIT.md`. Baseline `305e716`, not deployed, advertising off, no migration or dependency change.

- **Production CSP is report-only** (no nginx CSP), so it blocked nothing. The reported `fonts.googleapis.com`, external font and `lh3.googleusercontent.com` violations are Google's message loading its fonts and uploaded logo; WSF self-hosts its fonts.
- **Why Google's UI was not seen** cannot be settled without Google's live service. Nothing in WSF hides, removes or covers it. The read-only browser and VPS diagnostics are in report section 8.
- **Fixed:**
  - WSF's banner waits while Google's European dialog is on screen (IAB TCF `cmpuishown`), then returns.
  - "Google advertising choices" closes WSF's dialog before opening Google's; focus previously landed behind Google's dialog.
  - The message hosts (`fonts.googleapis.com`, `fonts.gstatic.com`, `lh3.googleusercontent.com`) are added to the CSP only while the message is on, and only on documents where it may load.
  - Studio, `/api` and secret-bearing pages keep the strict policy, and the tag never loads for a visit that began there.
- **Tests:** frontend 556/556; oxlint 0 errors; build OK; backend 837 passed in parallel shards plus 5 parallel-run lock errors, whose files re-ran alone 144/144; browser `p51_e2e` 23/23 (simulated Google; the old code fails 3 of them); `p5_e2e` 63/63.

## AdSense Phase 5: global consent, US privacy opt-outs, advertising privacy hardening (Dec 2026)

Full report: `docs/ADSENSE_PHASE5_REPORT.md` (sources, audit table, US privacy design, consent experience, Studio wording, legal sections ready to paste, files, tests, limitations, rollback).

- **Root causes / gaps:**
  - WSF never read Google's IAB GPP signals, so a US opt-out made through Google's "Do Not Sell or Share" link did not change WSF's Consent Mode `granted` or `requestNonPersonalizedAds=0`.
  - `gdprApplies === false` acted as permission once Marketing was on.
  - Refusing Marketing, or sending GPC, still produced non-personalised ads.
  - Live units could render with Google's certified CMP off.
  - Studio wording was outdated ("no visible effect", "test ads").
  - AdSense was missing from the legal inventory.
- **Preserved:**
  - Google's one Privacy & messaging tag (it already serves both published messages) and Google's own US link (no `overrideDnsLink`).
  - TCF handling, WSF's consent store, GPC for trackers, the server eligibility rule, CSP, sensitive routes, `/ads.txt`, the publisher ID, and every commerce rule.
- **Changes:**
  - A read-only GPP reader (`usPrivacyFromGpp`, CMP API 1.1). It handles US National v1/v2/v3, Florida and state sections; deprecated `uspv1` is ignored.
  - `adConsentGate` withholds advertising on any opt-out, refusal, GPC or unknown signal.
  - Live units need the CMP (`cmp_required`).
  - Any non-positive consent answer halts requests for the page view.
  - A "US state privacy choices" note in Privacy choices.
  - Studio wording and the legal inventory updated.
  - WSF never asks for non-personalised or restricted ads.
- **Tests:**
  - frontend 528/528 (514 at the baseline plus 14 new); oxlint exit 0 (65 warnings, none in changed files); production build OK;
  - backend: 31 files (advertising, ad eligibility, Phase 4, ad consent, legal audit, consent records, security headers, first paint, SPA shell, tracking, plus checkout, guest checkout, Circle checkout, USD-only pricing, currency defaults and Circle learning access): **827 passed, 0 failed, 0 skipped** (10 warnings, pre-existing). The full suite was not re-run: only frontend code and the legal inventory text changed;
  - browser 55/55 on the local fixture (simulated TCF and GPP CMP, local `adsbygoogle` stub, no request left the machine), desktop and 390 px.
- **Not verified here:** Google's live tag and help pages are unreachable from the development environment. The report's section 9 lists the checks to run with the CMP on and advertising off before activation (including whether `__gpp` exists for non-US visitors; if not, no ads outside Europe, by design).
- **Follow-up (owner approved the stricter model; report section 11):**
  - **Global eligibility.** Visitors outside Europe and the US were blocked if Google's tag offers them no GPP API. WSF now also reads Google's documented initial US status (`googlefc.usstatesoptout`, mapped by key against Google's runtime enum). Google's `DOES_NOT_APPLY` replaces only a GPP API that never appeared. Any opt-out from either signal wins; disagreement, absence or errors mean no ads. No browser language, time zone or location guessing. If Google offers neither signal, behaviour is unchanged (conservative); production verification is step 3 of the guide.
  - **Emergency shutdown for open pages.** `GET /api/v1/ads/status` returns `{active}`: the same for everyone, no credentials, `no-store`, 30 per minute. `utils/adStatus.js` re-checks every 60 s only while an ad is on screen and the tab is visible, and at once when a tab returns or the browser comes back online. Failures count as off. New units need a fresh "on" (under 75 s); "off" removes units and pauses Google's queue for the page view. Latency: visible tab up to about 60 s (measured 58.5 s); background tab on return (measured 107 ms). Served impressions cannot be reversed.
  - **Production verification guide** (`docs/ADSENSE_PRODUCTION_VERIFICATION.md`), including Google's preview parameters, used with advertising off in disposable private windows.
  - **Tests:** frontend 553/553 (528 plus 25 new); oxlint exit 0 (65 pre-existing warnings); build OK; backend targeted 833/833 (827 plus 6 new, `test_ad_status.py`); browser `p5_e2e` 63/63, new `p5_status_e2e` 23/23, Phase 4 navigation and emergency suite 33/33 with the consent message stubbed on. No migration, no dependency.

## AdSense Phase 4: responsive ad units and placements (Dec 2026)

Full report: `docs/ADSENSE_PHASE4_REPORT.md` (summary, placement specification, files, security and privacy, performance, tests, limitations, deployment and rollback, AdSense unit creation).

- **Builds on Phase 3, no duplication.** The server eligibility answer and the consent gate still decide *whether*. `utils/adsense.js` decides *how*:
  - test mode → a simulated unit (no Google request; visible to Studio staff only on the real site);
  - live mode → Google's ad code (one async loader per page, one push per fresh `<ins>`, no retry or refresh, `pauseAdRequests` on emergency, switch-off or consent withdrawal).
- **Placements** (`utils/adPlacement.js`, ArticlePage only):
  - in-article 1 after the 3rd substantive paragraph;
  - in-article 2 for long-form (1,500+ words) near the end, before the sources;
  - desktop sidebar (1280px+) in its own grid row, never sticky;
  - listing inactive;
  - no auto, anchor, vignette, sticky or full-screen formats.
- **CSP.** Google supports only a strict policy for AdSense. It applies only in live mode on ad-capable documents: nonce + `'strict-dynamic'`, with `https:` for frames, images and connections. Test mode, off and emergency keep the Phase 3 policy byte for byte. Script nonces are added only under the strict policy, and JSON data blocks are never rewritten.
- **Public settings:**
  - live mode adds `publisherId` and the three active unit IDs;
  - test mode still sends only `{active, testMode}`;
  - off sends nothing.
- **Layout fix found by screenshot review:** the sticky contents column could slide over the sidebar unit. The aside now has a wrapper that bounds it to grid row 1, mirrored in the server first paint. A browser test now scrolls the whole page and checks for overlap at every 300px.
- **Tests:**
  - backend `test_adsense_phase4.py` 22 passed; affected suites 195 passed; full suite at the deploy target `dcad20e` **4,845 passed, 1 failed** of 4,846 collected (the earlier `98c2cf1` figure of 4,846 passed was a miscount: also 4,845 + 1); browser navigation + emergency 33/33 (emergency switch is not instantaneous for open tabs: an idle tab may keep its current advertising state until a new eligibility check occurs; the ~60-second answer cache is not a guaranteed shutdown deadline. Reliable emergency shutdown for open tabs is recorded as a separate improvement required before live advertising activation: see the Phase 4 report, sections 7 and 8): `test_opportunities.py::test_event_create_with_speakers_and_sponsors`, which fails identically at the deployed Phase 3 commit `09e74f7` (its fixed event date, 14 December 2026, is now in the past and the listing shows upcoming events only; a pre-existing date-dependent test, not touched by Phase 4 and left unchanged);
  - frontend 511/511; oxlint clean; build OK;
  - browser 87/87 at 360, 390, 768, 1024, 1440 and 1920.
- **Restrictions kept:** no deployment, no live advertising, no CMP activation, no publisher ID or ads.txt change, no pricing, payment, commercial-switch, entitlement or legal change, Think Positive Always and Reflect on God's Word untouched.

## AdSense Phase 3: advertising eligibility and member protection (Dec 2026)

**Status:** complete and tested on the development branch; **not deployed**; awaiting owner approval. No migration, no dependency, no setting written. No ad script, no ad unit, no Google request. The publisher ID, `/ads.txt` (the module serving it is unchanged), Google CMP configuration, CSP, prices, Paystack, guest checkout and commercial switches are untouched. Think Positive Always and Reflect on God's Word are untouched.

**Production baseline:** Phase 2 deployed at `bed1ec824988be7748d57fb54e69c2b487f1d5b6` (owner report). Advertising and the consent message are off; test mode is on; Google review in progress.

### What it does

- **One server-authoritative rule:** `backend/app/services/ad_eligibility.py`. `decide(kind, slug, user)` returns `{eligible, reason}`. Any exception, or anything unknown, means no advertising.
- **Endpoint:** `GET /api/v1/ads/eligibility?kind=&slug=`, in `backend/app/api/v1/ads.py`.
  - Headers: `Cache-Control: private, no-store` and `Vary: Authorization`. Rate limit: 120 per minute.
  - The body is `{eligible, reason, consentRequired, testMode}` only.
  - A bearer token that cannot be verified (expired, revoked, malformed) answers 401 `viewer_unresolved`. It is never treated as anonymous. The browser's existing silent refresh then retries once.
- **Public flag:** public settings carry `advertising: {active: true, testMode}` **only while advertising is switched on** (publisher ID saved, switch on, emergency switch off). While it is off nothing changes in the public payload, and the browser makes no eligibility request at all.
- **Order of checks:**
  1. Site switches: `no_publisher`, `emergency_off`, `advertising_off`.
  2. Page kind: `page_excluded` / `placement_inactive`.
  3. Content: `not_found`, `not_published`, `sponsored`, `not_indexed`, `unreviewed_ai`, `not_substantial`.
  4. Viewer: `ad_free_member`, `purchased_content`.
  5. Consent, decided in the browser.
- **Page kinds:** only `article` is active. `person` (historical profiles), `topic` and `career_guide` are registered but inactive. Every other page has no kind, so it can never be eligible; there is no route list to keep in sync.
- **Editorial substance (all required; word count alone is never enough):**
  - a title and a standfirst or excerpt;
  - at least 400 reading words;
  - at least 4 real paragraphs of 25+ words;
  - at least 60% of the reading text in paragraphs, so a long list, a single wall of text or a gallery of embeds does not qualify.
- **Further article requirements:** published with a publish date not in the future, not sponsored (neither the flag nor a Sponsor record), not `noindex`, and no AI involvement without human review.
- **Viewer rules:** reuse `circle.has_circle_access`, `resource_access.has_resource_purchase` and `course_purchases.has_course_purchase`. No membership logic is duplicated, and access rules are unchanged.
- **Browser side:**
  - `frontend/src/utils/adEligibility.js` holds the pure logic: location safety, consent gate, decision resolution, per-viewer cache with dedupe, TTL and epoch, and tab sync.
  - `api/ads.js` and `hooks/useAdEligibility.js` connect it to the app.
  - `components/ads/AdPlacement.jsx` renders the placement: an eligible placement is a **hidden, empty marker** (`data-wsf-ad-slot`) only.
  - `components/ads/AdSessionSync.jsx`, mounted in PublicLayout, tells other tabs about sign-in and sign-out.
  - The placement is mounted only on `ArticlePage`, after the article body.

### Decision matrix (eligible public article, advertising on, consent decided)

| Viewer | Result | Reason |
|---|---|---|
| Anonymous | ads | eligible |
| Free registered account | ads | eligible |
| Circle monthly, yearly or lifetime, active | **ad-free** | `ad_free_member` |
| Active member with cancel-at-period-end, before the end | **ad-free** | `ad_free_member` |
| Expired, cancelled, revoked, past-due or pending membership; period ended; start in the future | ads | eligible |
| Book or course purchaser without membership | ads on articles; **ad-free on their purchased book or course** (those pages are excluded outright, and `purchased_content` applies with or without membership) | eligible / `page_excluded` |
| Token present but unverifiable | none (401, then silent refresh) | `viewer_unresolved` |
| Session still restoring, sign-in or sign-out settling, answer in flight | none | `session_pending` / `loading` |
| Anonymous tab after another tab signed in | none until the tab has its own session | `viewer_unresolved` |
| Network or server failure, malformed answer | none | `network_error` / `error` |

| Consent (browser) | Result |
|---|---|
| No cookie-consent decision yet | none (`consent_pending`) |
| Accept all | ads, personalised |
| Reject all | ads, non-personalised |
| Global Privacy Control | ads, never personalised |
| Google consent message switched on but not loaded yet, or blocked | none (`cmp_pending` / `cmp_failed`) |
| Google consent message, TCF region | Google decides personalisation (WSF sends denial under GPC) |

**Excluded pages:** these carry no `kind`, and the browser also refuses their URLs.
- Studio, login, registration and password reset.
- Account and member dashboards.
- Checkout, payment, confirmation and purchase access.
- Books, downloads, courses, lessons and assessments.
- Circle.
- Legal and contact pages.
- Story submissions and nominations.
- Sponsored, draft, unpublished and archived content.
- Errors and 404 pages.
- Any URL carrying a token (`token`, `reference`, `trxref`, `access`, `code`, `key`, `signature`, `email`, `order`, or a fragment holding a secret).

### CMS: per-article "No advertising on this story" control (owner-approved, implemented)

- **What editors see:** a checkbox "No advertising on this story" in the article editor's Publishing panel, below Sponsored content. It is off by default.
  - Help text: "Advertising never appears on this story, whatever the site-wide setting. Sponsored stories are already excluded."
- **Who can change it:** users with `articles.manage` or `articles.publish` (editors and admins).
  - An author (`articles.edit_own`) sees the box disabled, with "Only an editor who can publish can change this."
  - If an author's request tries to change it anyway, the server answers 403 (`adsExcluded` field error) and changes nothing.
  - An author can still save their story, and the editor's choice is kept. A request that leaves the field out keeps the stored value.
- **Audit:** every change is written as `article.ads_exclusion` with `{"adsExcluded": {"from": …, "to": …}}`, alongside the usual `article.update`. Saving without changing it writes no exclusion entry. Article revisions are unchanged.
- **Eligibility:** `ad_eligibility.article_ad_eligibility` answers `editor_excluded` right after the sponsored check, so the story gets no marker, for every viewer.
- **Privacy:** the flag never leaves Studio. It is removed from the public article API, lists and first-paint HTML (tested).
- **Strict input:** only JSON `true` or `false` is accepted; `"yes"`, `1` and similar are rejected with 400.
- **Migration `e2a4c6e8f0b1_article_ads_excluded`** (down revision `d6b3d5f7a9c1`, the single new head):
  - adds `articles.ads_excluded BOOLEAN NOT NULL DEFAULT false`;
  - existing rows read false, so no story changes behaviour and no data is rewritten;
  - downgrade drops the column only.
  - Checked on a scratch database: upgrade, downgrade with rows kept, and re-upgrade.
- **Other ways to exclude a story still work:** marking it Sponsored, robots `noindex`, or unpublishing it.

### Security and privacy

- **No private data in shared responses:**
  - The eligibility answer is `private, no-store`, varies by `Authorization`, and carries no plan, tier, subscription, purchase or e-mail.
  - Public settings and public article responses are identical for members and anonymous visitors (tested).
- **Membership is never read from storage or inferred from the route.** The cache key is the viewer's account ID, held in memory only.
- **Existing controls unchanged:** cookie consent, GPC and the Google CMP code paths. The only CMP change is a load-failure flag that keeps advertising off.
- **CSP:** unchanged, with no ad origin even with advertising switched on (tested).
- **Unchanged:** authentication and authorisation, and protected resource and course access (a purchaser still opens their book).
- **SEO and first paint:** unchanged. The marker is client-only, hidden and zero-height, and is absent from the server first paint.
- **No writes:** the eligibility check writes nothing; no audit rows (tested).

### Tests (fictional data, simulated integrations)

- Backend `tests/test_ad_eligibility.py`: 60 tests. They cover:
  - site switches and the emergency switch;
  - every viewer type and membership status;
  - activation, upgrade and expiry on the next request;
  - unverifiable, revoked and expired tokens;
  - book purchase with an expired membership (still opens the book);
  - course purchase;
  - every unpublished status, sponsorship, noindex and unreviewed AI;
  - substance not being word count alone;
  - general Pages;
  - 20 excluded kinds and 3 inactive future kinds;
  - failures leading to no ads;
  - public responses not varying by viewer;
  - no writes, and switches staying off;
  - no ad origin in the CSP.
- Frontend `src/utils/adEligibility.test.js` plus additions to `adConsent.test.js` and `consentScope.test.js`. They cover:
  - locations and token URLs;
  - the consent gate (GPC, CMP pending and failed);
  - loading states and no flash;
  - the per-viewer cache, dedupe, TTL and stale-answer discard;
  - malformed answers;
  - tab sync;
  - that no advertising code or host appears, and that only ArticlePage places a marker.
- Results:
  - Backend regression across 100 files (Circle, checkout, guest checkout, resources, learning, courses, bundles, purchases, payments, USD pricing, auth, refresh sessions, tokens, privacy, consent, cookies, tracking, legal, SEO, sitemap, robots, settings, public, security and CSP, spa_shell, first paint, articles, commerce, ads, including the new file): 2371 passed, 1 failed.
    - The failure was `test_advertising_settings.py::test_nothing_reaches_public_pages_or_csp`, a Phase 1 assertion that public settings never mention advertising even when it is switched on.
    - Phase 3 deliberately publishes `{active, testMode}` once switched on. The assertion now checks exactly that flag, and still checks that neither the publisher ID nor slot IDs appear and that the CSP is unchanged.
    - Rerun of the three advertising files: 73 passed.
  - Frontend `node --test`: 478/478. oxlint: no new warnings (the one ArticlePage warning predates this change). `vite build` passes.
- Browser (local fixture, desktop 1280×860 and iPhone 13, Chromium): 42/42.
  - Off: no request.
  - Studio: switching on keeps test mode and `ads.txt`.
  - Anonymous: one private request, no marker before consent; Accept all, Reject all and GPC.
  - Excluded pages: no request and no marker (sponsored: the server says `sponsored`).
  - Member on desktop and mobile:
    - SPA navigation, and hard reload with session restore: no anonymous request and no marker at any moment;
    - expired token: silent refresh and retry, still ad-free.
  - Sign-out leads to anonymous.
  - Free account and purchaser: ads on stories, nothing on the book page.
  - Two tabs: a sign-in in one removes the marker in the other.
  - Network and server failures: no marker.
  - Emergency switch: no request.
  - Not a single Google or ad request; no page errors.
- Per-article control:
  - Backend `tests/test_article_ads_exclusion.py`: 7 tests (default off and absent from public API, list and first paint; editor toggle with audit entries; omitted field kept; author 403 while still able to save; new story created excluded; non-boolean rejected; single migration head). With `test_ad_eligibility.py`: 67 passed.
  - Article regression (`test_articles`, `test_article_workflow`, `test_first_paint`, `test_saved_items`, `test_admin_audit`): 135 passed, 0 failed.
  - Frontend: 479/479; lint clean for the changed files; `vite build` passes.
  - Browser (local fixture, Chromium, `adx_e2e.js`): 7/7. Box off by default and enabled for an admin; ticking and saving makes eligibility answer `editor_excluded` and survives a reload; the public payload has no `ads_excluded`; unticking makes the story eligible again; both audit rows recorded; no page errors.

### Remaining limitations

- There are no live ad units yet. The marker proves eligibility only; rendering AdSense units (and their CSP origins) is a later, separately approved phase.
- The consent rules for personalisation follow the Phase 2 design. Google's real tag has not been exercised (Google hosts are unreachable in development).
- An anonymous tab stays ad-free after another tab signs in until it reloads or signs in itself. This is safe, but conservative.
- Membership changes made outside this browser (staff action, a payment in another browser) apply on the next answer, within 60 seconds, or at once on reload.
- Historical profiles, topic pages and career guides are prepared but inactive until each has its own reviewed substance rule.

### Deployment and rollback (when approved)

- **Code, frontend and one additive migration:** `flask db upgrade` from `d6b3d5f7a9c1` to `e2a4c6e8f0b1` (adds `articles.ads_excluded`, default false). No dependency, no nginx change. Restart `womenshapingfutures.service` only.
  - Take the usual database backup first. The migration rewrites no data; every existing story reads "not excluded".
- **Nothing changes for visitors while advertising stays switched off:**
  - the public settings payload is identical;
  - no eligibility request is made;
  - no marker is rendered.
- **Rollback:** `flask db downgrade d6b3d5f7a9c1` (drops the column, losing only exclusion choices made since), then check out `bed1ec8` and restore the previous frontend. Downgrade before checking out the old code, because the old code has no migration file for `e2a4c6e8f0b1`.
- **Verify after deployment:**
  - `/ads.txt` returns 200 with the exact line;
  - public settings have no `advertising` or `adConsent` key;
  - `GET /api/v1/ads/eligibility?kind=article&slug=<a story>` answers `no_publisher` or `advertising_off` with `private, no-store`;
  - no Google request from any page;
  - all ten commercial switches are off;
  - `flask db current` shows `e2a4c6e8f0b1`, and the article count is unchanged.

## CMS list improvement: bulk paste and continuous numbering (after Batch E)

A focused Studio usability change from `f839560`. No migration, no new table, no new dependency; nothing commercial or permission-related changed.

- **Limits (audited):** the List block had **no item cap** in the editor, sanitizer (`content_blocks.sanitize_content_blocks`), shared limits (`content_limits` / `constants/contentLimits.js`), Markdown import, prerender or renderers; nothing changed there. Separate learning blocks keep their own small caps by design (Key takeaways 12, Checklist 20, etc.). The only overall ceiling is the request size (`MAX_CONTENT_LENGTH`): a 413 shows "This content is larger than the server accepts in one save. Your changes are still here…" (`utils/editorErrors.js`), and draft storage ignores quota errors.
- **Bulk paste** (`components/cms/ListBulkPaste.jsx`, parser `utils/bulkList.js`): a "Bulk paste" button on every List block in every editor that uses `ArticleBlockEditor` (Articles, Pages, Learning course overview and lessons, Resources, Events, Products, Jobs, Opportunities, Organisations, People, Authors, Newsletter issues, Series, Topics, Learning paths, Mentorship, Community, Advertise, Circle plans, partner course editor). One item per line; bullets (- * + • ◦ ▪ ■ – — "o⇥" and similar) and `1.` `1)` `(1)` prefixes are removed; CRLF and blank lines handled; text is escaped, `**bold**` and `[text](https://…)` become inline markup (the server sanitizer still applies). Shows the detected count; Append, Replace (confirmation when the list has items) or Cancel. Applying only changes the unsaved form. A pasted numbered list offers (never imposes) "make this Numbered" and "Start at N, as pasted"; gaps or repeats are explained. Items can now also be moved up and down.
- **Numbering** (already in place, now covered further): `numberingMode` "continue" (default for new numbered lists) / "restart" / "custom" + `startNumber` (1–100000), resolved from the block order by `utils/listNumbering.js` and its Python twin `content_blocks.resolve_list_starts` (shared fixture `tests/fixtures/list_numbering_cases.json`, now 24 cases including the 1–3 / 4–6 / 7–10 example). Lists without `numberingMode` start at 1 exactly as before. "Continue previous" with no earlier list now says it starts at 1. Public pages use `<ol start>` (React `ArticleContent`, prerender), so print and mobile keep the numbers.
- **Markdown:** import keeps an explicit start (`4.` → Start at 4, unchanged). **Export now writes resolved numbers** (a continued list is written from 4, not 1) and notes that it re-imports as "Start at…", since Markdown has no continue setting. Course JSON keeps `numberingMode`/`startNumber` exactly.
- **Tests:** `backend/tests/test_list_long_and_markdown.py` (100/200/500 items, article save/reload with 500 items and prerender starts, Markdown import/export round trip, course JSON); `frontend/src/utils/bulkList.test.js` (12); shared fixture cases. Results: backend list/Markdown/import/prerender suites 118 passed, 0 failed; frontend unit tests 419 passed, 0 failed; lint 65 warnings (unchanged), 0 errors; production build succeeds. Browser (local, fictional data): `e2e_list.js` 25/25 (Article editor: append renumbers later lists, replace with confirmation, pasted start 7 with gap note, reorder, no auto-save, draft recovery, save/reload; public article, lesson and course pages with matching server HTML, mobile and print; Learning editor 200-item paste renumbering) and the Batch A–C editor scripts 228/228.
- **Deploy:** backend and frontend together (code only). Rollback: redeploy `f839560`.

## Resource page first-paint flash (Dec 2026)

**Symptom:** a hard-loaded premium Resource page (e.g. `/resources/know-your-worth`) first
showed a plain text layout (title, a vertical Type/By/Access/Price/Topics list, description; no
cover, previews or purchase button), then React swapped in the real two-column layout.

**Root cause:** `prerender.render_resource_prerender` produced the generic `_main` article-style
markup, not ResourceDetailPage.jsx's first frame. The app mounts with `createRoot` (no hydration)
and `PageLoader` keeps the server markup on screen until the route chunk and the resource API
answer arrive, so that different layout stayed visible until React's first real commit — about
0.6 s on a fast connection and about 5 s on a throttled cold load — and then was replaced. Not
caused by CSS (the stylesheet is render-blocking), missing bootstrap data, or authentication.
The Article page did not have this problem: it already delegates to `first_paint.render_article`.

**Fix (layout contract, no redesign):**
- `first_paint.render_resource_detail` mirrors ResourceDetailPage for an anonymous visitor:
  breadcrumb, cover (the one `fetchpriority="high"` eager image, 800×1000, 4:5) and lazy preview
  strip, eyebrow/Featured, H1, subtitle, byline, sponsor note, meta line, the authoritative price
  (`pricing.display_price_text`), the Circle line, the Circle note, and the description as
  ArticleContent `variant="resource"` (`render_resource_body_block`).
- Save, the purchase/download CTA and Share need the viewer and JavaScript: their space is
  reserved with empty boxes, with no hidden text, no `aria-hidden` and no link. The server HTML is the same
  anonymous page for every viewer, so it never shows Buy/Download/Purchased.
- The short description (the meta description, not shown by React) stays as visible text at
  the very end of the server markup, so React dropping it moves nothing.
- `ResourceDetailPage.jsx`: the startup session restore no longer counts as a viewer change
  (it caused a second fetch and a page → loader → page flicker for signed-in visitors); a real
  sign-in/out on the page reloads the payload without blanking it.
- New lucide icon spec `check18Resource` (regenerated `first_paint_icons.json`).

**Measured (local fixture, Chromium; "slow" = +150 ms/request, ~1.6 Mbps, CPU ×4):**

| | before | after |
|---|---|---|
| Above-fold pixels changed when React takes over (desktop / mobile) | 27.5 % / 53.9 % | 0.9 % / 0 % |
| H1 position first paint → final (desktop) | (112,109) → (528,203) | identical |
| Cover in first paint | none | yes, same box |
| LCP fast cold (desktop) | 596 ms | 244 ms |
| LCP slow cold (desktop / mobile) | 5140 / 5212 ms | 1148 / 1176 ms |
| CLS (desktop / mobile) | 0.0695 / 0 | 0 / 0 |
| Buy button interactive, slow cold | ~5.1 s | ~5.2 s (unchanged: app bundle download) |

**Audit of other pages (same method):** Article matches (0.1 % / 0.4 %). Still mismatched,
not changed here: Resources listing (25.2 % / 13.8 %, H1 moves 32 px / 16 px), People profile
(8.8 % / 29.7 %, H1 moves 252 px right / 347 px down on mobile), Circle (11 % / 13.7 %). Learning
program and Shop product detail use the same generic prerender layouts (not measured: no
local fixtures) and very likely show the same flash.

**Tests:** `tests/test_resource_first_paint.py` (7; all fail on the previous code);
`test_spa_shell_geo_phase3b1.py` anti-cloaking check now ignores decorative `<svg>` icons only
and asserts the new layout's premium line instead of the removed "Access: Premium" fact.

## CMS audit: AdminFooter crash, affiliates crash, lint gate (Dec 2026)

**AdminFooter (confirmed on the production VPS):** `ReferenceError: safety is not defined`. `git blame`
shows Batch B4b (`ee06e98`) added both `{safety.ui}` inside the module-level `labeledInput()` helper
(line 29) and `const safety = useStudioEditorSafety(...)` inside `AdminFooter()` (line 61); the
helper has no access to it, so the Footer editor always fell into the error boundary ("We hit an
unexpected error"). Fix: `{safety.ui}` removed from the helper and rendered once at the top of the
Footer page (same position as every other B4b editor). Unchanged: `useStudioEditorSafety`,
`markLoaded`, `markSaved`, the `sameContent` guard against overwriting newer edits, the unsaved
changes dialog, draft recovery, footer validation and saving. The Footer has no server-side
version check (it never had one); not added here.

**Other B4b editors:** all 21 files that call `useStudioEditorSafety()` declare it once, inside the
component, and render `{safety.ui}` exactly once from that component. With `no-undef` enabled the
whole frontend (`src`, `scripts`) has exactly one undefined identifier: the Footer one.

**Why lint missed it:** `.oxlintrc.json` never enabled `no-undef`, and deployment runs only
`npm ci && npm run build` (lint never ran before a build). Now: `no-undef` and
`react/jsx-no-undef` are errors (browser/node/ES2024 globals declared, no false positives), and
`"prebuild": "oxlint"` makes `npm run build` fail on any lint error (warnings still pass; 65
pre-existing warnings unchanged). Verified: with the original AdminFooter, `npm run build` exits 1.

**Affiliates (`/admin/affiliates`, found by the route audit, from Batch D6a `75bfa38`):** crashed
with `TypeError: e.map is not a function` even with no data. `GET /admin/affiliates/conversions`
is paginated, so `apiClient` unwraps it to `{ items, pagination }`, but the Conversions table
rendered it as an array. The affiliate's own dashboard (`/affiliate/conversions`) had the same
defect. Fix: `conversionItems()` in `api/affiliates.js` returns the list for both fetchers.

**Not a production defect:** `/admin/community-page` returned 500 "Community page not initialized"
on the local fixture only, because the fixture schema is built with `create_all` and does not run
migration `f1a4c7d2e8b3`, which inserts that row in production. With the row present the page
works.

**404s:** the SPA shell returns 200 for every `/admin/*` path, so a CMS "404" is the React NotFound
view. A static check found no Studio link in the frontend source pointing to an undefined route,
and no backend-generated admin link outside the defined routes. No route in the audit showed
NotFound. The exact URLs reported as 404 in production are needed to go further (likely an
old bookmark or a link stored in data).

**Verification (local, fictional data, Super Admin, Chromium):** `cms_audit.js` hard-loads all
86 static Studio routes and 16 record-detail routes: 102/102 OK (no page errors, console errors,
error boundary, NotFound or failed API calls). Before the fixes: Footer and Affiliates failed.
Detail edit routes with no fixture record (not exercised in edit mode; their list and /new pages
were): learning paths, partners, partner reviews, orders, newsletter issues/subscribers, members,
mentorship programs/applications/matches, submissions, nominations, contact, directory
listings/submissions, partnerships, sponsors. Footer functional run 13/13: renders, one safety UI,
unsaved-changes dialog once on navigation, Keep editing, draft recovery after reload and restore,
validation blocks an incomplete link, save persists, public footer API serves it.

**Tests:** `src/hooks/studioEditorSafetyScope.test.js` (every editor: one declaration inside a
component, one `{safety.ui}` from the same component, no `safety.*` outside it; Footer
protections; lint gate and prebuild pinned — fails on the original Footer) and
`src/api/affiliateConversions.test.js`. Frontend 450/450, lint 0 errors, build OK.

**Deploy:** frontend only (no backend, migration or config change). Rollback: redeploy `f4363bd`.

## First-paint layout consistency, remaining pages (Dec 2026)

Follows "Resource page first-paint flash". Same mechanism: the server prerender inside `#root` is
shown (via `PageLoader`'s snapshot) until React's first real commit; any layout difference flashes.

**Corrected (server HTML now mirrors the React layout, `services/first_paint.py`):**
Resources listing (`render_resources_index`: PageHeader, recover line, real search/Type/Access
filter bar, Featured / Most downloaded / Latest bands of `resource_card`), People profile
(`render_person`: hero grid, 4:5 portrait 440×550 priority, pronouns, role/org link, profession,
place, expertise chips, social links, quote, About/timeline/credentials/achievements/awards/
sources, "Featured in", stories grid), Circle (`render_circle`: hero, benefit cards, plan cards
with USD price + period suffix, Featured/Founding tags, benefits, "Yearly member extras",
lifetime highlights, full-plan status; reserved CTA box; section-loader reserves for the two
viewer-dependent sections), Learning program detail (`render_learning_detail`: breadcrumb,
eyebrow, H1, subtitle, meta, instructors, access label, reserved CTA + helper line, 4:3 hero
figure 840×630 priority, outcomes, skills, audience, overview, "This course includes" facts,
curriculum reserve with one empty row per module), Shop product detail
(`render_product_detail`: gallery 900×900 priority, H1, short description, price/sale, status;
external destination keeps its real "Buy now" link; resource/course/bundle destinations get a
reserved CTA box).

**Root causes (confirmed by measurement):** (1) these pages used generic text-only prerender
layouts (no PageHeader band, no grids, no images, facts as vertical lists), so the H1 and
everything below moved at the swap; (2) nested section loaders (`<PageLoader />` inside an
already rendered page) re-showed the whole-page snapshot (Circle, Resources) — fixed with a
`section` prop that never uses the snapshot; (3) the Resources page rendered its full layout
with empty bands before data arrived — it now keeps the snapshot until the first data load.

**Privacy / honesty:** no viewer-specific membership, subscription, enrolment or purchase state in
public HTML; reserved CTA boxes are empty, non-interactive `<span>`s (no Buy / Download / Enrol /
Join control before authorisation and availability are known). Learning HTML never reads
`modules`: no module/lesson titles, protected lessons, assessment answers or materials. Product
SKU and shipping notes are omitted. Prices: USD shown as `$19.00 / month`, `$190.00 / year`;
other currencies as `CODE amount` (never mixed). Structured data, canonicals and meta unchanged;
no hidden text (tests forbid `hidden`, `aria-hidden` outside SVG, `<noscript>`, more than one H1).

**Measurements** (local fixture, fictional data, Chromium via Playwright, desktop 1440×900 and
iPhone 13; "slow" = proxy throttling + 4× CPU; "initial" = server HTML with app scripts blocked;
pixel diff = initial vs final React viewport):

| Page | Pixel diff desktop / mobile, before → after | H1 moved before → after | LCP desktop slow cold, before → after | CLS max before → after |
|---|---|---|---|---|
| /resources | 25.2 % / 13.8 % → 0 % / 0 % | 32 / 16 px → 0 | 4796 → 1400 ms | 0 → 0 |
| /people/… | 8.6 % / 28.5 % → 0 % / 0 % | 252 px right + 46 down / 347 down → 0 | 4860 → 1300 ms | 0 → 0.0009 |
| /circle | 7.3 % / 13.7 % → 0 % / 0 % | 32 / 16 px → 0 | 4984 → 1224 ms | 0 → 0 |
| /learning/… (free, Circle, purchase) | ~14 % / ~33 % → 0.6–1 % / 0.3–0.9 % | 86 / 327 px → 0 | ~5600 → ~1216 ms | 0.04 → 0 |
| /shop/… (resource, external, course) | 56.6–94 % → 1.4–2 % / 0 % | 628 right + 56 down / 454 down → 0 | ~5100 → ~1180 ms | 0.32 → 0 |

Residual diffs are the reserved CTA box vs the real button. Time until the relevant control is
interactive is unchanged (it waits for the app bundle and data: ~0.55 s fast, ~5.0–5.6 s slow
cold, ~1.3–1.5 s slow warm). No-JS: all corrected pages show meaningful content and no protected
data; the only control in no-JS HTML is the external product's real "Buy now" link.

**Audit only (no change), initial vs final pixel diff desktop / mobile:** matching (≤ 0.5 %):
home, article detail, topic detail, advertise, about, contact, privacy, terms; partnerships
4 %. Mismatched (generic header/list layouts, H1 moves 16–272 px): topics index 5 % / 9 %,
series index 43 % / 49 %, series detail 41 % / 52 %, learning index 34 % / 14 %, shop index
41 % / 17 %, Career Hub 15 % / 12 %, opportunities index 33 % / 34 %, opportunity detail
5 % / 11 %, events index 13 % / 15 %, event detail 46 % / 41 %, directory 34 % / 20 %;
community has no prerender (66 % / 54 %). Article detail left unchanged.

**Limitations:** the newsletter form band is not pre-sized; the signed-in CTA shape can differ
from the reserve; lesson rows of the open curriculum module are not reserved; product "You may
also like" is not prerendered; the site footer is not part of the first paint.

**Tests:** new `tests/test_page_first_paint.py` (class contract, tokens exist in React sources,
one H1, no hidden text, Circle USD/reserves/no viewer controls, resources bands, person layout,
learning protected-content absence, product destinations). Updated price/markup expectations in
`test_spa_shell_geo_phase1b/3b1/3b2/3b3.py` and `test_usd_only_pricing.py`.

**Deploy:** backend and frontend together (code only, no migrations, no config).

## Signed-in checkout availability defect (Dec 2026)

**Symptom (production, `e5c99b1`):** on `/resources/linkedin-authority` a signed-in
tester saw a duplicate $15.00 price, a currency dropdown, "USD unavailable online",
no Buy Now button and a "contact WSF" note. Signed out, the page was correct.

**Root cause:** `GET /api/v1/resources/<slug>` returns the CMS editor record
(`_dump_admin_resource`: every price row including the disabled KES row, no
`checkoutAvailable`, no `guestCheckout`, no viewer access fields) to any account with
`resources.manage`. The public `ResourceDetailPage` used the same request, so a
signed-in staff account (super admin/editor) received the editor record.
`mapPriceOptions` turned the missing `checkoutAvailable` into `false` for each row:
two rows → `CheckoutPriceSelector` dropdown plus the standalone price line, USD
marked unavailable, Buy Now hidden. Ordinary registered customers were **not**
affected (verified by API probe and tests). Caching was ruled out: the resource API
sends no shared-cache headers and the frontend keeps no response cache; signing out
"fixed" it only because the request then carried no staff token.

**Fix:**
- `backend/app/api/v1/resources.py`: `?view=public` always returns
  `build_public_resource_payload(resource, viewer)`, even for editors. Without the
  flag the CMS editor still receives the admin record (unchanged).
- `frontend/src/api/resources.js`: `fetchResourceBySlug(slug, { publicView })`.
- `ResourceDetailPage.jsx`, `GuestCheckoutPage.jsx`: request the public view.
  The detail page also reloads when the signed-in identity changes (sign in/out
  in the same tab), keyed on user id so a silent token refresh does not refetch.
- `AdminResourceEditor.jsx` unchanged (still loads the admin record).

No pricing, entitlement, payment-validation, Paystack or database changes.

**Tests:** `backend/tests/test_resource_viewer_checkout.py` (12) — CMS record vs
public view for an admin; verified user and super admin buy USD 15; unverified
user sees the price but must confirm email (existing rule, 403
`email_verification_required`); active Circle member included (409
`included_with_circle`); expired Circle member can buy; USD and historical KES
purchasers keep access without paying again; genuine outage still reported
unavailable (503); sign in/out on one client; no public Cache-Control; all
commerce switches remain off. 3 of the 12 fail on the pre-fix code.

**Limitations:** Paystack is mocked in tests; real processing/settlement not
verified. Unverified accounts must confirm their email before signed-in checkout
(or sign out and use guest checkout).

## Purchase-first checkout for premium Resources (Dec 2026)

From `4b96a14`. No migration, no new table, no dependency, no payment provider, price, Paystack or switch change. Nothing was run against production.

**Root cause.** Guest checkout is decided per Resource as well as globally: `guest_checkout_available()` needs `access_type == "premium"`, `checkout_mode == "guest"` and the global switch. Migration `d2e8b4c6f0a1` deliberately left every pre-existing Resource on `checkout_mode = "account"`. In addition, a Resource switched to premium after creation kept the `"account"` value forced on every non-premium Resource, and the CMS editor then preselected "Account required". The public payload therefore sent `guestCheckout: false`, and `ResourceDetailPage` rendered the account-required "Buy" (a link to `/register`).

Not the cause:
- route guards;
- the global switch (ON);
- prices;
- Paystack;
- listing, homepage and Career Hub cards (they link to the detail page, which decides).

Shop products for Resources use the same flag, so the fix covers them too. Production values were not inspected (no VPS access). Confirm with the dry run below.

**Fix.**
- **Backfill command.** `flask resources-guest-checkout-backfill`:
  - dry run by default;
  - `--apply` switches premium Resources from `account` to `guest`;
  - `--slug` (repeatable) limits the run.
  - Only `checkout_mode` changes, it is idempotent, and an admin can switch any Resource back in the CMS.
- **Becoming premium defaults to guest.** In the API (`_apply_checkout_mode(..., became_premium)`) and in the CMS editor (no carried-over `"account"`). An explicit admin choice and the global switch (OFF → account-required, as before) are honoured.
- **Guest checkout heading** defaults to "Secure checkout" (a CMS-saved heading still wins).
- **Newsletter popup no longer opens over `/checkout`, `/purchases` or `/recover-purchases`.** On phones it covered the payment button.
- **Unchanged:** the checkout page (email, optional name, Terms, minimum age, Privacy, sign-in link, order summary, USD total, Paystack), server-verified confirmation, immediate download, emailed access link, recovery, optional account and verified-email claim. Each was verified.

**Learning programmes** already support purchase-first checkout (`checkout_mode` `account`/`purchase_first`, opt-in per programme, default `account`). Not changed.

**Tests.**

| Check | Result |
|---|---|
| New `test_purchase_first_resources.py` | 13/13 |
| Related backend files (guest checkout, Resources CMS/checkout/purchase/access, Shop, USD pricing, courses, bundles, discounts, partners, affiliates, commerce report, Circle checkout, sponsorships, privacy) | 432 passed, 0 failed |
| Frontend unit tests | 421/421 |
| oxlint | 0 errors |
| Build | OK |
| Browser `e2e_pf.js` (local server, fictional data, Paystack faked in-process, desktop 1440 px + iPhone 13) | before the backfill, logged-out Buy → `/register` (defect reproduced); after: 21/21 — guest checkout, $15.00, no password/selector/M-PESA, consents present, no overflow, verified confirmation, optional account, recovery link, immediate download |

Mocked tests do not verify real Paystack USD processing or settlement.

**Deployment.**
1. Deploy the backend and the rebuilt frontend together.
2. Run `flask resources-guest-checkout-backfill` (dry run) and review the list.
3. Run it again with `--apply`, or switch each listed Resource to "Guest checkout allowed" in the CMS.
4. Check, logged out, that "Buy now" opens `/checkout/resources/<slug>`.

## USD-only pricing consistency (after the USD launch configuration)

A focused fix from `a42d397` (DB head `d6b3d5f7a9c1`). No migration, no new table, no dependency, no change to prices, Paystack credentials, payment settings or commerce activation switches. Nothing was run against production.

**Root cause.** The `/resources` listing prerender (`prerender._resource_card`) and the premium Resource detail prerender (`render_resource_prerender`) built their price from the deprecated whole-unit `price`/`currency` columns (1500 / KES). They did not use the multi-currency price rows. The homepage and Career Hub cards were correct because they already used `public_pricing_payload`.

Related weaknesses found while tracing it:
- `public_pricing_payload` listed rows in globally disabled currencies (only flagged `checkoutAvailable: false`).
- `apply_legacy_price` re-enabled a disabled row whenever a save re-sent the legacy fields.
- The frontend, the first-paint card and the Circle prerender fell back to the legacy amount when no price option existed.
- The free-Resource JSON-LD Offer used `resource.currency or "KES"`.

**Authoritative price.** Price rows + `pricing.public_pricing_payload` are the single source:
- `publicly_offered_prices()` keeps enabled rows whose currency is in `settings["enabledCurrencies"]`.
- `defaultCurrency` is chosen by `preferred_currency()` (mirrored by `pickDefaultPrice()`).
- `default_price_option()` / `display_price_text()` are used by the prerender, the Circle prerender and the JSON-LD.
- `checkout_currency_for()` applies the same filter.
- A requested KES checkout is still refused by `ensure_checkout_or_error` (422).
- Admin payloads (`admin_prices_payload`) still list every row.

**Legacy fields.**
- Public Resource/Circle payloads now derive `price`/`currency` from the authoritative default option (`legacy_public_price_fields`): 15 / USD, or null/null when nothing is offered.
- The stored columns are unchanged.
- `apply_legacy_price` updates only the amount of an existing row and never its `enabled` flag.
- Where nothing is offered, every surface shows "Price unavailable" (server `PRICE_UNAVAILABLE_LABEL`, React `PRICE_UNAVAILABLE_LABEL`) and publishes no Offer.
- A zero-price (free) Offer carries no `priceCurrency`, as free Events already did.

**Single currency.** No currency selector appears (it only shows for more than one offered price). M-PESA was already restricted to KES by the provider capability, so it is never listed for USD. During a provider outage the USD price stays visible and nothing can be paid: Resource detail, Circle and guest checkout all block it, and the server returns 503.

**Circle renewal (unchanged, reported only).** Renewal is manual and one-time:
- There is no Paystack subscription, plan code or stored authorisation, and no automatic charge or scheduler.
- A member renews by paying the same plan again through checkout. `_extend_subscription_for_payment` extends `current_period_end` from max(period end, now) by one interval, and restores `past_due` to `active`.
- Access ends when `current_period_end` passes.
- Existing KES memberships keep their dates and access. Their next renewal will be charged in USD (the only offered currency).
- A pending KES payment is never reused for a new checkout: `_find_reusable_pending_payment` marks a pending row whose currency/amount no longer matches as `failed`.
- A KES payment already completed at Paystack is still verified against its own stored snapshot (amount, currency, reference) and honoured.

**Tests.**
- New `backend/tests/test_usd_only_pricing.py`: 18 tests, fictional fixtures, Paystack mocked. 10 of them fail on `a42d397`.
- Updated tests:
  - `test_spa_shell_geo_phase3b1/3b3` seed the price rows every migrated Resource/plan has, and assert the server-formatted "KES 1,000.00 / month".
  - `test_spa_shell_structured_data_phase2a` asserts the currency-free zero-price Offer.
  - `money.test.js`: `canCheckoutPrice([])` is now false, and a new `priceText` test.
- Results:

| Check | Result |
|---|---|
| Backend: 51 related files | First run 1,857 passed, 5 failed, 8 errors. The 8 errors and 1 failure were environmental: PostgreSQL "out of shared memory" from 5 parallel shards, plus a duplicate key left in the shared test DB by those errors. The 4 genuine failures (a homepage query count, plus 3 prerender tests pinning the legacy fallback) were fixed. The 12 affected files were re-run at 3 shards: 653 passed, 2 failed (assertions pinning the old formats, then updated), then 104/104. |
| Frontend unit tests | 420/420 |
| oxlint | 0 errors (pre-existing warnings only) |
| Build | OK |
| Browser (`e2e_usd.js`, local server, USD-only fictional fixture) | 15/15. Initial HTML and React agree on `/resources`, detail, JSON-LD, guest checkout (no selector, no M-PESA), Circle $19.00/$190.00, homepage and Career Hub. |

Mocked tests prove WSF's own amount/currency/reference handling only. **Real Paystack USD processing and bank settlement are not verified by this work.**

**Deployment.** Deploy the backend and the rebuilt frontend together. No migration, no CLI step, no data change. After deploy, check that `/resources` and the seven premium pages show $15.00 in the page source and that no "KES" is visible.

## Technical SEO corrections (after the Dec 12, 2026 production audit)

A focused correction release from `6f89c95`. No migration, no new table, no new dependency. No change to commerce, Paystack, authentication, permissions or learning access. Nothing was run against production.

**Root causes confirmed**
- **System pages had no visible first HTML.** `_render_system_page_shell` (About, Contact, Privacy, Terms, Cookies, Editorial Policy) set metadata and structured data but never inserted the published page content, unlike `_render_general_page_shell`.
- **Landing pages were metadata-only.** `/community`, `/advertise`, `/partnerships`, `/nominate`, `/submit` and `/directory/submit` had no prerender (`_hub_prerender` returned nothing for them).
- **Admin had no noindex.** `/admin` and `/admin/*` returned the bare shell, with no robots directive; robots.txt blocked `/admin/`, so a crawler could never see one.
- **Footer-only pages looked orphaned.** The first HTML carried the header navigation but not the footer link groups.
- **The three historical article URLs had no Redirect rows.** Both redirect tables are empty. The automatic slug-change redirect (`create_redirect_for_slug_change`) works and is tested. It never ran for these slugs because they appear never to have been saved.
- **The Ursula Burns links are stored editorial content.** No source file, generator or hardcoded link produces the outdated URLs. The People page renders the CMS fields `bio`, `career_timeline`/`achievements`/`awards` evidence links and `sources`.
- **Pre-existing escaping bug found in testing.** In every server-rendered page, a heading (and image alt/caption/credit, quote attribution) containing `&` was escaped twice ("A &amp;amp; B"). Its anchor id ("a-amp-b") also differed from React's ("a-b").

**Corrections**
- **System pages.** They now render the published CMS content in the first HTML:
  - About: hero, sections, image.
  - Contact: hero, content, the dedicated-route links and the public contact email. The form stays React-only.
  - Legal: H1, "On this page", effective and last-reviewed dates, headings with anchors.
  - Each also embeds the one-shot `page` bootstrap (the exact public payload), so React's first frame shows the same page with no loader and no refetch.
  - Drafts and archived pages are never rendered. Explicit noindex, canonicals and breadcrumbs are unchanged.
  - General pages with an effective date now use the same legal layout in the first HTML.
- **Landing pages.**
  - Advertise and Community render their published CMS copy: intro, offerings, benefits, FAQ, CTA text. Never member counts or forms.
  - Partnerships renders its fixed header and the formats whose wording does not depend on live numbers.
  - Nominate, Submit and Directory submit render their header (H1 and description).
- **Legacy routing.** `/articles/<old>` with a Redirect to a published article now 301s straight to the canonical URL, in one hop. Every other case keeps the old flat rewrite, so unknown URLs still end in a real 404 and never the homepage. React's `ArticleLegacyRedirect` needs no change: the article API already follows redirects.
- **Admin.** `/admin`, `/admin/` and every `/admin/*` route answer `noindex, nofollow` as both a meta tag and an `X-Robots-Tag` header.
  - **Policy:** robots.txt no longer disallows `/admin/`, because a crawler must fetch a URL to see its noindex. Admin stays out of the sitemap.
  - Neither is access control: the Studio API's authentication and permissions are unchanged.
- **Footer links.** The configured public footer groups (`GET /public/footer`) are rendered inside `#root` on every prerendered page. React replaces them with the real footer.
- **Empty catalogues.**
  - Events, Opportunities, Shop, Directory and Organizations add "Meanwhile, explore:" links to real related sections when empty, in both the first HTML and React (`constants/catalogueEmptyLinks.js`).
  - No listings are invented.
- **Escaping.** Plain-text block fields are unescaped once after sanitizing, then escaped by the renderer, so anchors now match React's.
- **Scroll position.** `PublicLayout` no longer resets the scroll to the top when the URL has a `#fragment`, so legal deep links work now that their content renders on the first frame.

**Reviewed, unchanged**
- **Job structured data.** `validThrough` comes only from the stored `deadline`/`expiry_date`, the earlier of the two, never a generated fallback. The 60 days for the Monzo listing are therefore real stored values.
- **Job lifecycle.** Closed jobs drop their JobPosting markup. Expired jobs leave listings and the sitemap and refuse applications. Historical closed pages remain, and non-public jobs 404. All of this is covered by existing tests that pass.
- **Not touched:** the Monzo listing; Spotlight URLs (no speculative redirects); every item the audit listed as working.

**Historical redirect backfill (operator-run, never automatic)**
- `flask article-redirects-backfill` is a dry run.
- `flask article-redirects-backfill --apply` writes. `--report-links` lists stored content still containing the old slugs (read-only, editorial tables only, revision and audit history skipped).
- Each destination is resolved by slug, must be published and must match the production ID (11, 4, 10).
- The old slug must be free (not reserved, not an article, not a page) or already redirect to the same place. Loops and conflicting rows refuse the whole run. Chained redirects are repointed to one hop.
- One transaction; rerunning changes nothing. Article content and dates are never touched.
- **Rollback:** delete the three rows by `from_slug`. Nothing else is touched.

**Tests and results**

| Check | Result |
|---|---|
| Backend: SEO, first-paint, sitemap, page, footer, navigation, redirect, flat-slug, article, legal, advertise, community and job/lifecycle suites (34 files, including the new `tests/test_seo_corrections.py`) | 1,048 passed, 0 failed |
| Frontend unit tests | 419/419 |
| oxlint | 64 warnings (baseline 65), 0 errors |
| `vite build` | succeeds |
| Browser, local server with demo data | 48/48 |

The browser check compared first HTML with the rendered page for About, Contact, the four legal pages and the landing pages. It also covered: no refetch or loader; deep link; client navigation; the Contact form; footer links; empty catalogues; admin noindex; mobile with no overflow.

The full backend suite was not rerun.

**CMS edits for the owner**
- On `/people/ursula-burns` (Studio > People > Ursula Burns), replace the three `/articles/…` links. They are most likely in **Biography** (`bio`); otherwise in Career timeline / Achievements / Awards evidence links or Sources.
- After deployment, `--report-links` names the exact field.
- The redirects make the old links work in the meantime.

## Batch E final report

Batch E is the final essential hardening batch. It started from the deployed Batch D baseline `32086ac9ad3b1250d74d75d601635c8619e0bf33` (migration head `d6b3d5f7a9c1`); the checkpoint branch `claude/batch-d-deployed-32086ac` points at that commit. The rule was: audit first, fix only demonstrated defects, material security risks and important usability issues. **No migration, no new table, no dependency change, no change to Paystack configuration, and every commercial activation switch stays off.**

### Audit and classification of the carried items

Classes: 1 critical security/integrity · 2 essential reliability · 3 important accessibility/usability · 4 demonstrated performance · 5 non-essential enhancement · 6 already resolved · 7 owner decision.

| Item | Class | Evidence | Outcome |
|---|---|---|---|
| `ResourceDownloadToken` not re-checked at redemption | 1 | `resource_downloads.resolve_download_token` checked hash, expiry, eligible type, visibility and file only; a link issued to a Circle member kept working (for its 10-minute life) after Circle lapsed, the account was deactivated, or the resource moved to a stricter type | **Fixed**: tokens not bound to a purchase re-apply `check_resource_access()` to the account (or anonymous visitor) they were issued to; purchase-bound tokens keep the purchase-status check. Same generic 404 for every failure. `tests/test_resource_downloads.py::test_e1_*` |
| Refund of one purchase vs independent access | 6 | `purchase_delivery.revoke_purchase` deletes that purchase's tokens; access is re-derived from the existing entitlement model on the next request, so Circle or another purchase still grants it | verified, test `test_e1_premium_token_survives_via_independent_circle_access` |
| Learning materials and audio (Range) | 6 | `learning_materials.resolve_material_download` re-runs `viewer_may_download` on every request, each Range request included; deleted users fail; tokens are purpose-bound | verified, no change |
| Batch D endpoint authorization | 6 | every `partner_portal` handler calls `partner_access.require_partner` (membership + role, 404 outside the organisation); finance writes need `finance.manage`; `tests/test_commerce_security_d7.py` sweeps every Batch D route from the URL map | verified, no change |
| Media cleared when omitted (Product, Article, Event, Person, Author, Organisation, Job, Opportunity, Newsletter issue; Product gallery) | 2 | each API assigned `data.get(...)`; the Product schema defaulted the gallery to `[]` | **Fixed**: omitted keeps, explicit `null` clears, explicit `[]` clears a gallery, unknown gallery ids are refused (404). `tests/test_media_contract_batch_e.py` |
| Removing a hero image or logo did nothing (Mentorship programme, Community page, Advertise page, Sponsor logo/creative; and the four editors above) | 2 | their backends already keep omitted fields, but the Studio payload builders sent `undefined` (dropped from JSON) | **Fixed**: the payloads send `null` (`frontend/src/api/*.js`) |
| Media still in use deleted from the library | 6 | `media_usage` blocks deletion with 409 (Batch C test `test_media_used_by_a_resource_cannot_be_deleted`); the keep-on-omission change keeps references in place | verified |
| Settings editor has no unsaved-changes guard | 2 | `AdminSettings.jsx` switched tabs (unmounting the panel) and navigated with no warning | **Fixed**: each section reports unsaved edits (`hooks/useSettingsDirty.js`); tab switches, in-app links, refresh and close warn (`useUnsavedChangesGuard` + `UnsavedChangesDialog`). A failed save keeps the edits. **No Settings value is written to browser storage and nothing is restored automatically** (payment and integration configuration) |
| Concurrency gaps on association-only saves and short records | 5 | no supported workflow found where meaningful content is lost; long-form editors already use `expectedUpdatedAt` | deferred |
| Browser Back with a dirty editor | 5 | `<BrowserRouter>` cannot block Back; long-form editors keep a per-tab safety copy; moving to a data router is an architecture change | deferred (Settings deliberately has no safety copy) |
| Resource and Learning editor `Field` labels; picker inputs without names | 3 | labels had no `htmlFor`; `EntitySelect` and the tag input had only a placeholder | **Fixed**: shared `components/cms/StudioField.jsx` links the label to the control (or names the group); pickers get an accessible name; Settings Media Kit fields get linked labels. Browser check: 0 unlabelled controls on both editors |
| `flask db check` drift (17 items) | 6 | 15 are indexes migrations created that models don't declare (status/FK/search indexes, kept for performance); 2 are `pages.key`/`pages.slug` uniqueness held as UNIQUE constraints where the model expects unique indexes (same guarantee) | harmless, no migration |
| Account deletion for Batch D, learning and commerce records | 6 | `account_privacy.FK_TREATMENT` classifies every user reference (partner membership deleted; settlements, affiliates, discounts, purchases and orders detached or retained) | verified; retention periods are owner decisions (O5; "6 years" for payment records as already documented) |
| Bundle chunk-size warning | 5 | 180 lazy routes, 344 chunks; the entry chunk is 709,679 B (210,589 B gzip) and holds the eagerly loaded first-paint pages by design | measured, no change |
| Notifications `unread-count` 401 at start | 6 | the API client refreshes and retries; the first admin request is already authenticated (Batch C) | no change |
| Lesson move to another module | 5 | no data-loss defect in a supported workflow | deferred |
| Premium video (O14), assignment files (O3), assessment retention (O5) | 7 | | owner decisions, unchanged |

### Security guarantees after Batch E

- A Resource download link works only while the account it was issued to still passes the resource's **current** access rule, or (guest links) while its purchase is active. Expired, tampered and unknown tokens all get the same 404.
- Learning material and audio tokens re-check access on every request, including every Range request.
- Partner portal data is reachable only through a membership of that organisation; finance writes need `finance.manage`; no switch can be enabled except through the existing Payments settings.

### Preserved behaviour

URLs, responses and permissions are unchanged. Explicit media values behave as before; only an **omitted** media field now keeps what is stored. Previously issued download links still redeem for anyone who still has access.

### Batch E test results (fictional data, mocked payment providers)

- **Full backend regression** (186 files, 4 shards on PostgreSQL 16): **4,626 passed, 0 failed, 4 errors**. All four errors were test *setup* errors from the test database itself (`psycopg2.errors.OutOfMemory: out of shared memory` while four shards and the browser server shared one PostgreSQL; one follow-on `user_roles_pkey` duplicate in the same aborted setup), in `test_circle_checkout.py`, `test_checkout_payments_phase1.py` and `test_circle.py`. Those three files were then re-run alone on a fresh database: **199 passed, 0 failed**. No code failure.
- New tests: `test_resource_downloads.py::test_e1_*` (5) and `test_media_contract_batch_e.py` (2).
- **Frontend unit tests**: 405 passed, 0 failed. **Lint**: 65 warnings (unchanged baseline), 0 errors. **Production build**: succeeds.
- **Migrations**: full upgrade on populated data to `d6b3d5f7a9c1` with counts preserved (`MIGRATION_OK`); no new migration. Drift: the same 17 harmless items as before.
- **Browser (Chromium, local server, fictional data, Paystack stubbed)**: 327 checks, all passing — Batch A–C editor scripts 228 (`e2e_batch_a` 42, `b1` 8, `b2` 10, `b4` 11, `b4b` 16, `b4c` 7, `c3` 12, `c4` 18, `c5` 38, `c6` 28, `c7` 20, `c8` 13, `res_media` 5); Batch D scripts 87 (`d1` 21, `ds` 16, `d3` 19, `d2` 7, `d4` 16, `d5` 8); new Batch E script 12 (Settings guard: tab switch, in-app link, keep/discard, panel sections, nothing in browser storage, refresh protection; labelled controls on the Resource and Learning editors). Two fixture-only issues were seen and resolved by running on a fresh database: `d2` shares a slug with `d3`'s seed, and `res_media` needs three library images.

### Deployment

- Code only: no migration (head stays `d6b3d5f7a9c1`), no `seed-roles` change, no new environment variable, no dependency change. Deploy the backend and the frontend build together: with the new backend, an old cached Studio bundle would not clear a removed Product, Event or Newsletter cover or Opportunity logo (it omits the field) until the editor reloads the new bundle. Nothing is lost either way.
- Rollback: redeploy `32086ac9ad3b1250d74d75d601635c8619e0bf33`; no data to reverse.
- Deployment completion is not acceptance: authenticated production browser acceptance and any real payment verification are separate owner/operator tasks.
- **Operator cleanup on the VPS (do not automate):** the temporary production verification databases and the deployment rehearsal directories left by the Batch D deployment should be reviewed and removed by the operator once no longer needed.

### Maintenance recommendations

- New Studio media fields: assign only when the key is present (`if "x_media_id" in data`), and send `null` from the payload when removed.
- New Studio forms with separately saved sections: report unsaved edits with `useReportSettingsDirty`; never put configuration in browser storage.
- New labelled Studio inputs: use `StudioField`.

## Batch D simplification (owner-approved)

**Read this before "Batch D final report".** The owner approved simplifying Batch D before deployment: *"a simple, professional, reliable and maintainable career development and learning platform. I do not want WSF to become an accounting system or an enterprise financial management platform."* The smallest practical changes were made; tested code was reused; nothing outside Batch D's money handling was rebuilt. **Not deployed. No production migration run. No real payment, refund or transfer executed. Think Positive Always and Reflect on God's Word untouched.**

### Commit and migration head

| Item | Value |
|---|---|
| Branch | `claude/eloquent-mendel-b4cuif` |
| Backup of the full original Batch D | branch `claude/batch-d-full-original` at `28ebf8a` (pushed). A local tag `batch-d-full-original-28ebf8a` exists; pushing tags is refused by the git proxy (HTTP 403), so the branch is the durable backup. |
| Simplification commit | the commit containing this section |
| Migration head | **`d6b3d5f7a9c1`** (unchanged). The same eight revision ids from `e0a2c4e6f8b0`; three undeployed Batch D migrations were edited in place (`d1a0b2c4e6f8`, `d1b0c2e4f6a8`, `d1c0d2f4a6b8`, `d6a2c4e6f8b0`). Deployed migrations and the `e0a2c4e6f8b0` baseline are untouched. |
| Role seeding | run `flask seed-roles` once after `flask db upgrade` (creates `finance_manager` and the Batch D permissions; `finance.approve` no longer exists) |
| Batch D tables | 22 (was 25): removed `ledger_entries`, `payouts`, `financial_statements`, `affiliate_visit_daily`; added `settlements` |
| Size | 69 files changed, about 1,750 lines added and 3,060 removed |

### Owner-confirmed Paystack facts used (nothing else assumed)

- Confirmed: Kenya supports subaccounts and splits (percentage or fixed) configured in the Dashboard; fee allocation is supported; USD is available to eligible Kenyan businesses; processing fees are **not** returned when a transaction is refunded.
- **Not confirmed, therefore not used:** USD splits for WSF, automatic recovery of a partner's share after a refund or chargeback, marketplace eligibility, international partner settlement (O38, O39).
- The environment was not changed to reach Paystack documentation.

### Retained (unchanged)

WSF purchases and Paystack checkout (Resources, Shop, Circle, Lifetime); partner onboarding and membership; partner course creation, import and educational configuration; staff review; partner dashboards; partner-hosted purchases, external listings and co-created programmes; bundles; discounts; affiliates (approved accounts, unique codes, consent-aware attribution, verified conversions, configurable refund-aware commission, per-currency reporting); sponsorships (as is); assessments, materials, progress and certificates; organisation-scoped permissions and privacy safeguards; aggregate reports; activation switches; every security and data-integrity safeguard (frozen sale terms, append-only refund and settlement records, idempotent recognition, duplicate-event protection, row locks, per-currency separation, integer minor units).

### Simplified

| Area | Before | Now |
|---|---|---|
| Partner earnings | append-only ledger with re-truing entries | **derived** from the frozen `partner_sales` row and its append-only refund/chargeback records (`partner_sales.desired_partner_total`) |
| Affiliate commission | ledger entries per conversion | the **conversion is the commission record**; current commission derived (`affiliates.desired_commission`) |
| Paying partners and affiliates | propose → approve (second permission) → reserve → complete → reconcile | **one step:** an authorised admin records a completed payment with its external reference, date, optional method and note, and confirmation (`settlements`) |
| Balances | outstanding, pending, reserved, eligible, paid | earned, settled, unsettled, held, payable now, to recover |
| Agreement approval | `finance.approve` (optionally a second person) | `finance.manage`, one step, audit-logged |
| Commercial arrangement | — | adds **settlement method** (`manual` only; `paystack_split` refused until O38) and an optional **Paystack subaccount code** (reference only) |
| Refund after payment | negative balance offset silently | flagged **to recover** (Sales, Settlements, Overview, reconciliation `recovery_due`); never automatic; netted at the next settlement |
| Studio Finance | Report, Reconciliation, Sales, Ledger, Payouts, Statements, Activation | **Overview, Sales, Settlements, Reconciliation** + Paystack Dashboard link |
| Activation switches | Finance → Activation tab | **Settings → Payments → Commerce activation** (same API and audit) |
| Partner portal finance | balances, payouts, statements (CSV) | balances and settlement history ("Earnings & settlements") |
| Affiliate dashboard | balances, payouts, statements (CSV), visit counts | balances and payments |

### Removed

The ledger (`ledger_entries`, ledger administration, manual adjustments and reversals), payout proposals, approval, reservation and failure states (`payouts`), finalised monthly statements and CSVs (`financial_statements`), the separate `finance.approve` permission and `FINANCE_REQUIRE_SEPARATE_APPROVER`, the unused `COMMERCE_REPORTING_TIMEZONE`, the redundant balance system, and the related screens, API routes and tests (tests were removed only with the features they tested; every other test was adapted, not weakened).

### Deferred

Referral **visit counting** (table, endpoint, browser beacon and dashboard figure removed; only verified purchases are attributed). Paystack split settlement (O38). Partial settlement (O40). Automated payouts (O13).

### Final Studio navigation (Revenue)

Partnerships · Learning partners · Affiliates · **Finance** (Overview, Sales, Settlements, Reconciliation) · Sponsors · Programme sponsorships · Advertising. Discount codes stay under Shop and Partner course reviews under Learning. Commerce activation is in Settings → Payments.

### Financial records kept

| Table | Purpose | Mutability |
|---|---|---|
| `partner_agreements` (+ programmes) | versioned commercial arrangement and approval status | frozen once approved |
| `partner_sales` | one row per verified partner-course payment, frozen terms, `settled_minor` | only reconciliation status, dispute status and `settled_minor` change (trigger) |
| `sale_adjustments` | refunds, chargebacks, dispute outcomes, actual fee/tax | append-only (trigger) |
| `affiliate_conversions` | verified conversion = commission record, `settled_minor` | only review, dispute and `settled_minor` change (trigger) |
| `purchase_partial_refunds`, `bundle_grants` | (unchanged) | append-only |
| `settlements` | one row per payment to, or recovery from, a partner or affiliate | append-only (trigger); unique external reference per currency |

### Settlement workflow

Finance → Settlements → *Due* lists each party and currency with something payable, held or to recover → *Record settlement* previews the covered records and the net amount → staff pay outside WSF → enter the reference, date, optional method and note, confirm → one `settlements` row; each covered record's `settled_minor` is updated in the same transaction. Refused when: the switch is off (`partnerPayouts` / `affiliatePayouts`), the party isn't payout-eligible (or an affiliate isn't approved), below the agreed minimum, nothing to settle, the amount changed since the preview, or the reference was already used. A replay of the same request returns the existing record. Concurrent requests are serialised by a row lock (tested). Provider-settled sales are never manually payable, and a sale cannot be both (reconciliation `duplicate_settlement`).

### Refund and chargeback workflow

Refunds are executed in Paystack by an authorised person and **recorded** in WSF (Finance → Sales, or the existing purchase refund actions for WSF items). Full and partial refunds are recorded with an external reference (duplicate events are no-ops); a full refund may end access, a partial refund never does, and independently obtained access is preserved. Partner earnings and affiliate commission are re-derived immediately. If the party had already been paid, the difference is flagged **to recover**; it is never deducted automatically and WSF does not assume Paystack recovers it. A recovery is recorded like a settlement (allowed even while payments are switched off) or netted against the next amount owed in the same currency.

### Permissions

| Permission | Roles | Finance capability |
|---|---|---|
| `finance.view` | admin, finance_manager | Overview, Sales, Settlements (read), Reconciliation, partner and affiliate balances |
| `finance.manage` | finance_manager | approve/activate/suspend/terminate agreements, activate affiliate agreements, fee/tax/refund/chargeback records, record settlements, payout eligibility, activation switches |
| `partners.manage` | admin, finance_manager | partner and affiliate records, members, draft agreements |
| partner member `owner` / `finance_viewer` | partner organisation | their own organisation's balances and settlement history only (no staff notes, no covered-record list) |
| affiliate | the affiliate's own account | own balances, conversions and payments only |

### Paystack-dependent functionality still disabled

`partnerCheckout`, `partnerPayouts`, `affiliateProgram`, `affiliatePayouts` and every other commerce switch are **off**; `paystack_split` is refused on every agreement; no transfer, split, subaccount or refund API is called; no banking credentials are stored.

### Test results (simplification)

| Check | Result |
|---|---|
| Full backend regression (code at `5148093`, 185 test files, 4 shards, PostgreSQL 16) | **4,620 passed, 0 failed** (1,092 + 1,010 + 1,165 + 1,353) |
| Targeted Batch D suites during the work | partner sales 20, settlements 14 (new), affiliates 18, remaining Batch D + privacy/legal/security files 105 — all passed after adapting |
| Frontend unit tests (`node --test`) | **405 passed, 0 failed** |
| Lint (oxlint) | 65 warnings = baseline, 0 errors |
| Production build (`npm run build`) | passed |
| Migration round trip (`e0a2c4e6f8b0` → head → baseline → head, with seeded records) | MIGRATION_OK; schema drift 17, all pre-existing, none from Batch D |
| Downgrade guards on isolated copies | 10/10 protected record types refuse with rows intact; draft-only baseline downgrades cleanly |
| Browser (local fixture, fictional data, stubbed Paystack) | Finance/Settlements/Settings `e2e_ds` 16/16; partner admin + agreement form `e2e_d1` 21/21; partner dashboard `e2e_d3` 19/19; partner checkout disclosures `e2e_d2` 7/7; bundle purchase and learning access `e2e_d4` 16/16; discounts `e2e_d5` 8/8 |

WSF purchasing and learning are unchanged: their suites pass unmodified, and the bundle and checkout browser journeys pass.

### Deployment requirements and rollback limits

1. Back up the production database.
2. `flask db upgrade` (eight additive migrations, `e0a2c4e6f8b0` → `d6b3d5f7a9c1`), then `flask seed-roles`.
3. Deploy backend and frontend together. Leave every switch off.
4. Rollback: while the Batch D tables hold only draft/setup rows, deploy the previous commit and `flask db downgrade e0a2c4e6f8b0` (verified on an isolated copy). Once any approved agreement, partner sale, settlement, review history, bundle payment, redemption, conversion or activated sponsorship exists, the downgrade **refuses** (verified for all ten cases): switch features off, keep the schema, and restore the pre-upgrade backup only if a rollback is truly needed.

### Owner decisions arising

O38 (Paystack split settlement), O39 (recovery after refunds), O40 (partial settlement), plus the existing O7–O37 (O24 no longer applies; O25 resolved by the single approval step).

## Batch D final report (D0–D7)

> **Superseded in part by "Batch D simplification" above** (ledger, payouts, statements, `finance.approve` and visit counts removed; settlements added). The history below is kept as written.

**Status: complete on the development branch; not deployed; nothing commercially activated.** Production stays at `adccb22e292aed1b89579b7bba267f35310bd55b`, revision `e0a2c4e6f8b0`.

### Final commit and migration head

| Item | Value |
|---|---|
| Branch | `claude/eloquent-mendel-b4cuif` |
| Code tested by the full regression | `8a13a05` (Batch D7 code) |
| Migration-guard commit (migrations only; verified by the migration round trip and the guard test) | `e79a5cd` |
| Final commit | the commit containing this report (documentation only on top of the two above) |
| Migration head | `d6b3d5f7a9c1` |
| Chain from production | `e0a2c4e6f8b0` → `d1a0b2c4e6f8` → `d1b0c2e4f6a8` → `d1c0d2f4a6b8` → `d3a0e2f4b6c8` → `d4b0c2e4f6a8` → `d5c1e3f5a7b9` → `d6a2c4e6f8b0` → `d6b3d5f7a9c1` (8 additive migrations) |

**Batch D commits:**
1. `4a11eb9` D0/D1a
2. `7a22303` D1b/D1c
3. `54cca51` D2
4. `b40fbc9` D3a
5. `0095c7d` D3b
6. `4e33f5d` D3c
7. `d135239` D4
8. `9c39f7d` D5
9. `75bfa38` D6a
10. `366102f` D6a fix
11. `8ed7300` D6b
12. `8a13a05` D7
13. `e79a5cd` D7 migration guards
14. the report commit

### Implementation summary

| Phase | Delivered | Document |
|---|---|---|
| D0 | Architecture, reuse map, owner decision register, activation switches | `BATCH_D_ARCHITECTURE.md` |
| D1a | Partner records, organisation-scoped members, versioned and frozen agreements | — |
| D1b | Append-only ledger (database triggers), allocation of each verified partner sale, refund and chargeback adjustments | — |
| D1c | Balances, manual payouts (propose → approve → complete with evidence → reconcile), finalised monthly statements, CSV, Studio Finance | — |
| D2 | Partner checkout through the existing course purchase and Paystack pipeline (switched off) | — |
| D3a–c | Partner authoring, staff review, scoped media and materials, final assessments, completion rules, partner dashboard and aggregate reports | — |
| D4 | Course bundles (WSF programmes only) | `COURSE_BUNDLES.md` |
| D5 | Discount codes, priced on the server, with limits enforced under concurrency | `DISCOUNT_CODES.md` |
| D6a | Affiliates, consent-aware first-party referral, refund-aware commissions | `AFFILIATES.md` |
| D6b | Disclosed programme sponsorships | `SPONSORED_LEARNING.md` |
| D7 | Commerce report, reconciliation, security sweep, privacy inventory, migration guards, final verification | `COMMERCE_REPORTING.md` |

### Traceability

See "Requirement traceability" above. Every LE 9–12 row is **Done**, except these, which stay deferred by design:
- automated payouts (O13);
- partner bundles (O29) and partner promotions (O32), blocked in code.

### Financial architecture

- **Money** is held in integer minor units, with no floating point. Each currency stays separate: KES and USD are never added together or converted.
- **One checkout.** Every sale goes through the existing `resource_payments` and Paystack verification. Provider verification is the only point where money is recognised.
- **Partner sales.** Charged = partner share + WSF share + affiliate commission. Splits come only from an active, approved agreement version, which is frozen once active. No percentage is defaulted.
- **Ledger.**
  - Append-only (a database trigger refuses UPDATE and DELETE).
  - Each entry is idempotent on its key.
  - Corrections are new reversing entries.
  - Refunds and chargebacks are adjusted according to the agreement's liability rule.
  - Only actual, reconciled provider fees are deducted, never estimates.
- **Payouts** are manual only. A payout moves from proposal to approval to completion, and completion requires an external reference and a paid-on date. The database refuses a duplicate reference. A payout reserves balance and never moves money.
- **Statements** are finalised per party, currency and month, and are immutable once finalised.
- **No bank credentials** are stored.

### Permission matrix

| Area | super_admin | admin | finance_manager | partnerships_manager | learning_manager | Partner member | Affiliate (own record) | Member / anonymous |
|---|---|---|---|---|---|---|---|---|
| Partner records, agreements (draft/edit) | ✓ | ✓ (`partners.manage`) | ✓ | — | — | — | — | — |
| Approve / activate agreements | ✓ | — | ✓ (`finance.approve`) | — | — | — | — | — |
| Finance read (sales, ledger, payouts, statements, report, reconciliation) | ✓ | ✓ (`finance.view`) | ✓ | — | — | own organisation's aggregates, statements and payouts (finance role) | own balances, statements, payouts | — |
| Ledger adjustments, sale review, payout proposal and completion | ✓ | — | ✓ (`finance.manage`) | — | — | — | — | — |
| Payout approval, statement finalisation | ✓ | — | ✓ (`finance.approve`) | — | — | — | — | — |
| Activation switches | ✓ | read | change | — | — | — | — | — |
| Partner course review | ✓ | ✓ (`learning.manage`) | — | — | ✓ | submit or withdraw own drafts (content role) | — | — |
| Discount codes | ✓ | read | create, edit | — | — | — | — | apply at checkout |
| Affiliates | ✓ | ✓ (`partners.manage`) | ✓ (+ agreement activation with `finance.approve`) | — | — | — | apply; create links | — |
| Programme sponsorships | ✓ | ✓ (`partnerships.manage`) | — (linking a code also needs `finance.manage`) | ✓ | — | — | — | see the public acknowledgement |

All of this is enforced in the backend and covered by the D7 sweep plus each phase's negative tests. Partner members never see another organisation's data, and anonymous callers get 401 on every Batch D route.

### Test results

| Check | Result |
|---|---|
| **Full backend suite**, 184 files, 4 shards, at `8a13a05` | **4,619 collected, 4,619 passed, 0 failed, 0 skipped, 0 errors**, no infrastructure failures (1,079 + 1,213 + 1,278 + 1,049; shard wall times 56:16, 60:14, 59:42, 54:13). Batch C baseline: 4,419 at `90b2ead`; the +200 are the 153 new Batch D test functions with their parametrised cases. After `8a13a05` only documentation and four migration downgrade functions changed (verified by `git diff`); no application, model, frontend or test code |
| Paid partner learner during withdrawal and reopening (`test_partner_revision_paid_learner_d7.py`, added after the full run) | 1 / 1: course page, curriculum, lesson completion and visits, assessment list, final assessment, protected file download and My Learning all keep working for the paying learner; refused to everyone else; a full refund during the revision ends access; progress and the passed assessment kept |
| Downgrade guards, one protected record type at a time (isolated copies of a migrated database) | 12 / 12 refuse with revision and rows intact: approved agreement, partner sale, partner ledger entry, payout, statement, review history, bundle payment, bundle product, discount redemption, affiliate conversion, affiliate ledger entry, active sponsorship. With only draft or setup rows the downgrade to `e0a2c4e6f8b0` succeeds |
| D7 tests: `test_commerce_report_d7.py` (7) and `test_commerce_security_d7.py` (6) | 13 / 13 |
| Frontend `node:test` at `8a13a05` | 406 / 406 |
| oxlint | 65 warnings, 0 errors (baseline unchanged) |
| `npm run build` | passes |
| Migration round trip `e0a2c4e6f8b0` → head → down → up, on an isolated database with existing data | MIGRATION_OK; 13 tables' counts preserved; the existing course unchanged |
| Downgrade guard (fictional ledger row) | refused; revision and row intact |
| Schema drift (`flask db check`) | 17 (pre-existing baseline; none from Batch D) |
| Browser `e2e_d7.js` (Finance report and reconciliation, invalid range, liabilities labelled, phone width, no page errors) | 10 / 10 |
| Browser D1–D5 scenarios | passed at their own checkpoints (recorded above); **not re-run at `8a13a05`** |

### Deployment compatibility

- **Migrations.** There are eight additive migrations. No existing column changes meaning, and no existing row is rewritten. The upgrade has been verified against production-shaped data from `e0a2c4e6f8b0`.
- **Release order.** Back up the database, run `flask db upgrade`, then deploy the backend and frontend together.
- **Configuration.** There are no new required environment variables. The optional ones keep their safe defaults:
  - `COMMERCE_REPORTING_TIMEZONE`, default UTC;
  - `FINANCE_REQUIRE_SEPARATE_APPROVER`, default off;
  - `AFFILIATE_REVIEW_HOURLY_THRESHOLD`, default 20.
- **Unchanged:** Paystack settings and existing prices.
- **Nginx or CSP:** no change was needed.
- **Existing behaviour** stays as it is while every flag is off:
  - memberships, Circle, Lifetime, resources and WSF courses;
  - Think Positive Always and Reflect on God's Word.

### Activation requirements (all switches are off)

| Switch | Needs before turning on |
|---|---|
| `partnerCheckout` | O7, O7a–O7c (merchant role, Paystack's written position, tax advice); an approved, active agreement per partner; published Refund policy (O16/O20) |
| `partnerPublishing` | O9 limits; staff reviewer capacity |
| `partnerPayouts` | O18, O19; O25 recommended |
| `bundles` / `discountCodes` | O11 amounts; O30, O31, O33 |
| `affiliateProgram` / `affiliatePayouts` | O12 per-agreement rates; O34 privacy review; O35 thresholds |
| `sponsoredDiscounts` | O12a each sponsor's terms; O37 |
| `partnerBundles`, `partnerPromotions` | blocked in code until O29 / O32 are decided and implemented |

### Owner decisions

Every decision from O7 to O37 in the register above is **still open**. None was assumed. No percentage, amount, legal agreement, tax rule or retention period was invented.

### Limitations

- **Reporting periods** use UTC dates (O24).
- **Provider fees.** WSF's own provider fees are unknown to the platform, so they are not estimated.
- **Reconciliation** runs on request and has no pagination.
- **Sponsorships.** There is no seat or scholarship management beyond the code's limits. Path sponsorships show on the path page only.
- **Partner bundles and partner discounts** are not possible (O29, O32).
- **Automated payouts** have not been built (O13).
- **Statement reruns.** A statement for a period cannot be re-issued after finalisation. A correction appears in the next period.
- **Browser scenarios** for D1–D5 were not repeated at the final commit.

### Rollback

- **Before any Batch D feature is switched on,** deploy the previous commit, then run `flask db downgrade e0a2c4e6f8b0`. The Batch D tables are empty, so the downgrade succeeds.
- **After any sale, payout, review, redemption, commission or activated sponsorship exists,** each downgrade **refuses** with a clear message. In that case:
  1. Turn the switches off, which stops new activity immediately without a deploy.
  2. Keep the schema.
  3. If a rollback is really needed, restore the pre-upgrade backup. Never drop financial history.

### Batch E instructions

- **Do not start Batch E without the owner.**
- **Carry forward:**
  - every item in "Batch C checkpoint → Carried to Batch E";
  - the technical-debt table;
  - production browser acceptance for Batches A–C, which is still outstanding.
- **Add from Batch D:**
  - a production schema comparison before deploying the eight migrations (drift 17 pre-existing);
  - production browser acceptance of the Studio commerce screens (Finance: Overview, Sales, Settlements, Reconciliation; Settings → Payments → Commerce activation) with every switch off;
  - re-running the simplified Batch D browser scenarios (`e2e_ds.js`, `e2e_d1.js`, `e2e_d2.js`, `e2e_d3.js`, `e2e_d4.js`, `e2e_d5.js`) at the deployed commit;
  - a decision on scheduled reconciliation;
  - an accessibility review of the partner portal and the Finance screens with a screen reader;
  - the `ResourceDownloadToken` entitlement re-check (already listed);
  - an external review before activation of the referral consent flow (O34);
  - confirmation that `flask seed-roles` ran after the Batch D upgrade;
  - nothing from the removed ledger, payout or statement design is to be reintroduced without a new owner decision.

## Batch C progress

Batch C started 6 December 2026 from `e47b908` (the deployed commit). Subphases are committed one at a time.

### C1 Legal technology inventory: complete

- **Extended, not duplicated:** `backend/app/services/legal_audit.py` and `flask legal-pages-audit`.
  - Every browser technology now has `location`, `activation` and `withdrawal`.
  - New entries: embedded audio players (Spotify, SoundCloud, Apple Podcasts; Preferences, click-to-load) and protected learning files/audio links (essential; no browser storage).
  - New `EMBED_PROVIDERS` (4 video, 3 audio), tested against the CSP `frame-src` and the backend embed builders.
  - New `SERVER_SIDE_RECORDS`: 16 server-side records (learning, purchases, privacy, newsletter, consent records), each with model, purpose, creation, retention, learner control, deletion, provider and privacy. They are kept separate from cookies.
- **Consent verification** (reading code; existing tests in `consent`, `videoConsent`, `audioEmbed`, `ga4`, `marketing`, `consentSync`):
  - optional trackers load only when configured **and** consented;
  - the GPC Marketing lock, separate Analytics and Marketing, and withdrawal all behave as documented.
  - New `frontend/src/utils/consentScope.test.js` pins the modules that read consent, and proves newsletter, checkout, purchases, learning and sign-in never depend on it.
- **Defects fixed:**
  1. Expired `learning_material_tokens` (hash, user, file) were never deleted. They are now removed 30 days after expiry by the daily retention job, like guest-checkout tokens.
  2. An assessment attempt *abandoned* because the questions changed kept the learner's autosaved answers indefinitely, although they are never graded or shown again. They are now cleared, as on submit and expiry.
- **No tracking provider was activated**, no retention period invented for educational records, and no provider cookie durations listed.
- **Tests:**
  - `test_legal_audit.py`: 16 tests, 5 new;
  - new `test_learning_privacy_batch_c.py`;
  - `consentScope.test.js`: 3 tests.

### C2 Learning privacy, retention and account deletion: complete

- Audited every LE 1–8 learner table, the export (`build_export`), the account-deletion foreign keys, and certificate verification after deletion. All are recorded in the new `LEARNING_PRIVACY_AND_RETENTION.md`.
- **No new retention policy and no automatic purge** of educational records. The grace periods are unchanged. Recommendations for O5 are listed in that document, section 5.
- **Defects fixed:** the two from C1 (material-link cleanup; abandoned-attempt answers).
  - No other export leak found: answer keys, explanations, protected paths, token hashes, reviewer identity and other learners' data are absent.
  - No orphaned rows after deletion.
- **New tests** in `test_learning_privacy_batch_c.py`:
  - export completeness and no leaks, with two learners;
  - deletion leaves no Learning orphans, ends verification only for the deleted learner, and keeps course files;
  - plus the two C1 regression tests.
- **New owner question (O5):** whether per-question right/wrong flags stay in the export for "score only" courses.

### C3 Postal address and email compliance visibility: complete

- **New `backend/app/services/email_compliance.py`:** one source for:
  - whether the address is set (whitespace is not an address);
  - which workflows depend on it: marketing, meaning WSF Weekly issues and any subscriber export used for a marketing send;
  - which emails never wait for it: the transactional list.
- **New endpoints:**
  - `GET /api/v1/newsletter/compliance` (newsletter manage or export permission);
  - the newsletter overview now includes `compliance`.
- `legal-pages-audit` names the dependent workflows.
- **Studio** (`PostalAddressNotice`):
  - **Settings → Site Identity:**
    - a **Set / Not set** badge driven by the *saved* value;
    - a "What depends on this address" box;
    - `/admin/settings#postal-address` opens the field focused.
  - **Warning with a direct link** on the newsletter overview, the issue's Delivery/export section and the subscriber export page.
- **Kept as before:**
  - Nothing is blocked: transactional email (password reset, verification, receipts, access links, enrolment and registration confirmations, newsletter confirmation) sends with the address left out of the footer.
  - Optional email still refuses to build without an unsubscribe link and one-click header (test).
  - Double opt-in and suppression are unchanged (existing `test_newsletter_doi`, `test_newsletter_integrity`).
- **Not done (by design):**
  - no address, registration number or legal name invented;
  - production settings untouched;
  - no claim that a set field means compliance.
- **Tests:**
  - `test_email_compliance_batch_c.py` (4);
  - browser `e2e_c3.js` 12/12 on the local seed server: overview, issue export and subscriber warnings; link → focused field; the badge follows only the saved value; the warning disappears once set; fixture restored.

### C4 Legal page presentation: complete

- **Public layout:** `LegalPageLayout` + `utils/legalDocument.js` (details in the new `STUDIO_LEGAL_PAGES.md`).
  - Contents list of H2 and H3; the current section is marked (`aria-current`); a collapsible list on phones.
  - Unique, stable anchors for H2–H4, keyed by block index.
  - Deep links (`/privacy#…`) now scroll once the content has loaded.
  - **Effective date** and **Last reviewed** shown separately; the public payload gains the date-only `last_reviewed_on`, never the reviewer.
  - No hero image; a "Back to top" link that returns focus to the H1; print styling that hides the site's chrome.
  - A general page with an effective date uses the same layout, so additional policies need no new routes.
- **Defects fixed:**
  - Deep links to a section did not scroll (the content arrived after the browser's hash jump).
  - An empty heading block shifted every later anchor by one (the old cursor-based mapping).
  - The effective date was labelled "Last updated", easily read as "last modified".
- **Editor:** "Policy dates & review" now spells out which dates are public, shows **Last modified (saved)** (not public), and calls the field "Effective date". The Batch A/B protections are unchanged (Batch A browser suite 42/42, B1 8/8).
- **Evaluation:** additional policies as general pages, and where policy links belong, are in `STUDIO_LEGAL_PAGES.md` §4–5. No legal wording was written, and no link was added to payment screens (owner decision).
- **Tests:**
  - `legalDocument.test.js` (5, including a 106-block policy with duplicate and empty headings);
  - backend `test_public_page_shows_review_date_only_never_reviewer`;
  - browser `e2e_c4.js` 18/18: Cookies at 70 blocks and Editorial Policy at 106 blocks, desktop and 390px mobile, deep link, keyboard, Back to top, print, no horizontal scroll, no hero. The fixtures were restored afterwards.

### C5 Large curriculum management: complete

- **Outline** (`AdminLearningProgramEditor.jsx` + `utils/curriculumOutline.js`):
  - collapsible modules and lessons; Expand all / Collapse all lessons;
  - numbering (1.1 … 9.8) and per-module lesson counts;
  - module and program duration totals, with "N without a duration";
  - per-lesson indicators: needs attention (no title, no content, no video/article/resource/link, file not chosen), quiz, knowledge checks, assignment, files, audio, video, free preview;
  - per-module attention count and assessment question count;
  - search plus filters: needs attention, assessed, assignments, files/audio, preview.
- **Performance:**
  - A course with more than 8 lessons opens collapsed. Collapsed lessons mount no editors.
  - Unsaved content lives in the course editor state, so collapsing never loses it.
  - New lessons open expanded and stay open after their first save, under their new id.
- **Defect fixed:** modules and lessons used **position keys**. Reordering left an open lesson's editor-internal state (Preview tab, block editor state) on the wrong lesson. Keys are now the database id, or a client-only `_uid` for unsaved items. The uid is never sent, because the payload is an explicit field list (test).
- **Accessible reordering:** buttons named "Move lesson 3.4 "Title" up"; each move is announced in a polite live region. Reordering is paused while a search or filter is active.
- **Persistence unchanged:** the same `PUT …/curriculum`, curriculum version hash and row lock, and removal confirmation. Browser runs at **24, 40 and 72 lessons** confirm the saved order, the **same lesson ids (nothing recreated)**, content and knowledge checks intact. Batch B4 curriculum conflict/guard script: 11/11 (it now presses Expand all first).
- **Tests:** `curriculumOutline.test.js` (5); browser `e2e_c5.js` 38/38 (isolated local courses only).
- **Not done:** drag-and-drop (buttons only, by design for accessibility) and moving a lesson to another module (the server matches a lesson only within its own module, so a move would recreate it and drop learner progress; needs a server change, carried to Batch E).

### C6 Structured import and export: complete

Guide: `STUDIO_CONTENT_IMPORT_GUIDE.md`, with 7 samples in `docs/studio-import-samples/` and a reusable drafting prompt. No paid AI service, no new dependency.

**Workflow everywhere:** paste or upload → check (summary first) → preview and fix → apply to the **unsaved draft** → the editor's normal **Save** → **Publish** separately.

- **C6a Markdown** (`services/content_markdown.py`, `POST /api/v1/studio/markdown/import|export`; `components/cms/MarkdownImportExport.jsx`):
  - in the Page, Article and Lesson editors;
  - conversion only, nothing stored server-side; permission is the editor's own (`pages.manage`, the article permissions, `learning.manage`);
  - limits first (200,000 characters, 400 blocks), then Studio limits (`block_problems`), unsafe-content checks, then the real sanitiser;
  - every unsupported element (tables, images, HTML, code, nested lists, unsafe links, front matter) is reported with its line and "converted" or "not imported";
  - append, or replace after a confirmation;
  - the first H1 is a title suggestion only;
  - lesson blocks via `:::` containers and `wsf-block` JSON fences;
  - export round-trips exactly (tested); answers only when asked, and only for lessons.
- **C6b course JSON** (`services/program_import.py`; `/learning/admin/programs/import[/validate]`, `/learning/admin/programs/<id>/import/validate`; pages `AdminLearningImport.jsx` and `CurriculumJsonTools.jsx`):
  - format `wsf-program` v1;
  - errors name the course, module, lesson, block, assessment or question, and the field;
  - commercial, access, publish and identity fields are reported as not imported; any other unknown field is an error;
  - **new course:** validated, then run once through the real create and curriculum code inside a rolled-back transaction; created as a **draft** in one transaction, audited (`learning.import`);
  - **existing course:** never written by the import. It returns the curriculum and a **diff** (kept/added/removed, learner progress on removals, confirmation), and the editor's normal Save does the write. Ids are kept; foreign ids are dropped and their items added as new, never reattached.
- **Refactor:** the curriculum PUT body moved unchanged into `_apply_curriculum(program, data)` so import and save share one code path (all learning suites pass).
- **Files never claimed:** a material or uploaded-audio block keeps its file only when the file belongs to this course. Otherwise it becomes a "File to add: …" Callout (`importPlaceholder`, the only accepted values are `file` and `audio`). Placeholders are counted, flagged in the outline, and **block publishing** (`_validate_for_publish`).
- **C6c exports:** course JSON (`GET …/<id>/export`, audited `learning.export`) and Markdown.
  - Neither contains learner data, prices, products, access settings, file paths or tokens. Files are referenced by id and display name.
  - Answers (correct flags, explanations) are included only on request; course JSON export also requires `learning.manage`.
- **Tests:**
  - `tests/test_content_import_batch_c.py`: 17 tests, all 7 samples included;
  - `contentImport.test.js` (5) and a C6 case in `curriculumOutline.test.js`;
  - browser `e2e_c6.js` 28/28 (page Markdown replace/append/escape/focus/export with no server write; course import errors, stale-check guard, draft creation; lesson Markdown; export → edit → diff → confirm → save keeping ids; phone width);
  - learning and content suites 394 passed.
- **Not done:**
  - images and tables in Markdown (reported, by design);
  - `.docx` import;
  - moving lessons across modules by import (a new lesson there; Batch E with C5);
  - importing course details or the final assessment into an *existing* course (curriculum only, stated in the dialog).

### C7 Course creation efficiency: complete

- **In the curriculum editor** (`utils/curriculumDuplicate.js`, tested), every action changes only the **unsaved** draft; Save curriculum creates the rows:
  - **Duplicate lesson** and **Duplicate module** (with its lessons and module assessment);
  - **Add N empty lessons** (1–20, titled "Lesson 5", "Lesson 6"… so the curriculum saves at once);
  - **Duplicate block** in every block editor (pages, articles and lessons).
- **What a copy gets:**
  - no database id, and a client uid, so the server creates new rows; originals keep theirs (browser-verified);
  - new ids for quiz, assignment, video and audio blocks, so attempts and submissions never attach to the copy;
  - free preview off, and file/audio blocks not public: **no access granted**;
  - the same references to this course's files, articles and resources (legitimate references; material usage and in-use delete protection already count them once saved).
  - Learner records are separate tables and are never part of a draft.
- **Duplicate course** (`POST /learning/admin/programs/<id>/duplicate`, audited `learning.duplicate`; button in the course editor with a confirmation saying what is and is not copied):
  - built on the C6 export → validate → real create path, in one transaction, as a **draft** titled "… (copy)" with a new slug;
  - **copies** text, curriculum, assessments (with answers), topics, instructors, organisation and cover;
  - **never copies** learners, progress, attempts, submissions, certificates, purchases, product or prices, access, checkout, Circle or lifetime settings, certificate settings, completion rules, events, featured, SEO or protected files. Files arrive as placeholders that block publishing.
  - **Assessment:** safe and useful, because it reuses the validated import path and copies no entitlement.
- **Templates** (`utils/courseTemplates.js`, tested; "Import a course" page): five optional **empty structures**: text-based, mixed-media, masterclass, learning series, comprehensive program.
  - Bracketed titles to replace; no generated content and no empty assessments; existing program types only.
  - They fill the editable import box, so lesson counts are never fixed. All five validate (browser).
- **Resource management review:**
  - existing and kept: per-course material list with "used in" lessons, in-use delete refusal (409), short-lived protected links, several video and audio blocks per lesson, the Media Library picker;
  - added: unresolved files and import placeholders flagged on the lesson row (C5/C6);
  - the Learning media contract (omitted keeps, `null` clears: lesson thumbnail, course cover) is unchanged, and imports and copies follow it.
  - **Finding carried to Batch E:** the Resource, Product, Article, Event, Person, Author, Organisation, Job, Opportunity and Newsletter-issue APIs clear a cover/photo/logo when the field is **omitted** (`data.get(...)`), and Resource/Product galleries are emptied when `galleryMediaIds` is omitted. The Studio editors always send these fields, so nothing is lost through the Studio today. Only partial API clients are affected. Changing it needs each editor to send an explicit `null` on removal (for example Resources sends `undefined` today), so it is a coordinated change, not a C7 one.
- **Tests:**
  - `curriculumDuplicate.test.js` (4) and `courseTemplates.test.js` (1);
  - backend `test_duplicate_course_copies_content_never_learners_or_commerce`;
  - browser `e2e_c7.js` 20/20;
  - C5 38/38, C6 28/28 and B4 11/11 re-run.

### C8 Testing and verification: complete

All runs are local (seed server `wsf_flash` and the test databases). No production course, page or setting was touched.

- **Defect found and fixed in C8:** exported course JSON and Markdown dropped the Media Library reference of image blocks (`media`), so an exported and re-imported image block lost its picture. The export now keeps the reference.
  - Imports check every Media Library reference. One that does not exist is an **error** (field `media`) naming the lesson and block, never silently dropped.
  - Protected course files remain separate: they are matched to *this* course only, otherwise they become placeholders (C6).
- **New backend tests** (`test_content_import_batch_c.py`, now 22): image references kept on export and re-checked on import; duplicate course titles get unique slugs; a 72-lesson course imports in one transaction; size, count and missing-field limits.
- **Import coverage** (backend + browser): valid and invalid JSON, unsupported `version`, missing and over-limit fields, unknown fields, unsupported blocks, unsafe HTML and `javascript:` links, invalid questions (fewer than two options, no correct answer), duplicate slugs, missing media, another course's protected files (placeholder, never reattached), append and replace with confirmation, draft-only creation, rollback on failure (dry run in a rolled-back transaction; a failed create leaves no rows), 72-lesson import, export → re-import, persistence after save, refresh and reopen.
- **Large curriculum** (`e2e_c5.js` 38/38 at 24, 40 and 72 lessons; new `e2e_c8.js` 13/13 on a *published* 72-lesson local course):
  - duplicate module and lesson, then save: originals keep their ids, copies are new rows;
  - the course stays **published** after a curriculum save;
  - draft recovery after a reload; a failed save (simulated 500) keeps the draft and says so;
  - a concurrent edit gives the conflict dialog, then "keep mine" saves;
  - assessments kept; leaving with unsaved changes asks first;
  - page Markdown import persists after save and reload.
- **Browser regression** (12 scripts, pages reset before each): Batch A 42/42, B1 8/8, B2 10/10, B4 11/11, B4b 16/16, B4c 7/7, C3 12/12, C4 18/18, C5 38/38, C6 28/28, C7 20/20, C8 13/13. These cover page, article, course and newsletter editing, navigation guards, revisions, concurrency, validation, failed saves and auth interruption.
  - **Test fix, not a product defect:** C4 assumed the Cookie Policy had never been reviewed, but the Batch A script marks it reviewed when run first. The check now compares with the page's `last_reviewed_on`.
- **Frontend:** unit tests 371/371 (`node --test`); lint 65 warnings, 0 errors (baseline unchanged); `vite build` OK (the existing chunk-size warning only).
- **Backend:** `test_content_import_batch_c.py` 22 passed; learning and content suites 394 passed after C6. The full backend regression is reported under "Batch C final verification" below.
- **Migrations:** none in Batch C. Models and `migrations/` are unchanged since Learning Expansion Phase 7 (`8ae55ae`); head stays `e0a2c4e6f8b0`. `flask db upgrade` on a fresh database succeeds.
  - `flask db check` reports **pre-existing** autogenerate drift: index differences on `status` columns, `ix_articles_search_vector`, the pages key/slug unique constraint vs index, and `partnership_notes`, `resource_leads` and `sponsor_placements` indexes.
  - This predates Batch C (no model or migration change since `8ae55ae`). It is recorded for Batch E and **no migration was created**.

## Batch C final verification (checkpoint)

Run after `90b2ead` on 6 December 2026. Everything below is local; nothing touched production.

### 1. Full backend regression at `90b2ead`

| Shard | Passed | Failed |
|---|---|---|
| 1 | 687 | 0 |
| 2 | 954 | 0 |
| 3 | 1,067 | 0 |
| 4 | 903 | 1 |
| 5 | 806 | 0 |
| **Total** | **4,418 of 4,419 collected** | **1** (0 skipped, 0 errors) |

- **Baseline reconciliation.** The Batch A/B checkpoint run collected 4,372 tests: 4,371 passed and 1 failed (`test_circle_payment_activation::…future_end_date`, the date-dependent fixture). That fixture was then corrected, and a targeted rerun passed 2,880. This run collected 4,419: the same 4,372 plus 47 new Batch C tests. **The Circle renewal test passed** in shard 3 on the current code, so it is not treated as an expected failure.
- **The one failure was a genuine Batch C regression**, now fixed: `test_general_page_shell.py::test_classes_exist_in_react_source`. C4 changed the policy-page `<h1>` classes in `InstitutionalPageHero.jsx`, so they no longer matched the server prerender (`prerender.py _PAGE_H1`). That mismatch causes a visible jump when React takes over. The visual class string is restored byte for byte; the two behaviour-only classes (`scroll-mt-28`, `focus:outline-none`) are added only for the legal-page focus target. The test is unchanged.
- **Related first-paint defect fixed:** since C4, a general page *with an effective date* renders as a policy document without its hero image, but the server still preloaded and prerendered the hero. The server now omits both for such pages (`spa_shell.py`; new test `test_policy_general_page_has_no_hero_in_first_paint`, proven to fail without the fix).
- **Infrastructure:** none during the full run. Afterwards a worker restart stopped PostgreSQL; it recovered with all test databases intact. One stray test process from the interrupted run was killed before the targeted rerun, which was then run cleanly.
- **Targeted rerun after the final changes** (51 files: Learning, content import, Resources, media, pages, prerender/SPA shell, legal, Studio), at `e31478c`: **1,057 passed, 0 failed, 0 skipped, 0 errors** (306 + 150 + 201 + 185 + 215).

### 2. Structured import safety (verified)

| Requirement | Result |
|---|---|
| Markdown and JSON validated against existing schemas | yes: the real block sanitiser, Studio limits, `LearningProgramInputSchema`, `LearningCurriculumInputSchema`, question rules |
| Unsupported elements reported | yes, with line numbers (tested for front matter, tables, images, HTML, code, unsafe links, nested lists, deep headings) |
| No silent truncation | over-limit content is refused, never cut; **fixed:** a misspelt assessment, question or option field (e.g. `explaination`) was silently dropped by the sanitiser and is now an error naming its place |
| Preview never publishes | yes: Markdown changes only the unsaved draft; new courses are drafts; existing courses are written only by the editor's Save |
| Failed imports leave no records | yes (tested: counts unchanged after invalid imports and after every dry run) |
| Dry-run side effects | none: the create path flushes and is rolled back; it sends no email, makes no outbound request (IndexNow, Paystack and others), writes no audit row and no file (new test patches SMTP, `requests`, `urlopen` and `send_email` to fail if called). The only listener is a key-share row lock on referenced Media rows, released on rollback. PostgreSQL sequence numbers used by the dry run are not returned, so ids can skip (harmless) |
| Unauthorised media | another course's protected files become placeholders (never claimed); Media Library ids that do not exist are errors |
| Media survives round trips | yes (C8 fix; tested) |
| Answers restricted | exports omit answers unless requested by `learning.manage` staff; course exports audited |
| Learner progress and attempt history | an import never writes learner tables; existing courses save through the progress guard; lesson ids are kept |
| **Existing-course import with fields left out** | **fixed:** a lesson matched by id whose `content` was left out was emptied in the draft. Now left out means kept (content, summary, links, transcript, captions; module assessment), with a notice; an explicit empty value still clears |
| Commercial settings | never imported (reported); new courses get the defaults of a hand-made course and must be reviewed before publishing |
| Roles and permissions | no import path touches users, roles or permissions (tested) |
| Unresolved material references | "File to add" placeholders, counted, flagged on the lesson, block publishing |

**Request size:** the importer refuses a request over 2 MB (`MAX_JSON_BYTES`, 413 before parsing); Flask's `MAX_CONTENT_LENGTH` and Nginx's general `client_max_body_size 12m` are both higher. Detailed 24-, 40- and 72-lesson programmes (about 1,000 words per lesson, quizzes, knowledge checks, module and final assessments) measure 0.22, 0.37 and 0.67 MB and import correctly (72 lessons in about 5 s, nothing truncated, answers stored). About 200 such lessons fit. Larger courses use the two-step workflow (structure JSON, then per-lesson Markdown), now documented in the guide.

### 3. Course duplication (verified)

New id and unique slug; draft; no enrolments, progress, attempts, submissions, certificates or purchases (no product); default access and lifetime settings (not inherited); content, Media Library and own-course references kept; protected files as placeholders; new module and lesson rows, so learner records cannot attach. The test now also covers submissions, lifetime access and module ids. Module, lesson and block duplication is unsaved-draft only, under the leave guard and the curriculum conflict check (browser C7 and C8).

### 4. Privacy and retention (verified)

- **Exact trigger for clearing autosaved answers:** an *open* attempt whose question set changed since it started (`version_hash` differs) is marked `abandoned`, and its `draft_answers` are cleared, when the learner next **starts** that assessment (`learning_quizzes.start_session`) or **submits** it (`submit_session`). This is the only abandon path; final-assessment submits go through the same function.
- An unchanged open attempt resumes with its answers; an expired attempt is still graded from answers saved in time; submitted attempts and their scores are untouched (new test `test_abandon_cleanup_never_touches_resume_or_completed_history`). No retention period was introduced.
- **Expired material links** (`learning_material_tokens`, hashes only) are deleted 30 days after expiry by the existing daily retention engine (`run_retention_if_due`, called by the existing scheduled `flask publish-due-content` timer, `womenshapingfutures-publish.service`; no new job). The 30-day grace matches guest-checkout links; access lives on the enrolment, so nothing a learner can use is removed.
- **No automatic deletion of educational records** was added. Long-term retention stays owner decision O5.

### 5. Resource media contract (implemented at this checkpoint)

C7 recorded that the Resource API cleared media when the field was omitted. That is now fixed for **Resources**:

- `coverMediaId` omitted keeps the cover; `null` clears it.
- `galleryMediaIds` omitted keeps the gallery; `[]` clears it; an unknown id is refused (404) and changes nothing.
- A partial update leaves unrelated media alone.
- The Resource editor now sends `coverMediaId: null` when the cover is removed (it previously relied on omission meaning clear).
- Media still used by a Resource cannot be deleted (409).

Tests: `test_resource_media_contract_batch_c.py` (2), plus browser `e2e_res_media.js` 5/5: save another field keeps cover and gallery; Remove then Save clears the cover and keeps the gallery; reload shows no cover.

**Deploy backend and frontend together.** A new backend with an old frontend would keep a cover the editor removed: a Studio tab left open across the deployment should be reloaded before editing Resources. An old backend with the new frontend behaves as before.

Product, Article, Event, Person, Author, Organisation, Job, Opportunity and Newsletter-issue media fields are **unchanged** and stay on the Batch E list.

### 6. Documentation

- `STUDIO_CONTENT_IMPORT_GUIDE.md`: required/optional fields table, block types by target, media-reference conventions, request size and measured course sizes, the large-course workflow, "left out means kept", the stricter unknown-field rule, known limitations. `backend/tests/test_import_guide_examples.py` (14 tests) checks the guide's schema reference, limits, every Markdown construct, the question example, the drafting prompt's blocks, the ignored-field list and the error-path example against the importer.
- Also updated: `LEGAL_FACTS_SHEET.md`, `STUDIO_CONTENT_LIMITS.md`, `STUDIO_EDITOR_SAFETY.md`, `STUDIO_LEARNING_ASSESSMENTS.md`, `STUDIO_LEARNING_MEDIA.md`.

### 7. Frontend and browser at the final state

- Unit tests 372/372; lint 65 warnings, 0 errors (baseline); build OK.
- Browser at `e31478c` (13 scripts, pages reset before each): Batch A 42/42, B1 8/8, B2 10/10, B4 11/11, B4b 16/16, B4c 7/7, C3 12/12, C4 18/18, C5 38/38, C6 28/28, C7 20/20, C8 13/13, Resource media 5/5: **228/228**.

## Batch C checkpoint

**Batch C is complete and tested on the development branch. It is not deployed.** Batch D has not been started.

### What Batch C delivers

| Sub | Delivered |
|---|---|
| C1 | Legal technology inventory: audio embeds, protected learning files, 16 server-side records, consent scope tests; expired material links purged; abandoned-attempt answers cleared |
| C2 | `LEARNING_PRIVACY_AND_RETENTION.md`; export and deletion verified with tests; O5 recommendations only (no retention period invented) |
| C3 | Postal-address status, dependent workflows and warnings in Settings, newsletter overview, issue export and subscriber export; nothing blocked, nothing invented |
| C4 | Legal page layout: contents list, stable anchors, deep links, Effective date vs Last reviewed, print, mobile; `STUDIO_LEGAL_PAGES.md` |
| C5 | Large-curriculum outline: collapse, numbering, totals, attention flags, search and filters, stable keys, accessible reordering |
| C6 | Markdown import/export (pages, articles, lessons); `wsf-program` v1 course JSON import (new draft or into an existing course's draft) and export; guide, 7 samples, drafting prompt |
| C7 | Duplicate block, lesson, module and course; add several empty lessons; five empty course templates |
| C8 | Full verification above; export media-reference defect fixed |

### Import schema (summary; full reference in `STUDIO_CONTENT_IMPORT_GUIDE.md`)

- `{"format": "wsf-program", "version": 1, "program": {"title", …, "finalAssessment"?}, "modules": [{"id"?, "title", "description"?, "assessment"?, "lessons": [{"id"?, "title", "lessonType"?, "summary"?, "durationMinutes"?, "content" | "markdown", …}]}]}`. Required and optional fields per object are tabled in the guide.
- Limits: 2 MB, 60 modules, 400 lessons, 200 blocks per lesson; the Studio's field and block limits apply.
- Never imported (reported): prices, products, access, Circle/lifetime, publishing status, featured, SEO, instructors, organisation, certificates, completion rules, ids from another course.
- Markdown: 200,000 characters, 400 blocks; `:::` containers and `wsf-block` fences for lesson blocks.

### Security review of Batch C

- Imports execute nothing: Markdown is parsed to blocks, HTML is stripped and reported, links pass `safe_link_url`, and every block goes through `sanitize_editor_blocks`.
- Imports cannot change roles, payments, entitlements, other courses, publish status, learner progress or attempts. A new course is always a draft. An existing course is changed only by the editor's normal save, with its version check and learner-progress guard.
- Protected files are never claimed across courses. Placeholders block publishing.
- Exports contain no learner data, tokens or file paths. Answers are included only on request, by staff with `learning.manage`, and course exports are audited.
- Duplication grants no access: preview off, files not public, new quiz/assignment/video/audio ids.
- No new public endpoint. The Studio endpoints need the editor's own permission.

### Deployment readiness

| Item | Batch C |
|---|---|
| Database migration head | `e0a2c4e6f8b0` (unchanged since LE Phase 7, `8ae55ae`) |
| New migrations | **none**; `flask db upgrade` on a fresh database succeeds |
| Model/schema drift | `flask db check` reports index/constraint drift that **predates Batch C** (no model or migration change since `8ae55ae`); recorded for Batch E, no migration created |
| Python dependencies | none added or changed (`requirements*.txt` untouched) |
| Node dependencies | none added or changed (`package.json` / lockfile untouched) |
| Environment variables | none added |
| Nginx | none needed: imports are normal POSTs of at most 2 MB, below the general `client_max_body_size 12m` in `deploy/nginx/womenshapingfutures.conf.example`. The O1 material-upload block from LE 4/5 is unchanged and still to confirm |
| CSP | no change: no new origin; C1 verified the existing `frame-src` covers every embed provider |
| Scheduled jobs | none added. The existing daily retention engine (run by `flask publish-due-content`, `womenshapingfutures-publish.service`) gains one rule: expired learning-material links deleted 30 days after expiry (counts only, no personal data in logs) |
| Backend/frontend compatibility | **deploy together.** New screens call new endpoints; the Resource editor relies on the new media contract (an old frontend on the new backend would keep a removed Resource cover, so reload open Studio tabs after deploying). An older backend with the new frontend degrades safely: the legal page hides "Last reviewed" without `last_reviewed_on` |
| Rollback | redeploy the previous commit (`e47b908`) for backend and frontend together. No data migration to undo. Data created meanwhile stays valid for the old code: imported or duplicated courses are ordinary draft courses, import placeholders are ordinary Callout blocks (the old code simply does not block publishing on them), and deleted expired material tokens were unusable anyway |

**Verdict: Batch C can be deployed on its own, separately from Batches D and E.** It has no schema change, no dependency or configuration change, and no commercial behaviour change. It must ship as one backend + frontend release, followed by the production browser acceptance below.

After deployment, the owner runs the production browser acceptance:
- legal pages on desktop and phone (contents list, deep link, Effective date / Last reviewed);
- Settings → Site Identity postal-address badge;
- one Markdown import into a draft page, *without saving*;
- one course import into a throwaway draft course, deleted afterwards;
- one Resource: remove and restore its cover, checking each save.

### Owner decisions raised or refined in Batch C

- **O5** retention: the four recommendations in `LEARNING_PRIVACY_AND_RETENTION.md` §5, including whether per-question right/wrong flags appear in the export for "score only" courses.
- **O15** postal address: set it in Settings → Site Identity before the next WSF Weekly send (the Studio now shows what depends on it).
- **O16** legal wording: includes the missing Refund and Cancellation policy (`STUDIO_LEGAL_PAGES.md` §4).
- **O17 (new)** Terms, Membership Terms and Refund links next to the Circle and Lifetime payment buttons. This changes payment screens, so it was not done (`STUDIO_LEGAL_PAGES.md` §5).

### Carried to Batch E (outcome of each: "Batch E final report")

- Concurrency version gaps on association-only saves and on short records.
- An unsaved-changes guard for the Settings editor.
- `ResourceDownloadToken` entitlement revalidation at redemption.
- Accessibility, including Learning editor label links and the Resource editor's `Field` labels (e.g. Subtitle has no linked label; found at the Batch C checkpoint).
- Final platform-wide security verification, protected resource and learning content verification, and the comprehensive regression and production handover (see the HB-E roadmap row).
- Frontend bundle optimisation (the existing chunk-size warning).
- Premium video protection (O14) and assignment file submissions (O3).
- Assessment and assignment retention (O5).
- **Media contract outside Learning and Resources** (C7 finding): Product, Article, Event, Person, Author, Organisation, Job, Opportunity and Newsletter-issue APIs still clear media when the field is omitted. Resources were fixed at the Batch C checkpoint.
- **Moving a lesson to another module** without losing learner progress (C5, C6).
- **`flask db check` autogenerate drift** (C8): reconcile indexes and constraints in one reviewed migration, with a production schema comparison first.
- Data-router assessment for browser Back; full production readiness and handover.

## Known limitations after Batch A

- **Browser Back** can't be intercepted under `<BrowserRouter>`. The page is left, but the per-tab safety copy is offered on return. A full fix would mean moving to a data router (`createBrowserRouter`), a wider change deferred to Batch E only if justified.
- **The safety copy is per tab.** A different tab or browser won't see it; closing the tab ends it. That's deliberate, for confidentiality on shared computers.
- **Conflict comparison** shows that a newer version exists, but not a side-by-side diff yet. Revision view (Batch B) adds inspection.
- *(Superseded by the Batch B coverage matrix.)* Only the page editor and the Learning Program metadata form had these protections after Batch A.

## Migration and deployment considerations (Batch A)

- **No database migration, no new dependency, no environment variable, no Nginx or CSP change.**
- Backend and frontend must be deployed together. An older frontend still works with the new backend; the new frontend sends a field the old backend would reject with 422.

## Continuation instructions

**Batch C is deployed (6 Dec 2026, `adccb22`). Batch D (D0–D7) is complete on the branch, simplified with the owner's approval, tested and pushed, and NOT deployed.** Every commercial switch is off. Production browser acceptance for Batches A–C is still outstanding (deferred by the owner) and must not be marked done.

**Next: owner review of Batch D, then Batch E. Do not begin Batch E without the owner's go-ahead.**
- **Start with "Batch D simplification"**, then "Batch D final report" (history). Together they hold:
  - the commits and migration head `d6b3d5f7a9c1`;
  - test results, the permission matrix and the activation requirements;
  - rollback and the Batch E additions.
- **Deploying Batch D is a separate owner action:**
  1. Back up the database.
  2. Run `flask db upgrade` (eight additive migrations from `e0a2c4e6f8b0`, head `d6b3d5f7a9c1`), then `flask seed-roles`.
  3. Deploy the backend and frontend together.
  4. Leave every switch off.
- **Switching on any revenue stream** needs the owner decisions listed under "Activation requirements". No percentage, amount, legal agreement, tax rule or retention period may be invented.
- **Local tooling:**
  - The D1 test helpers are in `backend/tests/batch_d_helpers.py`.
  - The migration round trip is `scratchpad/mig_test.sh` with `mig_seed.py`. Recreate it from the D1 checkpoint notes if the scratchpad is gone.
  - The simplified Finance browser scenario is `scratchpad/hard/e2e_ds.js` (fixture `seed_ds.py`), run against `serve_hard.py` started from `backend/` on a freshly created `wsf_flash` database (`e2e_d7.js` is superseded).

1. **Batch C deployment is done.** Its production browser acceptance (and A + B's) remains an explicit owner task.
2. **Batch D = original Learning Expansion Phases 9–12** (complete, not deployed; the history below is kept; see "Batch D progress" and the owner decision register. Full requirements in "Requirement traceability" above and `LEARNING_EXPANSION_NEXT_STEPS.md`). Before writing code:
   1. Get the owner decisions it depends on: O7 (commission, merchant of record, refunds, tax, payout currency), O8, O9, O10, O11, O12. **Do not invent any percentage, amount or term.** O13 (automated payouts) stays deferred.
   2. Build in this order: LE 10 append-only ledger groundwork (no payouts) → LE 9 partner checkout through the existing Paystack course-purchase pipeline (no new payment flow, Paystack configuration unchanged) → LE 11 organisation-scoped partner roles with staff approval → LE 12 bundles, then discounts, then affiliates and sponsorship.
   3. **Partner analytics and reporting** (LE 11/12): aggregates only, per currency (KES and USD never summed), no learner emails, formula-safe CSV exports.
   4. Keep the partner access exclusions (no Circle or Lifetime access, no WSF certificates) unless O8 changes them.
   5. **Batch D scope** (simplified with the owner's approval — see "Batch D simplification"; the ledger, payout approval chain and monthly statements were removed, refund records, manual settlement recording and partner contracts remain): partner-hosted paid courses; partner checkout; partner contracts; revenue sharing; the partner revenue ledger; refund adjustments; manual payout recording; monthly statements; partner self-service publishing; staff approval; organisation-scoped permissions; partner analytics and reporting; course bundles; discount codes; affiliate attribution; affiliate commission tracking; sponsored courses; affiliate and sponsorship disclosures.
   6. **Still subject to owner approval** and never to be invented: commercial terms, partner commissions, automated payouts (O13), tax treatment, refund liability, paid video hosting (O14) and partner certificate policy (O8).
3. **Batch E** is complete (see "Batch E final report"); what it deferred is listed there, with the owner decisions it needs.
4. **Editor protections:** a new Studio editor uses `useStudioEditorSafety` (guard, safety copy, `markLoaded(form, updatedAt)` / `markSaved(form, updatedAt)`, `handleConflict`) and `PublishingActions`. Its backend PUT uses `pop_expected_version` + `check_version`, which takes the row lock. Its block content uses `sanitize_editor_blocks`; a backend test fails on a bare `sanitize_content_blocks(` call in `app/api/v1`. New import paths reuse `content_markdown` / `program_import` and never write directly.
5. Keep using `wsf-editor-draft:<user>:<type>:<id>`, so the storage inventory stays accurate.
6. **Browser fixtures** (local only, never production):
   - The seed server is `scratchpad/hard/serve_hard.py` (DB `wsf_flash`, port 5055), started from `backend/`. Start PostgreSQL first.
   - The scripts are `e2e_batch_a.js`, `e2e_b1.js`, `e2e_b2.js`, `e2e_b4.js`, `e2e_b4b.js`, `e2e_b4c.js`, `e2e_c3.js` … `e2e_c8.js`, run in order by `browser_all.sh` with `reset_pages.py` before each. The race scripts are `race.py` and `race2.py`. These are scratch files; recreate them from this document if the scratchpad is gone.
