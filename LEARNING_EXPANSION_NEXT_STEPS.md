# WSF Learning Expansion: continuation checkpoint

Read this first in a new session. It replaces re-running the comprehensive capability audit.

> **Deployment status update (recorded after the fact; history below unchanged):**
> - Phases 1–8 were **deployed to production on 1 December 2026** at `0f7de55b805d195e7f2c44b0ba9f5cb714437131`, migration head `e0a2c4e6f8b0`.
> - The "Production" values below describe the state *before* that deployment.
> - Remaining work (original Phases 9–12 plus the newer hardening batches) is tracked in **`WSF_PLATFORM_HARDENING_PROGRESS.md`**, which is now the master roadmap.

**State at freeze:**
- **Development frozen after Phase 8.** Phases 9–12 have not been started.
- **Branch:** `claude/eloquent-mendel-b4cuif`.
- **Production:** `671cdcedff0ef242cd1d486f624f480fc6562d70`, database revision `e8f2b4d6a1c3`.
- **Deployment handover:** `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md`.
- **Detailed reports:** `docs/LEARNING_EXPANSION_PHASES_5-8_REPORT.md`. The Phases 1–4 report was delivered in the earlier session; its content is summarised in the deployment report.

## 1. Completed: Phases 1–8

| Phase | What it delivered | Key commits |
|---|---|---|
| 1 | `POST /api/v1/orders` is staff-only (`orders.manage`); Studio commerce workflows documented | `b1753fc` |
| 2 | Descriptive primary format (text, video, audio, mixed, external); block editor on every lesson type; Lesson summary and Article link blocks; omitted lesson content is kept | `42eea0e`, `73227b4` |
| 3 | Up to 12 video blocks per lesson (YouTube, Vimeo, Wistia, Loom) through the consent-gated player | `b00604d` |
| 4 | Protected learning materials (PDF, DOCX, XLSX, PPTX), with access-checked 10-minute links | `0c3ea55`, `d49e1b8`, `5dd80c5` |
| 5 | Audio blocks: external podcast embeds or links, and protected MP3/M4A with Range streaming re-checked on every request; resume; Audio-based format; format inference counts media blocks | `3ea7997`, `a3efee0` |
| 6 | Lesson quizzes, module assessments and the final assessment on one engine: attempt rules, weighting, scenarios, shuffling, server time limits, versioned attempts | `3cf7883`, `0b7e139`, `d0d1914` |
| 7 | Text assignments with drafts, revisions and manual review; configurable completion rules, versioned for current learners; optional sequential unlocking | `8ae55ae` |
| 8 | My Learning overview (to-dos and feedback, constant query count); "What's in this course"; full lesson player; certificate integration | `c192032`, `d0d1914` |

**Staff documentation:**
- `STUDIO_COMMERCE_WORKFLOWS.md`
- `STUDIO_LEARNING_MEDIA.md`
- `STUDIO_LEARNING_ASSESSMENTS.md`

## 2. Remaining: Phases 9–12 (not started)

| Phase | Scope |
|---|---|
| 9 | Paid partner-hosted courses and partner checkout |
| 10 | Partner revenue sharing and manual settlement (built in Batch D, simplified: derived earnings and one-step settlement records; no ledger) |
| 11 | Partner self-service publishing, with staff approval |
| 12 | Course bundles, discount codes, affiliate and sponsored courses |

Explicitly out of scope until the owner decides otherwise:
- a paid video streaming provider;
- AI grading;
- an unrestricted marketplace.

## 3. Outstanding owner decisions

1. **Nginx:** add the material-upload location on the VPS (exact block in the deployment report). Is 50 MB per document or audio file right?
2. **Assignments:** pass/fail with feedback, or rubric scores?
3. **File submissions:** needed? If so, with what malware scanning, size limits and retention?
4. **Sequential unlocking:** should a required lesson quiz have to be passed before the next lesson opens?
5. **Retention:** how long to keep attempts and assignment answers after a course is retired? Currently they're kept with the enrollment and deleted with the account.
6. **Completion emails:** should they be sent immediately when a rule change completes learners? Currently they're sent on the learner's next action.
7. **Partners:** commission model, contract terms, refund liability, tax and VAT treatment, and payout currency (KES/USD).
8. **Partner certificates:** may partner courses ever issue WSF certificates? Currently never, by policy and in code.
9. **Video hosting:** stay on YouTube, Vimeo, Wistia and Loom links, or adopt a paid DRM or streaming provider (§8)?

