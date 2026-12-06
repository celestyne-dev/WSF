# Legal and policy pages in Studio (Hardening Batch C4)

These are layout and workflow facts. **No binding legal wording is written or suggested here.** Policy text is CMS
content that the owner writes and has reviewed (owner decision O16).

## 1. The six system pages are fixed

About, Contact, Privacy, Terms, Cookies and Editorial Policy keep their fixed keys and routes (`/about`, `/contact`,
`/privacy`, `/terms`, `/cookies`, `/editorial-policy`). They are never reseeded or overwritten by this work. Saving,
revisions, conflict protection and the unsaved-changes guard are unchanged from Batches A and B.

## 2. How a policy document is shown publicly

Privacy, Terms, Cookies and Editorial Policy, and **any general page that has an effective date**, use the
policy-document layout (`components/pages/LegalPageLayout.jsx`):

| Feature | Behaviour |
|---|---|
| Contents list | Built automatically from the page's H2 and H3 headings. Desktop: a sticky sidebar that marks the current section (`aria-current`). Phones: a collapsed "On this page" list that closes after you pick a section. |
| Anchors | Every heading (H2–H4) gets a stable anchor from its own text. Duplicate headings get `-2`, `-3`, and so on. An empty heading block never shifts the others. Deep links such as `/privacy#cookies` scroll to the section once the page has loaded. |
| Hierarchy | The page title is the only H1. Use H2 for sections, H3 for subsections and H4 for details. H4 headings are anchored but not listed, so a 100-block policy stays scannable. |
| Dates | **Effective date** (set by the editor, never automatic) and **Last reviewed** (the date of the last "Mark as reviewed"). Each is shown only when set. The reviewer's name and the last-modified time are never public. |
| Reading | A 760px measure, with a "Back to top" link that returns focus to the title. |
| Hero image | Not shown on a policy document. A hero saved earlier stays on the page record and is simply not displayed. |
| Print | Site header, footer, cookie banner and contents list are hidden. External link addresses are printed after the link text. |

Checked in the browser at 70 blocks (Cookies) and 106 blocks (Editorial Policy), at 1440px and 390px (`e2e_c4.js`,
18/18).

## 3. In the editor (Pages → a page → "Policy dates & review")

| Field | What it means | Public? |
|---|---|---|
| Status (Publishing panel) | live or offline | decides whether the page is public at all |
| Effective date | the legal date you set when the substance changes | yes, as "Effective date" |
| Mark as reviewed | someone checked the **saved** page; disabled while there are unsaved edits | the date only, as "Last reviewed" |
| Last modified (saved) | when the page was last saved, and by whom | no |
| "Unsaved changes" / "All changes saved" | whether the editor differs from the saved page | no |

## 4. Additional policies without new routes

Create each as a **general page** (Pages → New page) with a slug of your choosing, and give it an effective date. That
switches on the policy-document layout. No new system route or key is added.

| Policy | Suitable as a general page? | Notes for the owner |
|---|---|---|
| Refund and Cancellation | yes | Needed: the facts sheet (owner decision 8) records that no refund policy page exists. It should cover downloads, courses and when access ends after a refund. |
| Membership Terms (Circle, Lifetime) | yes | Wording is O16; the commercial terms are O7/O11/O12. |
| Learning Terms / Digital Product Terms | yes | May be sections of Terms instead; owner choice. |
| Certificate Policy | yes | Facts to reflect: public verification shows name or initials; certificates end with account deletion. |
| Community Guidelines | yes | The comment form already links Terms. Point it at Guidelines once they are published. |
| Accessibility Statement | yes | Wait for the Batch E accessibility review so that it describes verified facts. |
| Affiliate and Sponsorship Disclosures | yes | Facts sheet decision 6; per-article sponsor notes already exist. |
| Intellectual Property | yes | — |
| Disclaimer | yes | Topic disclaimers already exist per topic. |

## 5. Where policy links appear today, and where they should

| Place | Today | Recommendation (owner to approve; no wording invented) |
|---|---|---|
| Footer | Privacy, Terms, Cookies, Editorial (`LEGAL_LINK_PATHS`) | add each new general policy through Studio → Footer (no code change) |
| Membership registration (sign-up) | Terms + Privacy, with an acceptance checkbox | — |
| Guest checkout (resources, courses) | Terms (accepted) + Privacy | link the Refund policy once it exists |
| Course detail / enrolment | Privacy collection notice | add Learning Terms and Certificate Policy once they exist |
| Program detail "Buy course" | Privacy notice on the detail page; Terms at checkout | same as above |
| Circle and Lifetime pages | no Terms link before payment | add Terms + Membership Terms + Refund links next to the payment button (owner decision; changes a payment screen) |
| Account settings (Privacy & data) | Privacy | add Certificate Policy next to the certificate name setting |
| Community (join, comments) | Privacy; comments also link Terms | switch to Community Guidelines once published |

Links are not added to payment screens in this batch, because that changes commerce flows the owner has not approved.
