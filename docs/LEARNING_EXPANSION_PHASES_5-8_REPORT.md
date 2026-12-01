# WSF Learning Expansion: Phases 5–8 report

**Phases 1–4 checkpoint:** commit `5dd80c590f84739bfaf7e2be026189c300a81e10`, which is the start of this work.
- It includes the final Phase 4 regression fix.
- It is tagged locally as `learning-expansion-phases-1-4`. The tag isn't pushed, because only the branch may be pushed.

**Branch:** `claude/eloquent-mendel-b4cuif`.

**Production** is still at `671cdcedff0ef242cd1d486f624f480fc6562d70`.

**Not done, as instructed:**
- no deploy;
- no changes to the VPS, the production database, the live Nginx configuration or the payment provider settings;
- no live payments, and no emails sent.

## 0. Preliminary checks

| Check | Result |
|---|---|
| Latest commit and working tree at the start | `5dd80c590f84739bfaf7e2be026189c300a81e10`; the tree was clean and matched `origin` |
| Phase 4 regression correction present | yes, `5dd80c5`: the lesson schema loads `lesson.module` only for lessons that place a material |
| Account-deletion changes from Phase 4 | `learning_material_tokens.user_id` is deleted with the account (`ON DELETE CASCADE`). `learning_materials.uploaded_by_id` is a staff reference that is cleared (`SET NULL`). Both are classified in `FK_TREATMENT`. Correct. |
| Material authorisation | A link is issued only after a per-lesson rule check, and is re-checked when it's used. Studio staff bypass the check; anonymous visitors get a file only when the block is opt-in public on an open lesson. Correct; Phase 5 extends the same rule to streaming. |
| Earlier full-suite claim | Not treated as complete, because the last fix was only retested in targeted suites. A complete run on the final code was done at the end (§4). |

## 1. Commits (complete hashes)

| Commit | What it does |
|---|---|
| `3ea79974885a809cb2b7a0ae0a9ab03d0d93666a` | **Phase 5:** audio lessons and protected audio streaming |
| `3cf78836b529f883bdb3ea6ab702784aac6204fc` | **Phase 6:** lesson quizzes, module and final assessments |
| `0b7e139ed294855c6389d5e9c489fcb58b5fd95d` | Phase 6 fix: keep the final-assessment summary contract exact |
| `8ae55ae16395e7bccc09f56d490632e56150450b` | **Phase 7:** assignments, manual grading and completion rules |
| `c192032a95e032059904dc29fa7f35615d701514` | **Phase 8:** learner experience and the My Learning overview |
| `d0d1914816f24afb4ac94474ce21256d7e7c4c82` | Phases 6/8 fixes from the browser run: history query parameters, and the content section hidden on text-only courses |
| `a3efee0721c619c263feca6fb84acdc7d509e8f5` | Phase 5 fix: resume protected audio from the saved position |
| *(this report)* | the report document and screenshots |

## 2. Implementation by phase

### Phase 5: audio learning

**Audio block** (`audio`, up to 12 per lesson):
- title, notes, duration, thumbnail and transcript;
- it sits alongside video, text, images, materials, knowledge checks, quizzes and assignments.

**External source:**
- Spotify, SoundCloud and Apple Podcasts episodes play in their own player behind the existing consent gate. The embed URL is built on the server from a checked id.
- Any other `https` host becomes a "Listen on …" link.
- Embed code is refused, and no third-party audio is copied or rehosted.

**Protected upload:**
- MP3 or M4A, stored with the learning materials: the same `PROTECTED_MEDIA_ROOT`, server-generated names (`learning_audio_<uuid>.<ext>`), and the temp-file-then-rename pattern.
- The content is checked, not the name or the browser's MIME type:
  - MP3: an ID3 tag followed by an MPEG audio frame header (sync bits, a valid version, layer and bitrate);
  - M4A: `ftyp` with the `M4A ` or `M4B ` brand.
  - A renamed text file, a video MP4 and a mismatched MIME type are all refused (tested).
- Size limit: `MAX_PROTECTED_AUDIO_UPLOAD_SIZE`, default **50 MB**, about 50 minutes at 128 kbit/s.

**Streaming and authorisation:**
- `POST /learning/lessons/<lesson>/materials/<material>/access` with `{"purpose":"stream"}` issues a hashed **30-minute** token (`LEARNING_AUDIO_STREAM_TOKEN_TTL_MINUTES`).
- `GET /learning/materials/stream/<token>` serves the file **inline**, using `send_file(conditional=True)`.
  - **HTTP Range** requests get `206 Partial Content` with `Content-Range`, so seeking works.
  - Headers: `Accept-Ranges: bytes`, `Cache-Control: private, no-store`, `nosniff`.