## 4. Learning partnership requirements (for Phases 9 and 11)

**Existing model:**
- `learning_programs.provider_organization_id` links to `organizations`.
- Partner courses never use WSF checkout, are never included in Lifetime or Circle, and never issue WSF certificates.
- See `app/services/learning_access.py`, `learning_certificates.program_issues_certificates`, and the checkout guards in `app/services/course_purchases.py`.

**Needed:**
- a contract record per partner: revenue share %, term, refund policy and payout details. Store references only; no bank data in WSF;
- a decision on whether partner-hosted courses are sold by WSF (merchant of record) or only listed (current behaviour);
- partner roles scoped to one organisation (a new permission set; today staff have `learning.manage` across all courses);
- moderation: partner drafts need staff approval to publish, with an audit log entry (`app/services/audit.log_action`).

## 5. Commerce expansion requirements (Phases 9, 10 and 12)

- **Course purchases today:**
  - `ResourcePurchase` rows with `learning_program_id`, created through the Paystack hosted checkout (`app/services/resource_payments.py`, `course_purchases.py`);
  - refunds are recorded through `app/services/purchase_delivery.revoke_purchase`;
  - entitlement goes through `learning_access.can_access_program_content`.
- **Bundles:** a Product that grants several programs. Refunding a bundle must revoke exactly those grants, while Lifetime and other purchases keep access.
- **Discount codes:** a server-side price calculation only, never trusting client prices; limits per code and per user; recorded on the payment for reconciliation.
- **Partner sales (built, simplified):** one row per verified payment, append-only refund records, earnings derived from them, and one-step manual settlement records. No ledger, no monthly statements.
- **Payment provider settings must not change** without owner approval. Currencies are configured in Studio → Settings → Payments.

## 6. Affiliate and sponsored course functionality (Phase 12)

- **Affiliate attribution:** a first-party referral code in the URL, stored on the checkout. No third-party trackers, and it must respect the consent categories in `frontend/src/utils/consent.js`.
- **Commission (built, simplified):** derived from verified conversions minus refunds; paid occasionally and recorded as a manual settlement, like partners.
- **Sponsored courses:** a sponsor organisation shown on the course page (reuse `organizations`), clearly labelled as sponsorship. Sponsorship never changes access or certificates unless the owner decides otherwise.
- **Disclosure:** the course page must state affiliate or sponsor relationships.

## 7. Partner reporting requirements

- **Existing reports:** `app/services/learning_reports.py` and Studio → Learning → Reports cover enrollments, completions and assessment outcomes. Staff only; no partner access.
- **Needed:**
  - a per-organisation report: enrollments, completions, revenue (gross, refunds, share);
  - CSV export;
  - partners see only their own courses and aggregated learner data. No learner emails without consent and a contract basis.
- Attempt and assignment data are personal data. Share only aggregates.

## 8. Deferred video hosting decisions

- **Today:** links only (YouTube nocookie, Vimeo, Wistia, Loom), shown through a consent gate. Unlisted links are **not** protection for paid content, and Studio says so.
- **Protected audio** uses WSF storage with re-checked Range streaming. The same pattern would work for short protected video, but bandwidth, transcoding and backup growth make a provider more sensible for video at scale.
- **Options to decide between:**
  - Vimeo or Wistia domain-restricted embeds (paid plans);
  - Cloudflare Stream or Mux signed URLs;
  - self-hosted HLS. Not recommended: transcoding pipeline, CDN and storage costs.
- **Needs:** a budget decision and a DPA with the provider. A new provider needs CSP `frame-src` or `media-src` entries in `backend/app/services/security_headers.py`.

## 9. Recommended implementation order

1. ~~Deploy Phases 1–8~~ (done 1 December 2026). Running the production acceptance checklist is still to be confirmed (tracked in the master roadmap).
2. Settle the owner decisions in §3, especially items 7–9.
3. ~~Phase 10 ledger groundwork~~: replaced in the Batch D simplification by derived earnings from verified sales and append-only refund records.
4. **Phase 9:** partner checkout, using the existing course-purchase pipeline with a partner flag.
5. **Phase 11:** partner roles and approval workflow.
6. **Phase 12:** bundles, then discounts, then affiliates and sponsorship.
7. Learning backlog: rubric grading, file submissions, matching questions.

## 10. Relevant source files and services

**Backend** (`backend/app`):

