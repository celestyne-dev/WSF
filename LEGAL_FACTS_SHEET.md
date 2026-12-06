# WSF legal facts sheet

This sheet lists facts about how the WSF code **actually behaves**. It is meant as input for
the people who write or approve the Privacy Policy, Terms, Cookie Policy and Editorial Policy.
It is **not** legal advice. It does not claim compliance with any law or standard, and it does
not replace any policy text. The policy pages are CMS content, and nothing here overwrites them.

The live version comes from the code. Run it on the server (it only reads):

```bash
flask legal-pages-audit
```

That command prints the technology inventory, which configurable integrations are switched on
in *that* environment, the implementation facts (including live subscriber counts) and the data
processing register. Where this file and the command differ, the command is right and this
file needs updating.

## Status labels

| Label | Meaning |
|---|---|
| **active** | Always on in the code. |
| **conditional** | Runs only when staff configure it, or when the visitor or member chooses it (for example, consent). |
| **disabled** | Present in settings or text, but no runtime integration exists. |
| **needs production verification** | The code exists, but whether it runs as described depends on the live server, its configuration or a provider contract. Nobody has checked this from the repository. |

## 1. Technology, cookie and browser-storage inventory

The source is `TECHNOLOGY_INVENTORY` in `backend/app/services/legal_audit.py`.

| Item | Storage | Category | Consent | Status |
|---|---|---|---|---|
| `wsf_refresh` sign-in cookie | HttpOnly, Secure, SameSite=Strict cookie, path `/api/v1/auth/refresh` | essential | not required | active |
| `wsf_checkout` (guest checkout session) | HttpOnly, Secure, SameSite=Lax cookie, path `/api/v1/checkout`, 24 hours | essential | not required | conditional: set only when a guest checkout starts |
| `wsf_cookie_consent` | localStorage (12 months) | essential | not required | active |
| `wsf_newsletter_popup` (session copy) | sessionStorage | essential | not required | active |
| `wsf_newsletter_popup` (persistent copy) | localStorage | preferences | required | conditional |
| `wsf-reflection:*`, `wsf-checklist:*` | localStorage, never sent to WSF | essential | not required | active |
| Self-hosted fonts (Fraunces, Inter, SIL OFL 1.1) | browser HTTP cache only | essential | not required | active |
| `wsf_acquisition` (referrer/UTM) | sessionStorage | analytics | required | conditional |
| WSF first-party analytics events | server only | analytics | required | conditional |
| Embedded video players (YouTube no-cookie, Vimeo, Wistia, Loom) | set by the provider | preferences | required (click-to-play without it) | conditional |
| Embedded audio players (Spotify, SoundCloud, Apple Podcasts) | set by the provider | preferences | required ("Load player" for one item without it) | conditional: only when a lesson links an episode on these hosts |
| Protected learning files and audio (10-minute download / 30-minute stream links) | none in the browser (a one-time secret in the request URL; its hash is stored server-side) | essential | not required | conditional: enrolled learners only |
| `wsf-editor-draft:<user>:<type>:<id\|new>` (Studio unsaved-changes copy) | sessionStorage; staff only; never tokens or passwords; 7 days at most | essential | not required | active in Studio |
| Rate-limit counters | server only (Redis, falling back to PostgreSQL) | essential | not required | needs production verification (Redis availability) |
| Google Analytics 4 | `_ga`, `_ga_*` cookies | analytics | required; Consent Mode v2 defaults to denied | conditional: inactive unless a measurement ID is configured |
| LinkedIn Insight Tag | LinkedIn storage | marketing | required; never loads under Global Privacy Control | conditional: inactive unless configured |
| Meta Pixel | `_fbp`, `_fbc` cookies | marketing | required; never loads under Global Privacy Control | conditional: inactive unless configured |
| Google Search Console | none | n/a | n/a | disabled (no runtime integration) |

### 1a. When each technology starts and stops (Batch C1)

`flask legal-pages-audit` now prints, for every row above, its location (browser first party, browser third
party, or server), **when it starts** and **how the visitor stops it**. Verified in code and tests:

- **Nothing optional loads without consent.** GA4, LinkedIn and Meta stay inactive unless an ID is saved in
  Studio **and** the visitor allows the matching category. None is configured by this work.
- **Rejecting cookies never blocks** sign-in, checkout, purchases, learning, reflections or the newsletter.
  A frontend test pins the only modules that read the consent state (`frontend/src/utils/consentScope.test.js`).