- **Every request is re-checked** against the lesson access rule, including each Range request made by a seek. So these stop a link that is already in use, on its next request:
  - a refund recorded in Studio;
  - withdrawing from the course;
  - Circle membership expiring;
  - the course being unpublished;
  - the lesson stopping being a preview;
  - the "public" box being unticked;
  - the lesson being locked by sequential unlocking.
  All of these are tested. **A retained URL never outlives access**, and it always expires after 30 minutes.
- **Token expiry during playback:** the player notices the failed request, asks once for a new link and continues from the same moment. A second failure means access really ended, and the player says so.
- Stream and download tokens are never interchangeable.
- **Downloading** an audio file is opt-in per block. **Public preview** is opt-in per block, and only on a public course or a free-preview lesson.

**Player:** the browser's native, accessible `<audio controls>` (play/pause, seek, elapsed time and duration, volume), plus a speed menu (0.75–2×), the transcript, and the download button only when allowed. Nothing autoplays.

**Resume:**
- for protected audio only, and only for enrolled learners, stored in `learning_media_positions`;
- saved every 15 seconds and on pause or end;
- it never marks anything complete;
- external players are never tracked;
- after the fix in `a3efee0`, the player really resumes at the saved second (verified at 12 s in the browser).

**Format:**
- **Audio-based** can now be chosen.
- **Automatic inference** now counts the media inside lessons: a lesson counts as video if it's a video/recording lesson or holds a video block, and as audio if it holds an audio block. The result is Text-based, Video-led, Audio-led (new) or Mixed format.
- Catalogue cards, course pages and the Format filter all use the same rule (tested both ways).
- Courses without media blocks keep their label. That covers every production course, since Phase 3 blocks aren't in production yet.

**Studio:**
- an Audio block editor, with a choice of source, the audio file picker, opt-in download and preview, and thumbnail and transcript fields;
- the materials panel accepts `.mp3` and `.m4a`;
- an audio file can't be deleted while a block uses it.

### Phase 6: quizzes and assessments

**One engine** (`app/services/learning_quizzes.py`), extending the existing final assessment rather than adding a second system:
- **lesson quiz:** a `quiz` block, one per lesson;
- **module assessment:** `learning_modules.assessment`, shown after the module's last lesson;
- **final assessment:** the existing columns, plus `final_assessment_settings`.
- **Knowledge checks** are unchanged: instant feedback, never graded.

**Question types:** single choice, multiple choice, true/false, and **scenario-based** (an optional scenario above any objective question). Weighting is 1–10 points. **Matching** is not implemented: an accessible matching interface needs its own design, so it's left as a possible later item.

**Settings, with the approved defaults:**

| Setting | Default |
|---|---|
| Pass mark | **70%**, configurable |
| Attempts | **Unlimited**, or 1–50 |
| Result that counts | **Best score**, or the latest attempt |
| Question / answer shuffling | Off |
| Time limit | None, or 1–240 minutes, **enforced by the server** |
| Feedback | right/wrong per question; also "score only" or "answers and explanations" |
| Retakes after a pass | Allowed |
| Also available | Required, title, instructions |

**Integrity:**
- Scoring happens only on the server.
- Questions are never part of lesson, module or course payloads. They are sent only by a started attempt, without the correct answers or explanations, in the order the server chose.
- An attempt is a **session**: it holds the server-chosen order, the deadline and the autosaved answers.
  - Submitting flips the session from `open` with a conditional `UPDATE`, and the enrollment row is locked (`FOR UPDATE`).
  - So a replay records nothing, and **4 concurrent submissions record exactly one attempt** (tested with threads). Attempt limits are exact.
- A late submission is graded on the answers saved before the deadline (plus 60 seconds of grace).
- **Versioning:**
  - Each attempt stores the hash of the question set it was taken on, and `learning_assessment_versions` keeps that exact set.
  - Editing questions never re-scores history.
  - An attempt that was open across an edit is closed rather than mis-graded, and Studio flags attempts taken on an earlier version.
- **Existing final-assessment attempts are kept** with `scope='final'`, and they count towards any new limit.
- The original endpoint, `POST /learning-enrollments/<id>/assessment`, still works through the engine, but refuses to bypass a time limit.
- Rate limits: starting 30 per hour, submitting 20 per hour, autosaving 240 per hour.
- The public and owner `finalAssessment` summary keeps its exact original shape (fix `0b7e139`).

