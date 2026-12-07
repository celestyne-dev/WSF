# Partner course authoring, review and reporting (Batch D3)

How a learning partner's own staff write course drafts, and how WSF reviews
them before anything goes live. Code: `backend/app/services/partner_content.py`
(rules), `backend/app/api/v1/partner_portal.py` (partner API, `/api/v1/partner/...`),
`backend/app/api/v1/admin_partners.py` (Studio review API, `/api/v1/admin/commerce/reviews`).
Screens (D3b): **Account → Learning partner** (`/account/partner`) for partner members, and **Studio → Learning → Partner course reviews** (`/admin/partner-reviews`) for staff. Every example here is fictional.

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

**D3c additions.**

- **Final assessment.** The partner editor reuses Studio's question editor
  and settings (single answer, multiple answer, true/false, scenario
  questions, explanations, points, passing score, maximum attempts and the
  other assessment settings, required or optional) with the Studio limits on
  both sides. Learner attempts and submissions are separate records that no
  partner route reads or changes.
- **Completion rules.** Partners propose the rules: every lesson, lesson
  quizzes, module assessments, assignments submitted or passed, the final
  assessment's Required switch, and sequential unlocking. They apply to new
  learners only. The "apply to unfinished learners" choice can complete,
  and so certify, learners, so it stays a WSF decision in Studio and the
  partner API refuses `completionRulesApplyTo`.
- **Import.** A partner JSON import keeps `finalAssessment` and carries
  `completionRules` into the draft, validated as above. A Studio import
  ignores completion rules. Invalid rules refuse the whole import (422) and
  create nothing.
- **Files.** Partners can rename (PATCH) or delete (DELETE) materials on
  their own editable draft. Deletion is refused with 409 `in_use` while a
  lesson places the material. Partners can also set the alt text and caption
  of their organization's images, or delete an unused one. The Media Library
  row lock and reference check are reused; deletion is refused with 409
  `media_in_use` without saying where the image is used. Another
  organization's or WSF's file returns 404. Partner media payloads omit
  `file_path`, `stored_filename`, `uploaded_by_id` and `organization_id`. In
  D3a they still included the storage path: fixed in D3c.
- **Approval hash.** The approved version is a sha256 over the course export
  with answers: details, overview, curriculum, lesson blocks, quizzes, module
  and final assessments with settings. It also covers completion rules,
  sequential unlocking, the cover image, each lesson's preview flag,
  transcript, captions URL, thumbnail and video provider, and the programme's
  materials (id, title, stored file, size, format). Any change to these after
  approval blocks publishing (409 `partner_review_required`).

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

### Existing learners while a course is reopened (D3c)

Learner endpoints used to require `status == "published"`, so unpublishing a
course for revision locked out learners who had already paid or enrolled,
even though their entitlement was intact. D3c fixes this with one rule in
`app/services/learning_access.py`:

- `in_partner_revision(program)`: a partner-authored programme
  (`review_status` set) that was published before (`published_at` set), is
  now `draft`, and is not archived.
- Such a programme stays open **only** to a learner with an **active**
  enrolment who still passes `can_access_program_content` (a refunded
  purchase still loses access): course page by slug, protected curriculum,
  lesson progress, assessments, assignments, material downloads, knowledge
  checks and My Learning.
- Everyone else gets the same 404 as an unknown course. It is not in the
  catalogue or search, nobody can newly enrol, free-preview and public lesson
  files are off, and the page is `noindex` with a "This course is being
  updated" notice.
- Archived programmes and WSF-owned programmes keep the original rule
  (unpublished = unavailable).

**Trade-off (recorded for the owner):** there is one copy of the content.
While a course is reopened, its existing learners see the partner's working
edits before WSF re-approves them. The alternatives were locking those
learners out (which the brief rules out) or full draft/live versioning (not
built; the brief says only if necessary). If staff need a frozen learner
copy during long revisions, that is the trigger to build versioning.

