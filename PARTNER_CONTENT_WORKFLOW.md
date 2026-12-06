# Partner course authoring and review (Batch D3a)

How a learning partner's own staff write course drafts, and how WSF reviews
them before anything goes live. Code: `backend/app/services/partner_content.py`
(rules), `backend/app/api/v1/partner_portal.py` (partner API, `/api/v1/partner/...`),
`backend/app/api/v1/admin_partners.py` (Studio review API, `/api/v1/admin/commerce/reviews`).
The browser screens follow in D3b. Every example here is fictional.

## 1. Who can do what

A partner member acts only through the partner portal, never through the Studio
endpoints, and never gains a global WSF permission. Every request names the
partner in the URL and is checked against the caller's own membership
(`partner_access.require_partner`). A non-member gets 404, so another
partner's existence is not revealed. A member without the role gets 403.

| Partner role | Read own courses | Write drafts, upload media/materials, submit |
|---|---|---|
| owner | yes | yes |
| content_editor | yes | yes |
| reporting_viewer | yes | no |
| finance_viewer | no | no |

No partner role can change members or roles, change partner status, approve
or activate agreements, approve or publish a course, enable a certificate, or
see another partner's records. Those actions stay with WSF staff.

## 2. What a partner can edit

**Can edit:** course details (title, subtitle, descriptions, type, level,
audience, overview, outcomes, skills, prerequisites, duration, delivery,
format, cover image), the curriculum (modules, lessons, lesson blocks,
activities, quizzes, module and final assessments, assignments, completion
rules), images uploaded to their own organization, and protected learning
materials.

Each partner save runs the same schema, sanitiser, curriculum checks,
optimistic edit-conflict checks (`expectedUpdatedAt`,
`expectedCurriculumVersion`) and import validator as a Studio save.

**Can't edit:** access type, product and price, checkout mode, Lifetime and
Circle settings, featured flag, certificate settings, external URL,
instructor, provider organization and status. A request naming any of these
is refused with 422 `field_not_allowed`. An import silently drops them. A
partner draft is always created as an unpublished paid-product draft with no
product and certificates off, so it can't go live or be sold until WSF sets
it up.

**Media.** Partner uploads go through the existing upload service (type,
size and image-processing checks) and are tagged with the organization
(`media.organization_id`). A partner lists only their own organization's
uploads. A save that adds a reference to any other media, whether by id or
by another file's public path, is refused with 422 `media_not_owned`, so no
other organization's or WSF's file can be claimed. Storage paths are never
returned. Protected materials use the existing signed-link delivery, and
referenced media keep the existing deletion protection.

## 3. Review lifecycle

```
draft ──submit──▶ submitted ──approve──▶ approved ──Studio publish──▶ published
  ▲                 │  │                    │
  └──withdraw───────┘  └─request changes──▶ changes_requested ──(edit, resubmit)
```

- A partner can edit only in `draft` or `changes_requested`. While
  `submitted` or `approved` the course is locked (409 `locked_for_review`),
  and withdrawing returns it to `draft`.
- **Approval is an explicit staff action** (`learning.manage`), never
  automatic: a valid import or form is not an approval. Approval records the
  hash of the exact content under review.
- **Publishing gate.** Studio can publish a partner-authored course only when
  it is approved *and* its current content hash equals the approved hash.
  Anything else gets 409 `partner_review_required`, and the check runs before
  any field is changed. The version actually published is recorded in the
  history and becomes the approved version.
- Every step (created, submitted, withdrawn, changes requested, approved,
  published) is recorded in `learning_program_reviews` with the actor, time,
  notes and content hash. The table is append-only at database level.
- The Studio review detail shows a checklist (curriculum, outcomes,
  instructor, cover image, commercial set-up, certificate) plus the items
  only a person can judge: accessibility, media rights, copyright, learning
  claims and policy references.

Courses WSF creates in Studio have no review status and are unaffected. The partner portal doesn't list or open them, even when they name the partner's organization as provider.

### Limitation: published courses (conservative workflow)

D3a does not keep a separate draft revision alongside a live course. Instead:

- A partner can't edit a published course at all (409 `published_locked`),
  and staff can't send a live course back for partner changes.
- To change a live partner course, WSF either edits it in Studio itself, or
  unpublishes it and sends it back with notes ("request changes"). The partner
  then edits and resubmits, and it needs approval again before republishing.
  Unpublishing hides it from new learners; enrolled learners keep their
  enrolment and progress.

No unreviewed partner edit can reach a published course, and learner
progress is never touched by review actions. A side-by-side revision model
can be added later if partners need to update live courses often.

## 4. Suspension, termination and removal (D3.8)

| Event | Editing | New sales | Existing learners and records |
|---|---|---|---|
| Member removed | Ends at once (404 on every partner route) | — | Courses stay with the organization; history keeps the author |
| Partner suspended | Read-only (403 `partner_not_editing`) | Stopped (partner not trading) | Enrolments, progress, certificates and ledger kept |
| Agreement expires or ends | Unchanged | Stopped (no in-date active agreement) | Past sales keep their frozen terms; ledger and statements kept |
| Partnership terminated | Read-only | Stopped | Same as suspended; payouts of earned balances follow the signed agreement (owner decision) |
| Course withdrawn from sale (unpublished or product removed) | Still locked; staff may send it back with notes to reopen it, after which it needs review again | Stopped | Learners who bought it keep access; nothing is revoked automatically |

Access for existing learners continues through their existing enrolment.
Only a recorded full refund in Finance can end one buyer's access, and only
when staff explicitly choose that. Any other ending of access depends on the
contract terms the owner approves; the platform does not decide it.

## 5. API summary

Partner (`/api/v1/partner/partners/<pid>`):

- `GET|POST /programs`
- `POST /programs/import`
- `GET|PATCH /programs/<id>`
- `PUT /programs/<id>/curriculum`
- `GET /programs/<id>/review`
- `POST /programs/<id>/review/submit|withdraw`
- `GET|POST /media`
- `GET|POST /programs/<id>/materials`

Studio (`/api/v1/admin/commerce`, permission `learning.manage`):

- `GET /reviews[?review_status=]`
- `GET /reviews/<id>`
- `POST /reviews/<id>/approve|request-changes`
- Publishing uses the normal Studio course save.