**Learner interface:**
- instructions, and the rules in one line;
- numbered navigation between questions;
- autosave and resume;
- a countdown (`role="timer"`);
- a submission confirmation (`alertdialog`) that warns about unanswered questions;
- the score, pass or fail, and feedback at the configured level;
- retake, previous attempts, and attempts remaining.

**Studio:**
- a Lesson quiz block;
- a module assessment editor, with a confirmation before removing one;
- rules for the final assessment;
- points and scenario fields on questions;
- an attempts report (scores only).

### Phase 7: assignments, grading and completion

**Assignment block** (`assignment`, up to 3 per lesson):
- short answer, written response, scenario or practical project;
- instructions, an optional scenario, word limits, Required, and "allow a revised answer".
- **Text only:** file submissions are deferred (§12).

**Lifecycle:**
- The learner saves a draft, then submits explicitly (with a confirmation).
- Staff review each submission: passed, needs revision or not passed, with optional feedback.
- A resubmission is a **new revision**, so earlier answers and feedback are kept. A passed assignment is final.

**Staff:** Studio → course → **Submissions**.
- Drafts are never shown to staff.
- Staff see the full answer, earlier revisions, the decision form and feedback.
- The review is audit-logged.
- It requires the `learning.manage` permission.
- People do all the grading: no AI grading, plagiarism tools or outside processing.

**Privacy:**
- A learner reaches only her own answers, through her own enrollment (another learner gets 404, an anonymous visitor 401, an unprivileged account 403; all tested).
- **Private reflections are unchanged.** They stay in the learner's browser and are never sent, unless she pastes them into an assignment herself, which the interface says.
- Submissions are in the account export. They are deleted with the enrollment, and so with the account. `reviewer_id` is classified as a detached staff reference.

**Completion rules** (`learning_programs.completion_rules`; `NULL` keeps the original rule):

| Requirement | Default |
|---|---|
| Every lesson complete | On |
| Required lesson quizzes passed | Off |
| Required module assessments passed | Off |
| Required assignments submitted | Off |
| Required assignments passed | Off |

The final assessment keeps its own Required switch.

**Existing learners:**
- Changing the rules never touches completed learners or certificates.
- For learners part-way through, Studio decides explicitly:
  - **"Keep them on the rules they started with"** (the default): their earlier rules are frozen in `learning_enrollments.completion_rules`;
  - **"Apply the new rules to them too"**: anyone who now meets looser rules is completed and certified.
- All of this is tested.

**Other completion behaviour:**
- A reviewer's pass, or a submission, can complete the course and issue the certificate.
- Lessons are still completed only by the learner's own **Mark complete**. Opening a page or playing media completes nothing.
- Learners see a checklist of what is still missing.

**Sequential unlocking** (`sequential_unlock`, **off** by default): one lesson at a time, or one module at a time. In module mode a required module assessment must also be passed.
- Enforced by the server:
  - locked lesson bodies are removed from the curriculum payload;
  - completing a locked lesson returns 409 `lesson_locked`;
  - materials, audio, quizzes and assignments of locked lessons are refused.
- The reason is shown to the learner.
- Completed and preview lessons stay open, and Studio is never locked.

### Phase 8: learner experience

**My Learning:**
- each active course shows its pending assessments (not yet passed, or in progress), pending assignments (to write or revise) and reviewer feedback, with links to the lesson;
- one request, `GET /learning-enrollments/me/overview`, with a **fixed number of queries whatever the number of courses**. The test asserts the same count for 1 and for 4 courses.

**Course page:**
- **"What's in this course"** lists only the components that exist: videos, audio, materials, knowledge checks, lesson quizzes, module and final assessments, assignments;
- it also shows the completion requirements and any sequential unlocking;
- it carries counts and rules only, never questions;
- text-only courses with the original rule keep their page unchanged.

**Lesson player:**
- renders the full ordered mix of blocks;
- shows the module assessment after a module's last lesson;
- includes the completion checklist, previous/next navigation, the progress panel, and mark complete.

**Resume:** everything resumes from state actually stored on the server: the last lesson, the protected audio position, open assessment attempts with their saved answers, and assignment drafts.

**Catalogue:** the existing cards already show format, lessons, duration, difficulty, certificate, instructor and access/price. The provider and learning outcomes are on the course page, and the filters still work.