Completion rules a partner changes apply to new learners only. Learners part
way through keep the rules they started with, and completed learners and
certificates are never touched (see section 2).

## 4. Suspension, termination and removal (D3.8)

| Event | Editing | New sales | Existing learners and records |
|---|---|---|---|
| Member removed | Ends at once (404 on every partner route) | — | Courses stay with the organization; history keeps the author |
| Partner suspended | Read-only (403 `partner_not_editing`) | Stopped (partner not trading) | Enrolments, progress, certificates, sales and settlements kept |
| Agreement expires or ends | Unchanged | Stopped (no in-date active agreement) | Past sales keep their frozen terms; sales and settlements kept |
| Partnership terminated | Read-only | Stopped | Same as suspended; settlement of amounts still owed follows the signed agreement (owner decision) |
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
- `PATCH|DELETE /media/<mediaId>` (D3c; `content.edit`; alt text and caption only)
- `GET|POST /programs/<id>/materials`
- `PATCH|DELETE /programs/<id>/materials/<materialId>` (D3c; `content.edit`; editable draft only)

Studio (`/api/v1/admin/commerce`, permission `learning.manage`):

- `GET /reviews[?review_status=]`
- `GET /reviews/<id>`
- `POST /reviews/<id>/approve|request-changes`
- Publishing uses the normal Studio course save.

## 6. Partner dashboard (D3b)

Members reach it from **Account → Learning partner**. The menu item appears
only for partner members. A member of several partners first picks one. The
tabs each role sees match the server's permissions:

| Tab | Who | Contents |
|---|---|---|
| Overview | all roles | course counts by review state, enrolments, completions, completion rate, things needing action, recent course activity |
| Courses | owner, content editor, reporting viewer | course list; editors can create a draft or import a course file (.json) |
| Earnings & settlements | owner, finance viewer | per currency: verified sales, allocation, settled to date, unsettled, held, refunded after payment; settlement history (amount, date, reference) |
| Reports | owner, reporting viewer, finance viewer | per-course aggregates and a 12-month trend; sales, refunds and earnings only for finance roles |
| Organization | all roles | profile, team, partnership status, approved agreements (financial terms only for finance roles; team emails only for owners) |

**Course editor.** The partner editor reuses the Studio curriculum editor,
materials section and media picker through `LearningEditorApiContext`
(`frontend/src/components/learning/learningEditorApi.js`). Studio is the
default, so Studio behaviour is unchanged.

The partner editor keeps the same protections: block editor and limits,
curriculum version conflicts, the unsaved-changes guard and draft recovery
(session storage, never tokens).

Partner mode hides:
- linking WSF articles and resources;
- the JSON curriculum tools;
- renaming and deleting materials.

The media picker lists only the organization's own uploads.

## 7. Reporting privacy (D3.7)

`app/services/partner_reports.py` returns counts and sums only. There are no
per-learner rows, names, emails, attempts, submissions or reflections. Rates
are integer percentages and are withheld below 5 learners. Money is per
currency and never combined. Review history shown to partners says "WSF" for
staff decisions instead of a staff member's name. Sharing identifiable
learner data would need a separately approved lawful arrangement (owner
decision); the platform has no switch for it.

## 8. Known limitations (after D3c)

- Published partner courses aren't revised side by side. Reopening is the
  conservative workflow in section 3, and existing learners see working edits
  while a course is reopened.
- Partners can rename and delete only: materials on their own editable
  draft, and their organization's own images (alt text and caption). A
  referenced material or image can't be deleted. For an image, the partner
  isn't told where it's used, because the referencing record may belong to
  WSF or another organization.
- Partner uploads appear in the Studio media library like any other media.
  WSF staff should check rights before reusing a partner's image elsewhere.
- The approval hash changed in D3c to cover more fields. No partner course
  exists in production (Batch D isn't deployed), so no approval is affected.
  On a database that already had approvals, each one would need re-approval.
