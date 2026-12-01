# WSF Learning platform: implementation log and release report (Phases 1–10)

- **Production baseline:** `15bdaaf798e461bc54d23c3f83a5a802fee7009b`
- **Development branch:** `claude/eloquent-mendel-b4cuif`
- **Final code commit:** `b8fc9102aeac345bbb34ae2dbef951e0c851b3bd`, tests-only on top of the last application commit `afe010be6427b2e4dc8b0a8d59a29e422f6e12e0`. This report is committed afterwards as a documentation-only change.

Nothing in this report has been deployed. No VPS configuration and no production data were touched.

## 1. Commits by phase

| Phase | Commit | Summary |
|---|---|---|
| 1 | `82465a57ec561bae2c970f22e10a93cf408df0e6` | **Deployment checkpoint.** Course cover/assessment loss fixed; Media Library delete protection; image metadata; read-only diagnostics |
| 1 follow-up | `aa38da4138269656aaa0da33823805b64343889f` | JSON-embedded image references serialised against deletes |
| 2 | `180b95431fa915b80a48a79d435a1cd7d38efe5e` | Registration-required free courses; free preview lessons; access enforcement |
| 2 follow-up | `cd200d7961fcb084c8065b0f2d64d4cb6bdeebcd` | Existing test fixtures state which free courses are public |
| 3 | `b57c78b058218e2d33712965f6e1c9331bbbd394` | Resume position; fuller My Learning dashboard |
| 4 | `d9114f743a0ddaf3fd8bad5ef4b5435060cf4348` | Assessment attempt history; rate limits |
| 5 | `079c48dce276a9b226abad90b2d383868ea39a10` | New certificates require a verified email |
| 6 | `4fcd483f03dc887b12d6eef52b4bbb26e23ee746` | Confirmed destructive curriculum edits; enrollment admin outcomes and filters |
| 7 | `75faee651369b4e7d0bf68cef91599efd33219a4` | Card level/certificate; "Who this course is for"; related courses |
| 8 | `d7f291ea8eedd9f89d5f70a494bd134177a57660` | First-party learning reports |
| 9 | `2a4b95800fec746f86953e5ef8b2882ac8a58bf5` | Transactional enrollment, completion and certificate emails |
| 10 | `699641e4186f61e5ceeb3ddb8b6d406ef7716635` | Return to the course after registering and verifying |
| 10 fix | `afe010be6427b2e4dc8b0a8d59a29e422f6e12e0` | My Learning never suggests an enrolled course |
| Tests | `b8fc9102aeac345bbb34ae2dbef951e0c851b3bd` | Five existing tests patch learning emails at their new module |

## 2. Already present and reused (not rebuilt)

- **Access and entitlements:** the access service (`can_access_program_content`), Circle entitlements, Lifetime, standalone course purchases (`ResourcePurchase`) and the protected enrollment curriculum endpoint.
- **Learning experience:**
  - knowledge checks and the final assessment, with server grading and no answers in payloads;
  - certificates: snapshot fields, savepoint-protected single issuance, revoke/reissue, public verification with a name preference, PDF and LinkedIn link;
  - the lesson player: curriculum sidebar, collapsible mobile outline, previous/next, mark complete, progress.
- **Platform services:**
  - My Learning tabs, progress and certificates;
  - the Media Library and `MediaPicker`;
  - email service categories;
  - safe return URLs (`sanitizeReturnTo`);
  - the audit log;
  - RBAC (`learning.manage`);
  - first-party analytics consent;
  - the server first paint (lesson URLs already render no content, noindex).

## 3. New features

- **Phase 1:**
  - the cover and final assessment persist through every editor save;
  - omitted fields are kept and explicit `null`/`[]` removes them;
  - deleting a referenced image is refused and its files are never deleted;
  - an orphan-file sweep;
  - alt text, caption and credit on learning pages;
  - the read-only `flask learning-media-audit`.