**Certificates:**
- issued through the existing service when the configured requirements are met;
- unchanged: email verification, unique ids, PDF, authorisation, and the partner and external restrictions (a partner course with rules still issues nothing; tested);
- no accreditation claims were added.

## 3. Database migrations

All three only add things, and none touches existing values.

| Revision | Adds | Lost on downgrade |
|---|---|---|
| `b4d6f8a0c2e3` (after `a3c5e7f9b1d2`) | `learning_material_tokens.purpose`, `learning_media_positions` | saved listening positions; in-flight stream tokens (30 minutes or less) just expire |
| `c6e8a0b2d4f6` | `learning_modules.assessment`, `learning_programs.final_assessment_settings`, attempt context columns (`scope` defaults to `final`), `learning_assessment_sessions`, `learning_assessment_versions` | module assessments and lesson-quiz attempts (deleted so older code can't misread them as final attempts); open attempts and saved answers; final-assessment rules (back to unlimited/best) |
| `e0a2c4e6f8b0` | `learning_programs.completion_rules` and `sequential_unlock` (defaults to `off`), `learning_enrollments.completion_rules`, `learning_assignment_submissions` | every assignment answer, review and feedback; courses fall back to the original completion rule and to no unlocking. Completion dates and certificates already issued are kept. |

**Round trip on a scratch database** (log kept with the test outputs):
- seeded at `a3c5e7f9b1d2` with a course (with a final assessment), a lesson with media JSON, a material and a token, an enrollment, progress, and an existing attempt;
- **upgrade:** every existing row byte-identical; defaults `off` / `NULL` / `final` / `download`;
- new-feature rows added;
- **downgrade** to `a3c5e7f9b1d2`: no new tables or columns left, every pre-existing row intact;
- **re-upgrade:** fine;
- the full path from the **production head `e8f2b4d6a1c3`** to `e0a2c4e6f8b0` and back also works.

Migrations were **not** run against production.

## 4. Automated tests

| Check | Result |
|---|---|
| New backend tests, Phases 5–8 | 7 + 8 + 6 + 4 = **25 tests**, all pass |
| Full backend suite on the final backend code (clean worktree `d0d1914`, 4 isolated databases, complete frontend build) | **4,359 passed, 1 failed, 0 skipped.** The failure is the confirmed baseline Circle renewal test (fails identically on `671cdce`; date-dependent). No regressions. |
| Full frontend suite (`node --test`) | **331 / 331** pass (34 new or extended) |
| Lint (oxlint) | **69 warnings, 0 errors**, the same as baseline. No new warnings. |
| Production build | passes |
| `npm audit` and `npm audit --omit=dev` (production dependencies) | **0 vulnerabilities** for both. No dependency changed in Phases 5–8 (backend requirements and frontend packages untouched). |
| `git diff --check` for `5dd80c5..HEAD` and `671cdce..HEAD` | clean |
| Migration round trips | pass (§3) |

**Regressions found and fixed during this work:**
- `0b7e139`: the final-assessment summary shape (2 existing tests).
- `d0d1914`:
  - snake_case history query parameters, found in the browser; regression test added;
  - the course-content section hidden on text-only courses.
- `a3efee0`: the audio resume position, found in a browser screenshot; the browser check now asserts the actual playback position.

`a3efee0` is **frontend-only**. The complete backend run covers backend code identical to the final commit, and the frontend suite, lint, build and both browser suites were rerun after it.

## 5. Browser tests

Local seeded server, real built frontend, Chromium, desktop at 1440 px and mobile at 390 px. Every external host was stubbed: no video, podcast or payment provider was contacted. Real MP3 and M4A files were generated locally with ffmpeg.

**Phases 5–8 suite: 85 / 85 checks passed, with no uncaught page errors.**

| # | Scenario | Result |
|---|---|---|
| 1 | Existing text course | label unchanged; no new section on its page |
| 2 | Video-based course | "Video-led"; clip shown |
| 3 | Audio-based course | "Audio-led"; Format filter (via the page control) and course page list it |
| 4 | Mixed-media course | "Mixed media"; videos, audio and materials listed |
| 5 | Several media blocks in one lesson | video, audio, material and knowledge check together |
| 6 | Protected audio playback | M4A plays in Chromium; **206 Range** responses; speed 1.5×; transcript; opt-in download (`Talk.m4a`); resume really at 12 s (desktop and mobile) |
| 7 | Unauthorised audio access | no player; API 403; cross-lesson attempt 404 |
| 8 | Public preview | opt-in preview audio streams for anonymous visitors; Spotify loads only after "Load player" from the allowlisted embed URL; the protected lesson stays locked |
| 9 | Free course registration | one-click enrollment, no payment |
| 10 | Paid course (test fixture) | purchaser gets the audio and material |
| 11 | Refunded purchase | lesson locked; audio refused (403) |
| 12 | Lesson quiz | scenario and points; confirmation; server-graded 0% with answers and explanations (feedback "full") |
| 13 | Module assessment | timed (countdown), right/wrong-only feedback, passed |
| 14 | Retakes | attempt 2 of 3 passes; previous attempts listed |
| 15 | Written assignment | draft saved, explicit submission, read-only while waiting for review |
| 16 | Manual grading and feedback | Studio shows the full answer; Pass with feedback; the learner sees both |
| 17 | Configurable completion | checklist explains what's missing; the course completes once all requirements are met |
| 18 | Sequential unlocking | lesson 2 is closed with the reason until lesson 1 is complete |
| 19 | Existing learner progress | "1 of 3 lessons complete" and Continue intact |
| 20 | Existing certificates | listed with Download and Verify |
| 21 | New certificate | issued when the assessed course completes |
| 22 | My Learning | progress, cover, completed course with "Certificate available"; mobile without overflow |
| 23 | Repeated Studio saves | MP3 uploaded from the panel; two UI save rounds keep every block, the module assessment, rules, lesson order and final settings |
| 24 | Mobile and keyboard | Enter on "Play video" loads the player and moves focus into it; Space selects a quiz answer; no horizontal overflow on mobile |

**Phases 1–4 browser suite, rerun on the new code: 57 / 58.** The one difference is the old check that "audio is disabled". The approved Phase 5 decision deliberately changed that (audio is now selectable), so it's superseded, not a regression.

**Screenshots:** `docs/learning-expansion-5-8-screenshots/` (desktop and mobile, compressed).

## 6. Security findings

- **Fixed before release:** the history endpoint ignored snake_case parameters. This was only a functional problem, with no data exposure.
- **No new exposure found.**
  - **Questions and answers:** never in public, lesson or module payloads (tested).
  - **Submissions:** only the owner and `learning.manage` staff (tested).
  - **Protected files:** never on `/media`, never a stored path in a payload (tested in the browser and the API).
- **Token replay and expiry:**
  - stream and download tokens are hashed, scoped to their purpose, and bound to the material, lesson and user;
  - they are re-checked on every request;
  - forged tokens get a generic 404.
- **Concurrency:** assessment submission, attempt limits, media positions and assignment revisions are all protected by row locks, conditional updates or unique constraints.
- **Upload validation:** content-sniffed audio, size limit, MIME check, no temp files left behind (tested).
- **CSP:** `frame-src` gains exactly three player hosts: `open.spotify.com`, `w.soundcloud.com` and `embed.podcasts.apple.com`. The podcast frames are sandboxed and load only after consent or a click. No wildcard, and no `media-src` change: audio is same-origin.
- **Data protection:**
  - account deletion: all new user foreign keys are classified;
  - export: media positions, assessment attempts (scores only), open attempts, and assignment answers with feedback (reviewer id excluded).
- **Untouched:** the Phase 1 orders permission fix, Shop, Paystack, Resources, Circle, Lifetime, partner checkout, and the certificate safeguards (their suites pass).

## 7. Audio storage, Nginx and backups

- **Limits:** MP3 and M4A only, up to `MAX_PROTECTED_AUDIO_UPLOAD_SIZE` (default 50 MB). M4A must carry the `M4A `/`M4B ` brand. Some encoders write `isom`/`mp42`; those files are refused, and should be re-exported or converted to MP3.
- **Nginx, needed on the VPS but not applied:**
  - add the `location = /api/v1/learning/admin/materials/upload` block (`client_max_body_size 55m`) from `deploy/nginx/womenshapingfutures.conf.example`. Without it, uploads over 12 MB are rejected;
  - if you raise the audio limit above 50 MB, raise that location to match;
  - streaming needs no change: `proxy_pass` forwards `Range` headers, and Flask answers them.
- **Backups:**
  - audio sits in `PROTECTED_MEDIA_ROOT` with the documents, so back up that folder with the database;
  - plan for growth of about 0.5–1 MB per minute of audio (64–128 kbit/s);
  - new database tables are small text and JSON. Assignment answers are text, capped at 150,000 characters per revision.
- **No new storage system** was introduced.

## 8. Performance

**Bundles** (gzipped, before → after):

| Bundle | Before | After |
|---|---|---|
| Entry | 204.2 KB | 204.6 KB (+0.4 KB, the lazy route entries) |
| Learning renderers (lazy chunk) | 3.8 KB | 7.1 KB |
| Lesson page | 3.8 KB | 4.3 KB |
| My Learning | 3.5 KB | 4.1 KB |
| Studio program editor | 10.1 KB | 11.6 KB |
| Block editor | 13.3 KB | 15.4 KB |
| New Submissions page (lazy) | — | 2.4 KB |
| All JavaScript | 958 KB | 974 KB |

**Queries:**
- My Learning overview: a constant number of queries whatever the number of courses (asserted).
- Format inference: still **one grouped query** for any number of catalogue cards (Postgres `jsonb_path_exists` on lesson content).
- Material and quiz details on lesson payloads are looked up only when a lesson holds such blocks.

**Page loads:** the slowest local loads (networkidle) were about 1.2–1.4 s, on the dev server with a shared CPU.

## 9. Accessibility

- Native, keyboard-operable audio controls with a labelled speed control.
- Transcripts for audio and video.
- Assessments:
  - questions are fieldsets with legends;
  - numbered navigation with `aria-current` and answered or not-answered labels;
  - `role="timer"`, which becomes assertive in the final minute;
  - an `alertdialog` confirmation;
  - results in a `role="status"` region.
- Lock reasons, the completion checklist ("Done" / "Still to do" for screen readers) and the assignment word count are all exposed to assistive technology.
- Studio: the new controls carry accessible names.
- **Pre-existing, not changed:** the editor's shared `Field` labels aren't linked to their controls.

## 10. Known limitations

- **External players:** their playback isn't tracked (by design). Only protected audio resumes, and only for enrolled learners.
- **Assignments:** text only. File submissions need malware scanning, retention rules and grader download controls first. No in-line annotations or rubric scores yet: grading is pass/fail with feedback.
- **Quizzes:** no matching questions. A late submission after the deadline is graded on the saved answers; there's no auto-submit at 0:00.
- **Sequential unlocking:** a required lesson quiz doesn't hold back the next lesson in "one lesson at a time" mode. It still gates course completion.
- **Assignment revisions:** a new revision starts from the previous answer's text. Studio reviews the latest revision only, and older ones are read-only.
- **Rule changes:** the "Apply the new rules to them too" choice completes newly qualifying learners straight away, without sending the completion email. The email goes out on their next learning action.
- **`STUDIO_LEARNING_*.md`** describe these workflows for staff.

## 11. Remaining owner decisions

1. Add the Nginx upload location on the VPS (§7); decide whether 50 MB per audio file is right.
2. Is pass/fail with feedback enough, or do you want rubric scores for assignments (Phase 9+)?
3. Do you need file submissions for assignments, and with what malware scanning and retention?
4. In "one lesson at a time" mode, should a required lesson quiz have to be passed before the next lesson opens?
5. How long to keep assessment attempts and assignment answers after a course is retired (currently kept with the enrollment)?
6. Should completion emails be sent immediately when a rule change completes learners?

## 12. Deployment readiness

Ready to deploy once the prerequisites in `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md` §9 are done (fresh backup, `flask db upgrade`, Nginx upload location). No blocking issues.

**Deployment steps when approved:**
1. `flask db upgrade` (three additive migrations, `b4d6f8a0c2e3` → `e0a2c4e6f8b0`).
2. Build the frontend.
3. Add the Nginx upload location.
4. Check that `PROTECTED_MEDIA_ROOT` is backed up.

There are no new environment variables, unless you want limits other than the defaults.

## 13. Recommendations for Phases 9–12

| Phase | Scope | Notes |
|---|---|---|
| 9 | Paid partner-hosted courses and partner checkout | Reuse the course purchase pipeline with a partner flag. Keep "never WSF certificates" unless the owner changes policy. Needs contract terms. |
| 10 | Partner revenue sharing and payouts (manual first) | A ledger table fed by purchases and refunds, with monthly statements; automate payouts only after reconciliation is proven. Needs finance and legal approval. |
| 11 | Partner self-service publishing | A partner role limited to its own organisation's drafts; staff approval before publishing; upload quotas; reuse Studio and the protected storage. |
| 12 | Bundles, discount codes, affiliates | Price rules on Products with server-side validation; refund handling that keeps entitlements consistent; affiliate attribution without third-party trackers. |
| Later | Rubric grading, file submissions, matching questions, audio waveform and chapters | Each builds on Phases 5–7 without schema rewrites. |