*Models*
- `models/learning.py`: program, module and lesson. Program fields include `primary_format`, `final_assessment*`, `completion_rules` and `sequential_unlock`; modules have `assessment`.
- `models/learning_enrollment.py`: enrollment (with `completion_rules`), lesson progress, assessment attempts and media positions.
- `models/learning_material.py`, `models/learning_assessment.py`, `models/learning_assignment.py`, `models/learning_certificate.py`.

*Services*
- **Content blocks:** `services/content_blocks.py` — block sanitisers (`LEARNING_BLOCK_SANITIZERS`), `public_lesson_content`, `with_video_embeds`, `with_material_details`.
- **Media:**
  - `services/video_embed.py`, `services/audio_embed.py`, `services/security_headers.py` (CSP);
  - `services/learning_materials.py`: protected files, audio sniffing, tokens, the access rule;
  - `services/resource_downloads.py`: the protected storage primitives;
  - `services/media_usage.py`: protection against deleting media that's in use.
- **Assessments and progression:**
  - `services/learning_quizzes.py`: the assessment engine;
  - `services/learning_assessments.py`: knowledge checks and the final-assessment wrappers;
  - `services/learning_assignments.py`;
  - `services/learning_progression.py`: completion rules and sequential unlocking.
- **Enrollment, access and certificates:**
  - `services/learning_enrollments.py`: enroll, completion, the assessment and assignment orchestration, the My Learning overview;
  - `services/learning_access.py`: who can access what;
  - `services/learning_certificates.py`;
  - `services/learning_catalog.py`: stats and format inference.
- **Commerce:** `services/course_purchases.py`, `services/resource_payments.py`, `services/purchase_delivery.py`.
- **Privacy:** `services/account_privacy.py` (export and deletion, `FK_TREATMENT`).

*API*
- `api/v1/learning.py`: public, Studio, materials, streaming, attempts and submissions;
- `api/v1/learning_enrollments.py`: learner endpoints;
- `api/v1/orders.py`.

*Migrations:* `migrations/versions/` — the chain since production is in the deployment report.

**Frontend** (`frontend/src`):
- `pages/LearningLessonPage.jsx`, `LearningProgramDetailPage.jsx`, `AccountLearningPage.jsx`, `LearningPage.jsx`;
- `pages/admin/AdminLearningProgramEditor.jsx`, `AdminLearningSubmissions.jsx`;
- `components/learning/`: `LearningBlocks.jsx`, `learningRenderers.js`, `AudioBlock.jsx`, `AssessmentRunner.jsx`, `AssignmentBlock.jsx`, `FinalAssessment.jsx`, `CompletionChecklist.jsx`, `CourseContents.jsx`, `useAssessmentStates.js`;
- `components/cms/ArticleBlockEditor.jsx` (block editors), `QuestionListEditor.jsx`, `AssessmentSettingsFields.jsx`;
- `api/learning.js`, `api/learningEnrollments.js`;
- `utils/audioEmbed.js`, `utils/videoEmbed.js`, `utils/assessments.js`, `utils/learningProgramPayload.js`.

**Tests:**
- backend: `backend/tests/test_learning_expansion_phase2.py` … `_phase8.py` (Phases 2–8), the order tests for Phase 1, and the existing `test_learning_*.py`;
- frontend: `*.test.js` next to the sources.

**Test harness notes:**
- Tests need Postgres: `TEST_DATABASE_URL`, one database per parallel shard.
- They also need a built `frontend/dist/index.html` (SPA shell tests).
- In tests, write through the test's own session and call `db.session.expire_all()`. A nested `app.app_context()` gets a different scoped session and goes stale.

## 11. Known technical debt

- The shared `Field` component in `AdminLearningProgramEditor.jsx` doesn't link its label to the control. New controls carry their own `aria-label`.
- 69 pre-existing lint warnings, mostly `set-state-in-effect`.
- `ResourceDownloadToken` redemption doesn't re-check entitlement. Learning materials do, so Resources could adopt the same rule.
- The example Nginx file sends the protected-upload locations to port 8020 while `/api/` uses 8000. Check against the live config.
- The derived format uses `jsonb_path_exists` (Postgres 12 or later; already required by `media_usage`).
- Assignment answers are text only. File submissions would need a scanning pipeline.
- No auto-submit when an assessment's time runs out: late answers are graded on what was saved in time.
- The date-dependent baseline test `test_circle_payment_activation.py::…::test_same_plan_renewal_extends_from_existing_future_end_date` fails on untouched production code and needs a fixed clock. Don't change Circle payment behaviour to fix it.