- **Phase 1 follow-up:** a save that adds an image to structured JSON content takes `FOR KEY SHARE` on that media row. A delete can no longer pass its usage check while such a save is committing.
- **Phase 2:**
  - Free courses are either public or "free with a free account". Existing courses become public via the migration; new courses default to account required.
  - Per-lesson free previews, on any course type except external.
  - The public payload carries the outline plus preview bodies only.
  - `lessonsPublic` is the server's authoritative answer and the frontend uses it.
  - Knowledge checks are open on previews only.
  - `Cache-Control: private, no-store` on viewer-specific learning responses.
  - "Enroll for free", "Preview a lesson" and locked/preview states.
  - Studio controls for both settings.
- **Phase 3:**
  - The resume point is recorded when a lesson is opened; opening never completes it.
  - "Continue learning" opens the last unfinished lesson.
  - My Learning shows the last opened lesson, assessment status, a pending-certificate note and "More courses to explore".
- **Phase 4:**
  - `learning_assessment_attempts` holds score and outcome only, never answers, and survives question edits;
  - the attempt count and retake rule are shown;
  - rate limits: assessment 20/h, knowledge check 60/min, enroll 30/min, visit 120/min.
- **Phase 5:**
  - New certificates need a verified email. Completion is still recorded, and the certificate is issued automatically on verification.
  - Existing certificates are untouched.
- **Phase 6:**
  - Removing lessons with learner progress needs explicit confirmation: a 409 with details, then a Studio dialog.
  - The admin enrollments list shows assessment outcome, attempts and certificate number, with an enrolled-date filter.
- **Phase 7:**
  - cards show level and certificate, identically in React and the first paint;
  - "Who this course is for";
  - related courses by shared topic.
- **Phase 8:** a Studio → Learning → Reports page, aggregate only, with definitions documented in `services/learning_reports.py`.
- **Phase 9:**
  - Enrollment email: course title now escaped (it was raw), and the email links to the course.
  - Completion email, sent once.
  - Certificate-ready email.
  - All transactional, sent after commit, and failures never roll anything back.
- **Phase 10:** registering from a course carries an internal `/learning/<slug>` return path through the verification email (`?next=`). The learner lands back on the course and the free enrollment completes.

## 4. Bugs fixed

1. Every course editor save wiped the cover and final assessment (double payload mapping, present since the learning feature first shipped).
2. Deleting a course cover deleted its files even though the delete was refused.
3. Path images and lesson thumbnails could be deleted while in use.
4. Image blocks in lessons and articles were unprotected.
5. An unknown cover id gave a misleading 409.
6. Stored alt text and credits were not shown on course or path pages.
7. The enrollment email interpolated the course title into HTML unescaped.
8. My Learning suggested courses the learner had already completed (found by the end-to-end journeys).

## 5. Database migrations (additive; not run on production)

| Revision | Change | Existing data | Downgrade |
|---|---|---|---|
| `c4a8e2d6f1b3` | `learning_programs.registration_required` (existing rows **false** = public; server default then **true**); `learning_lessons.is_preview` (default false) | No behaviour change for any existing course or lesson | Drops both columns; editor choices made after the upgrade are lost (courses become public again) |
| `d7e1a9c3b5f2` | `learning_enrollments.last_lesson_id` (FK SET NULL), `last_accessed_at` | Null (nothing invented) | Drops both columns (resume point lost) |
| `e8f2b4d6a1c3` | new table `learning_assessment_attempts` | Empty; best scores and passes untouched | Drops the table (attempt history since the upgrade lost) |

**Verified on a scratch database with realistic data.** Upgrade from `b7e3f1a5c9d2`, then downgrade, then re-upgrade. The course, final assessment, enrollment, best score, completion and lesson-progress rows were identical at every step. No new columns or tables remained after downgrade.

**Irreversible on downgrade:** only data created after the upgrade in the new columns and table.

## 6. Dependencies, environment and configuration

- **Dependencies:** no Python or Node dependency changes.
- **Environment variables:** none new.
- **Configuration:**
  - Requires **PostgreSQL 12 or later** (jsonpath in the media usage scan). Verified on 16.
  - Rate limits use the existing limiter; set `REDIS_URL` in production as already recommended.
  - Emails use the configured SMTP backend (`EMAIL_BACKEND`).