- **Embeds:** the 4 video and 3 audio providers load only with Preferences consent or on a click for that one item.
  The list matches the CSP `frame-src` and the backend embed builders (test). Any other host is a plain link.
- **Withdrawal:** withdrawing Preferences unloads consent-loaded players and deletes the persistent popup
  copy. Withdrawing Analytics stops events and deletes `wsf_acquisition` and the `_ga` cookies. Withdrawing
  Marketing revokes, deletes `_fbp`/`_fbc` and reloads the page.
- **Global Privacy Control:** Marketing counts as rejected and cannot be switched on; Analytics and
  Preferences are unaffected.
- **Analytics and Marketing are separate categories**, and **newsletter consent is separate from cookie
  consent**: no cookie choice subscribes or unsubscribes anyone.
- **Provider cookie names and durations** for the third-party players are set by those providers. They are
  not listed here because WSF does not control or verify them.

### 1b. Server-side learning, purchase and privacy records (not cookies)

These are database records, not browser storage, so they have no cookie-consent category. The source is
`SERVER_SIDE_RECORDS` in `legal_audit.py`. "No automatic period" is what the code does today; a retention
period for educational records is owner decision O5 and is not invented here.

| Record | Retention in code | Learner control | On account deletion |
|---|---|---|---|
| Enrolments (active and withdrawn) | no automatic period, also after withdrawal or course archiving | withdraw and re-enrol | deleted with everything below |
| Lesson progress | no automatic period | kept while withdrawn | deleted |
| Audio playback positions (uploaded course audio only; external players never tracked) | no automatic period | — | deleted |
| Assessments in progress | autosaved answers cleared on submit and on expiry (after grading); also when an attempt is **abandoned**, which happens only when staff changed the questions while it was open (on the learner's next start or submit). An unchanged open attempt keeps its answers so the learner can resume | — | deleted |
| Assessment attempts (passed and failed) | no automatic period; the learner's chosen answers are never stored | — | deleted |
| Assessment question versions (course content, incl. correct answers) | no automatic period | — | not personal data; staff only |
| Assignment drafts, submissions, revisions | no automatic period | — | deleted |
| Instructor feedback | no automatic period (with the submission) | — | deleted; a deleted reviewer is unlinked |
| Certificates | no automatic period; staff can revoke | full name or initials on public verification | deleted; verification then shows not found |
| Protected course materials | until staff delete (refused while a lesson uses it) | — | not personal data |
| Material access links (hashes) | expire in 10/30 minutes; **deleted 30 days after expiry (new in C1)** | — | deleted |
| Course purchases and entitlements | payments ≥ 6 years; entitlements never by age | refunds recorded by staff | kept, detached |
| Guest purchase recovery links (hashes) | deleted 30 days after expiry | — | stop working once claimed |
| Account privacy workflows | kept as the record of the action | cancel deletion within 14 days | name/email cleared |
| Newsletter subscription | while subscribed; suppressions kept | unsubscribe link | not linked to the account |
| Cookie-consent records (members) | 2 years after account deletion | a new choice adds a record | unlinked |

## 2. Data processing register

The source is `DATA_PROCESSING_REGISTER` in `backend/app/services/legal_audit.py`.

**The lawful basis, processor contracts and transfer mechanisms are owner and legal decisions.**
They are deliberately not recorded in the code.

| Activity | Status | Recipients outside WSF staff |
|---|---|---|
| Member accounts | active | none |
| Sign-in security (sessions, IP and browser on audit entries, 2FA) | active | none |
| Newsletter (double opt-in, provider-neutral export) | conditional | the external sending service staff choose; it receives a staff-exported CSV of confirmed subscribers only |
| Story submissions | active | none until published with permission |
| Contact, nomination, mentorship, community and directory forms | active | none |
| Comments | active | the public (published comments) |
| Payments and memberships | conditional | Paystack, when payments are enabled |
| Guest purchases (no account) | conditional | Paystack; the configured SMTP provider for confirmation and recovery emails |
| Learning and certificates | active | the public verification page shows the name or initials, the course and the dates |
| Analytics | conditional | Google, LinkedIn and Meta, only when configured **and** the visitor consents |
| Cookie-consent records | active | none |
| Transactional email | needs production verification | the configured SMTP provider |
| Backups | needs production verification | the off-site backup provider chosen at deployment |

## 3. Retention

These are the defaults in `backend/app/services/retention.py`. The Super Admin can change them
in Studio within fixed bounds, so `flask legal-pages-audit` prints the values that are in force.
A daily job applies them and logs counts only.

| Data | Default retention |
|---|---|
| First-party analytics events | 14 months |
| IP address and browser on sign-in/sign-up audit entries | 12 months |
| Contact enquiries | 24 months |
| Unverified new accounts (email never confirmed) | 30 days |
| Inactive accounts | 3 years, after a 30-day warning |
| Declined story submissions | 12 months |
| Password-reset tokens | 24 hours |
| Learning-material download and audio links (hashes) | deleted 30 days after they expire (Batch C1) |
| Payment and accounting records | 6 years (entitlements are not deleted by age) |
| Consent records after account deletion | 2 years |
| Text of comments removed by moderators | 12 months |
| Comment IP hashes | 90 days |
| Server and error logs | 90 days (deployment config: journald and logrotate). Needs production verification. |
| Account deletion | 14-day grace period, then purged by the scheduled job |

## 4. Consent and age at the point of collection

- **Signup.**
  - Minimum age is 16 (a Studio setting, range 16–21), confirmed with an unticked checkbox. No date of birth is collected.
  - The account stores the confirmation time, the confirmed age and the Terms/Privacy versions in force.
  - Accounts created before this rule, and accounts created by staff, store null for these fields.
- **Marketing.**
  - The newsletter uses double opt-in: an unticked box, then an emailed link that is valid for 7 days. The consent wording versions are recorded.
  - An unsubscribe in WSF is authoritative. A suppressed address is never reactivated without a new signup **and** a click on its confirmation link.
- **Story submissions (Phase 5).** The contributor must give each permission separately:
  - permission to review;
  - permission to edit;
  - permission to publish;
  - contact consent;
  - an accuracy confirmation;
  - rights to any media.

  The contributor also chooses how they want to be credited: full name, first name only, or anonymous. The Terms and Privacy versions in force are recorded with timestamps. Older submissions keep *null* ("not recorded"); nothing is backfilled or assumed. An anonymous contributor's profile is never linked to the published article.

## 5. Editorial transparency, as implemented

- **AI disclosure.** Generative-AI involvement is recorded for each article. The public disclosure appears only when an editor enables it and writes the text.
- **Expert credits.** Expert roles (reviewed by, fact-checked by, expert contributor) are shown from explicit assignments.
- **Sources and updates.**
  - Articles, topics and series carry a public sources list.
  - The "Updated" date is shown only for editorial updates.
- **Sponsored content.**
  - Sponsored articles show a sponsor disclosure.
  - In rich text, editors can mark a link as paid or affiliate. It is then stored and rendered with `rel="sponsored nofollow"`; the sanitizer keeps only the `sponsored`, `nofollow`, `noopener`, `noreferrer` and `ugc` values.
- **Topic disclaimers (Phase 5).** An optional disclaimer written by an editor for each topic (at most 1,000 characters). It is shown on the topic page and on articles tagged with that published topic. It is never generated automatically.
- **Not implemented:** a public corrections log. Whether to have one, and its wording, is an owner decision.

## 5a. Guest checkout, as implemented

- **Who can buy without an account:** only premium (paid) resources set to "Guest checkout allowed", while the Studio switch is on. Memberships, member-only and Circle content always need an account. Every resource that existed before this release keeps "Account required" until an editor changes it.
- **What is collected:** an email address, an optional name, and confirmations of the Terms and the minimum age. No password, phone number or address. Card details are entered only on Paystack's hosted page.
- **What is stored:** the Terms version, the time the customer accepted the Terms, the order number, product, amount and currency, and whether the confirmation email was sent. The newsletter is a separate, unticked box that uses the existing double opt-in.
- **Access:**
  - Only the browser that placed the order can see the confirmation and download straight away.
  - Emailed links are hashed and expire (30 days by default, bounded by Studio settings).
  - Downloads use short-lived authorizations that are re-checked against the purchase.
  - Ownership itself doesn't expire. Customers can request a new link with the same email address.
- **No automatic accounts:** nothing creates an account or links records by matching email. A guest purchase is added to an account only by a signed-in member whose email is verified, using the emailed link.
- **Refunds:** WSF records a refund or revocation that was made in the Paystack dashboard. It does not issue refunds itself. Recording one stops new downloads and invalidates unused links; files already downloaded cannot be retrieved.
- **Standalone courses:**
  - Eligible WSF-owned paid courses can be bought by a signed-in learner, or paid first and then activated.
  - Activation needs the emailed link plus a signed-in account whose verified email is the purchase email.
  - A course purchase is one entitlement and a Lifetime membership is another; a refund ends only the purchase's entitlement. Learning progress is kept.
- **Emailed links:**
  - The secret is in the URL fragment (`/purchases/access#…`) and is sent to the server only in request bodies. It is never in server access logs, referrers or analytics.
  - Third-party page views are not sent from checkout or purchase pages.
  - Purchase API responses are `no-store`.
  - Once a purchase is claimed into an account, its emailed links stop working.
- **Receipts:**
  - Guest and registered purchases both get a confirmation email.
  - Failed or interrupted sends are retried by the scheduled maintenance job, up to 5 attempts with backoff.
  - Delivery is at-least-once: in rare crash cases a customer may receive the same receipt twice.
- **Privacy requests and deletion:**
  - Account deletion detaches purchases. A purchase claimed by that account then reverts to email-only ownership, and the payment record is kept for accounting.
  - Guest purchases are not linked to any account, so they are handled only through a manually verified privacy request.

## 6. Owner decisions still open (not invented here)

1. **Postal address** for email footers and legal pages. It is not set in Studio. Complete it before any marketing email is sent. Since Batch C3, Studio shows Set / Not set in Settings → Site Identity. While it is blank, Studio warns on the newsletter overview, the issue export and the subscriber export. Transactional email is never blocked by it.
2. **Lawful basis** for each activity in section 2, and the wording that goes with it.
3. **Processor contracts and data transfers:**
   - SMTP provider;
   - newsletter sending service;
   - Paystack;
   - hosting and backup providers;
   - Google, LinkedIn and Meta, if they are ever configured.
4. Whether the Privacy, Terms, Cookies and Editorial Policy pages match sections 1–5. Review them in Studio. Earlier policy text is never overwritten automatically.
5. Whether to publish a corrections policy or log.
6. Wording for sponsored and affiliate disclosures beyond the per-article sponsor note.
7. **Guest purchases:**
   - how long guest purchase records (email and name, kept as proof of ownership) are retained after the 6-year accounting period;
   - the refund policy wording;
   - adding guest checkout to the Privacy Policy and Terms;
   - a customer-support email address (Studio → Checkout settings).
8. **Refund Policy:** there is no published refund policy page. One should cover downloads, courses, and when access ends after a refund.
9. **Privacy Policy and Terms:** add course purchases, purchase-first activation and the email-matching requirement for activation.
10. **Retention of educational records (O5):** no automatic period exists for enrolments, attempts, assignment work, feedback or certificates, and none has been invented. The options to decide are in `LEARNING_PRIVACY_AND_RETENTION.md` §5, including whether the data export shows per-question right/wrong for "score only" courses.
11. **Policy links at payment (O17):** whether to show Terms, Membership Terms and Refund links next to the Circle and Lifetime payment buttons (`STUDIO_LEGAL_PAGES.md` §5). Not done, because it changes payment screens.

## 6a. Studio import, export and course copies (Batch C6–C7)

- Content imports (Markdown and course JSON), course exports and course duplication process **course content only**. They never read or write learner records, purchases, prices or access.
- Course exports never contain learners, progress, attempts, submissions, certificates, tokens or file paths. Correct answers are included only when staff ask, and the export is recorded in the audit log (`learning.export`).
- Imports and copies are recorded in the audit log (`learning.import`, `learning.duplicate`) with counts only.
- Checking an import has no effect outside the database transaction it runs in, and that transaction is undone: no email, outbound request or file is created (tested).

## 7. Needs production verification

- That Nginx and Gunicorn access logs record only paths, never request bodies. Purchase-access secrets now travel only in request bodies and URL fragments; old-style `/purchases/access/<token>` links were never released.

- That `REDIS_URL` is set. Without it, rate limiting uses the PostgreSQL store; the code supports this, but it is meant for development.
- The SMTP provider, and that SPF, DKIM and DMARC are in place.
- That the scheduled maintenance (retention) job runs daily.
- The backup schedule, encryption and off-site location.
- That log rotation matches the 90-day figure.
