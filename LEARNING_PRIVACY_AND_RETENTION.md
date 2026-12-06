# Learning privacy, export, deletion and retention (Hardening Batch C2)

This document records how the code **actually** handles learners' data for Learning Expansion Phases 1–8, as verified in
Batch C2. It is input for the owner and for the Privacy Policy. It is **not** legal advice, and it does not set a
retention policy. Retention periods for educational records are **owner decision O5**; the code keeps today's behaviour
until the owner decides.

The live inventory is printed by `flask legal-pages-audit` (section "Server-side records"). The source is
`SERVER_SIDE_RECORDS` in `backend/app/services/legal_audit.py`.

## 1. What is stored, per learner

| Record | Table | Contains |
|---|---|---|
| Enrolment | `learning_enrollments` | course, status (`active`/`withdrawn`), dates, last lesson, best final score, completion rules snapshot |
| Lesson progress | `learning_lesson_progress` | completed lessons and times |
| Audio positions | `learning_media_positions` | seconds into an *uploaded* audio block (external players are never tracked) |
| Assessment in progress | `learning_assessment_sessions` | question/option order chosen by the server, deadline, autosaved answers while open |
| Attempt | `learning_assessment_attempts` | score, pass/fail, points, per-question right/wrong. **The learner's chosen answers are never stored.** |
| Assignment | `learning_assignment_submissions` | text of each revision (drafts too), status, reviewer feedback, reviewer link |
| Certificate | `learning_certificates` | issued name snapshot, course, dates, number, status |
| Material access links | `learning_material_tokens` | hash of a one-time secret, file, lesson, learner, expiry |
| Course purchase | `resource_purchases` (+ `resource_payments`) | ownership, payment reference, email, Terms version |

Course content that is **not** personal data: programs, modules, lessons, `learning_assessment_versions` (question sets
including correct answers, staff only) and `learning_materials` (protected files).

## 2. Data export (Account → Privacy & data)

`build_export()` in `backend/app/services/account_privacy.py` returns, for the signed-in member only:
- every enrolment, with lesson progress, audio positions, attempts, sessions, and assignment submissions with feedback;
- certificates, course and resource purchases and payments.

It **never** includes:
- other learners' data;
- correct answers, explanations or question sets;
- token hashes or raw secrets;
- protected file paths;
- the reviewer's identity;
- staff notes, credentials or payment secrets.

`tests/test_learning_privacy_batch_c.py::test_learning_export_is_complete_and_never_leaks` builds a full learner record
set next to a second learner's and checks all of this.

**For the owner (see O5):** an attempt's stored per-question *right/wrong* flags are exported even when the course
shows learners "score only" feedback. They are the learner's own results, not an answer key, but they are more than that
course shows on screen. Keep them in the export (the default today) or reduce them to the score. This is an owner choice.

## 3. Account deletion

After the 14-day grace period, the scheduled purge deletes the account. For Learning:
- the enrolment and everything that hangs off it (`ON DELETE CASCADE`) are deleted:
  - progress and audio positions;
  - sessions and attempts;
  - assignment submissions with feedback;
  - certificates.
- Material access links are deleted.
- Public certificate verification then returns **not found**.
- Course purchases and payments are **kept and detached** for accounting (≥ 6 years); ownership of a claimed guest
  purchase reverts to the purchase email.
- Course content, question versions and protected course files are kept (they belong to the course). A file still
  placed in a lesson cannot be deleted (409).
- A deleted *staff* reviewer is unlinked from feedback they wrote (`SET NULL`); the feedback stays with the learner.

`test_account_deletion_leaves_no_learning_orphans` checks that no row for the deleted learner remains in any Learning
table. It also checks that another learner's records and certificate are unaffected, and that the course file is kept.
`test_every_foreign_key_to_users_has_a_deletion_decision` (existing) fails if a new reference to `users` has no
documented decision.

## 4. Retention behaviour today (no automatic purge of educational records)

| Situation | What the code does |
|---|---|
| Active learner | everything kept while the account exists |
| Completed learner | everything kept; the certificate stays valid until revoked or the account is deleted |
| Withdrawn learner | everything kept (status `withdrawn`); re-enrolling continues the same record; no new material links |
| Retired (archived) course | records kept; learners can no longer make progress (409 `program_unavailable`); certificates still verify |
| Attempts (passed and failed) | kept; editing questions never re-scores (versioned) |
| Open attempt autosaves | cleared on submit, on expiry and, **since C1**, when the attempt is abandoned because the questions changed |
| Assignment drafts | kept (staff never see drafts) |
| Submissions and revisions | kept |
| Feedback | kept with the submission |
| Certificates | kept; staff can revoke (reason stored) |
| Purchases | payment records ≥ 6 years (Studio setting), then deleted; the entitlement is never deleted by age |
| Entitlements after refund | access from that purchase ends; learning progress is kept |
| Material access links | expire in 10 (download) / 30 (stream) minutes; **deleted 30 days after expiry since C1** |
| Inactive accounts | the existing 3-year inactive-account rule (with warning) removes the account, and with it all Learning records |

## 5. Recommendations for owner decision O5 (not implemented)

None of these is implemented; each needs the owner's (and ideally legal) approval:
1. Decide whether withdrawn enrolments that stay inactive for a period should lose their assignment *drafts* (never
   submitted, never seen by staff). This is the lowest-risk candidate for a period.
2. Decide whether failed attempts on retired courses need to be kept once a course has been archived for a period.
3. Decide whether certificates should outlive account deletion as a minimal verification record. Today they do not, and
   learners are told so before deleting.
4. Decide what the export shows for "score only" courses (section 2).
5. Whatever is chosen, implement it as a new rule in `app/services/retention.py` with a Studio-visible value, a dry run,
   and counts-only logging. Do not hand-delete data.

## 6. Protected files: verified

The following existing tests were rerun in C1 and C2:
- `test_learning_expansion_phase4.py`;
- `test_learning_expansion_phase5.py`;
- the new `test_expired_learning_material_links_are_cleaned_up`.

They check that:
- **Access:**
  - only an enrolled learner (or an explicitly public preview) gets a link;
  - the link is short-lived, and access is checked again on every request (each audio range/seek too);
  - access stops on withdrawal, refund, unpublishing and membership expiry;
  - tampered and expired links get the same 404.
- **Files:**
  - files are served as attachments with `no-store`;
  - no response shows a storage path;
  - a material is reachable only through a lesson that places it;
  - a referenced material cannot be deleted;
  - a file is removed from disk only when nothing references it.
- **Direct access:** files live outside the public media folder, so there is no URL to them.