- **Optional scheduled task:** `flask media-orphans --delete` weekly, or run manually.

## 7. Test results

**Phase 1 full backend suite, at `82465a5`, run against an unchanging tree:**
- 4,275 passed and 1 failed out of 4,276; none skipped.
- The single failure is the baseline failure in section 9.

**Final full backend suite, at `afe010b`, two halves on fresh databases:** see the final-results block at the end of this report. Its five stale-test failures were fixed in `b8fc910` and rerun.

**Frontend:**
- 310 of 310 Node tests pass.
- Production build succeeds (3,301 modules).
- Lint: 69 warnings and 0 errors, the same count and per-file distribution as the `15bdaaf` baseline, so no new warnings.
- `git diff --check` is clean.

**End-to-end browser journeys:** 47 of 47 checks pass against a local seeded database. Screenshots were taken at desktop (1440), tablet (768) and mobile (390).

| Journey | What was checked |
|---|---|
| A, anonymous visitor | Catalogue with covers and no overflow at all three sizes; course page CTAs; preview badge; preview lesson readable; locked lesson shows an account CTA with no body; public API, first paint and protected API leak nothing |
| B, new free learner | Register from the course; verification link carries the course; sign in returns to the course; enrolled for free with no checkout; opening lesson 2 doesn't complete it; dashboard resumes lesson 2; assessment passed; certificate issued |
| C, returning learner | Last opened lesson; Continue learning link; assessment status; suggestions exclude enrolled courses; existing certificate intact |
| D, paid learner | Purchase fixture unlocks the course with no new charge; another account sees it locked and can't read the paid learner's curriculum |
| E, Circle | Member reads the course; non-member is pointed to Circle |
| F, administrator | "Free with a free account" is the default; cover, question and preview flag persist after reopening; published course shows the outline plus preview; reports; enrollments with outcomes; referenced cover can't be deleted |
| G, existing data | Existing public course still public; existing completion and certificate intact; covers load |

## 8. Security, accessibility and performance review

**Security:**
- **Access:** enforcement is server-side throughout: payload shaping, the enrollment curriculum, progress, assessments and knowledge checks. The frontend only reflects `lessonsPublic` and `viewerCanAccess`.
- **No content leaks:**
  - lesson routes render no content in the first paint;
  - the sitemap lists course pages only;
  - viewer-specific responses are `private, no-store`.
- **Redirects and URLs:**
  - return paths: client `sanitizeReturnTo`, plus a server whitelist of `/learning/<slug>[?enroll=1]` for email links;
  - no open redirects, tested against six attack forms.
- **Input handling:**
  - all content goes through the existing sanitisers;
  - email HTML is escaped;
  - unknown media ids return 404.
- **Abuse and permissions:**
  - new rate limits on grading and enrollment;
  - admin endpoints require `learning.manage`;
  - learners get 403 on reports and enrollment admin.
- **Privacy:**
  - assessment answers and reflection notes are never stored or reported (reflections stay in the browser, as before);
  - reports are aggregates only.
- **Unchanged:** payment, membership and billing code.

**Accessibility:**
- the lock icon has `role="img"` and a label;
- preview and locked states are text, not colour alone;
- new controls use fieldset/legend, labelled radios and checkboxes, and `aria-pressed` on the report period buttons;
- the confirmation uses the existing accessible dialog;
- hero images use stored alt text (or empty for decorative ones), and credits wrap;
- no horizontal overflow at 390 px (checked).

**Performance, measured on the local seeded database (queries per request):**

| Request | Queries | Time |
|---|---|---|
| Catalogue | 27 | 64 ms |
| Course detail (anonymous) | 12 | 28 ms |
| Course detail (learner) | 17 | 20 ms |
| My Learning | 26 | 38 ms |
| Reports | 17 | 39 ms |
| Admin enrollments | 16 | 34 ms |

- Reports and admin enrollments use a fixed number of queries; reports is covered by a test.
- The media usage scan (132 queries, ~170 ms) runs only on Media Library deletes.

## 9. Baseline test failure (not caused by this work)

`tests/test_circle_payment_activation.py::TestActivationNewAndRenewal::test_same_plan_renewal_extends_from_existing_future_end_date`:
- It hard-codes a "future" subscription end date of 2026-11-30, which is now in the past.
- It fails identically on the untouched production baseline `15bdaaf`.
- Circle payment behaviour was deliberately not changed. The test data needs a relative date.

## 10. Limitations and open items

1. **Phase 1 data loss:**
   - Courses saved in the old editor may have lost their cover and assessment.
   - Diagnose with `flask learning-media-audit` (read-only) and recover selectively from backup per `LEARNING_MEDIA_RECOVERY.md`.
   - Nothing is restored automatically.
2. **JSON-embedded images:** if a delete commits first, a waiting save still stores its reference and the image renders as missing. No referenced file was ever removed; it is logged and listed by the audit command. Revision history and logs don't keep images alive.
3. **Retakes:** unlimited, best score counts. This is a fixed rule, not configurable.
4. **Reflections:** reflection and written-response exercises stay in the learner's browser (existing privacy design); they are not saved to the server.
5. **Learning reminders:** not implemented; there is no learning-reminder preference or consent yet.
6. **Certificate verification for legacy accounts:** existing (pre-verification-flow) unverified accounts receive new certificates only after confirming their email.
7. **My Learning queries:** each listed enrollment adds a few small queries (10 rows per page).
8. **Catalogue filters:** no duration filter was added; the existing filters cover topic, difficulty, access, audience, format and goal.

## 11. Read-only production diagnostics

```bash
flask learning-media-audit
```

```bash
flask learning-media-audit --json > learning-media-audit.json
```

```bash
flask media-orphans
```

`flask media-orphans` lists only; it deletes nothing without `--delete`.

## 12. Recommended deployment order

1. Take a fresh database backup and confirm it restores.
2. **Optional, before deploying anything:** run the Phase 1 code's read-only audit to record which courses already lack covers or assessments.
3. Deploy the Phase 1 checkpoint `82465a5`, which has no migration, or go straight to the final commit.
4. Deploy the final commit's backend.
5. Run the migrations:

   ```bash
   flask db upgrade
   ```

   Three additive revisions, applied in seconds.
6. Build and deploy the frontend.
7. Restart Gunicorn.
8. Smoke test: an existing course is still public, a course save keeps its cover, and the Reports page loads.
9. Run `flask learning-media-audit` and work through `LEARNING_MEDIA_RECOVERY.md` with editors.

## 13. Rollback

- **Code:** redeploy `15bdaaf` (or `82465a5`).
- **Database:**

  ```bash
  flask db downgrade b7e3f1a5c9d2
  ```

  This removes only the new columns and table: registration choices, preview flags, resume points and attempt history made after the upgrade. Courses become public, as before.
- **Restore from backup only if the downgrade itself fails.**
- Emails already sent cannot be recalled.

## 14. Administrator acceptance testing

1. Studio → Learning → New program. Check that "Free with a free account" is preselected.
2. Choose a cover from the Media Library and add a final-assessment question. Save, refresh, save again without changes, then publish. The cover and question must remain.
3. In Curriculum, add lessons and tick "Free preview" on one. Save the curriculum.
4. Sign out. On the course page, the preview lesson must be readable, other lessons locked, and the curriculum marked "Free preview".
5. Register from "Enroll for free". Confirm the email, then use "Sign in and continue to your course". You must land in the course, enrolled, with no payment.
6. Complete the lessons and assessment. Check for the certificate and the "Course complete" email.
7. In Studio → Media Library, try to delete the course cover. It must be refused and name the course.
8. Check Studio → Learning → Reports, and the course's Enrollments page (assessment and certificate columns).
9. Remove a lesson a learner has completed. Studio must ask for confirmation.
10. Open an existing (pre-release) free course while signed out. It must still be fully readable.

## 15. Production-readiness assessment

**Ready for production deployment, conditional on a verified backup before running `flask db upgrade`.**

The final regression shows no failures beyond the documented baseline once the stale tests are fixed (see below).

The changes are additive, keep existing course access as it is, never touch payments or memberships, and come with a tested downgrade.

## Final regression results

**Full backend suite at application commit `afe010b`**, two halves on fresh local databases, against a clean, unchanging worktree:

| Half | Passed | Failed | Skipped |
|---|---|---|---|
| Half 1 | 2,250 | 4 | 0 |
| Half 2 | 2,064 | 2 | 0 |
| **Total** | **4,314** | **6** | **0** |

Of the 4,320 tests, the six failures were:
- **1 baseline failure:** the date-dependent Circle renewal test in section 9. It fails identically on `15bdaaf` and was left alone, as instructed.
- **5 stale tests** that patched `send_email` (or looked for its category declaration) in `app.api.v1.learning_enrollments`. Phase 9 moved sending to `app.services.learning_emails`, so these were test-harness failures, not product regressions:
  - `test_learning_circle_access`: `test_37`, `test_38`;
  - `test_learning_enrollments`: `test_email_failure_does_not_undo_enrollment`, `test_duplicate_enroll_does_not_resend_email`;
  - `test_email_classes`: `test_every_caller_declares_its_class`.

  They were fixed in `b8fc910`, with assertions unchanged.

**Rerun after the fix, at `b8fc910`, on a fresh database:** 219 passed, 0 failed. The run covered:
- the three affected files in full;
- every new Phase 1–10 test file.

**Expected full-suite result at `b8fc910`:** 4,319 passed and 1 failed (the baseline). The only change since `afe010b` is in those five tests, and all of them now pass.

## Security patch: React Router 7.18.4 → 7.18.7

| Package | Before | After |
|---|---|---|
| `react-router-dom` | 7.18.4 (`^7.18.4`) | 7.18.7 (`^7.18.7`) |
| `react-router` | 7.18.4 | 7.18.7 |

This addresses two advisories against `react-router` 7.0.0–7.18.4, both patched from 7.18.5:

| Advisory | Issue | CVSS | Affected modes |
|---|---|---|---|
| GHSA-2rq8-3rm6-2w8f | SSR route-manifest denial of service | 7.5 | Framework / RSC with server-side lazy route discovery |
| GHSA-qhgm-jj2j-75wj | turbo-stream prototype pollution | 7.4 | Framework mode |

**Exposure:** WSF is not directly exposed. Its frontend is a client-side SPA using declarative `<BrowserRouter>`/`<Routes>`:
- no React Router framework mode, Vite plugin, server runtime, `createRequestHandler`, loaders or fetchers, or turbo-stream;
- first paint is rendered by Flask (Python), not React Router SSR.

The upgrade is a precaution and clears `npm audit`.

**Version choice:** 7.18.7 is the newest patch in the same 7.18 line, with dependencies identical to 7.18.5.

**Lockfile:** only `react-router`, `react-router-dom` and the root manifest entry changed. npm's incidental refresh of `set-cookie-parser` was reverted to the locked 2.7.2, which still satisfies `^2.6.0`. `npm audit fix --force` was not used.

**Results:**
- `npm ci` (clean), `npm audit` and `npm audit --omit=dev`: 0 vulnerabilities each.
- Frontend tests: 310 of 310.
- Lint: 69 warnings and 0 errors, identical to before.
- Production build passes; `git diff --check` is clean.
- Browser:
  - learning journeys A–G: 47 of 47;
  - route regression (navigation, article, auth, protected/admin routes, checkout pages without payment): 22 of 22.

**Pre-existing observation (unchanged, not router-related):** a visitor sent to sign in from `/account/...` lands on `/account` after signing in, not on the sub-page they requested. `AccountLayout` doesn't pass the requested path. The learning return flows (`?enroll=1`, `?next=`) are unaffected.
