# WSF platform hardening: progress and continuation

**Read this first when resuming.** This is the **master roadmap** for the original Learning Expansion (LE) and the Platform Hardening batches (HB). It replaces re-investigating the incidents described in the brief.

## Status: deployment vs development

| | Deployment (production) | Development (branch `claude/eloquent-mendel-b4cuif`) |
|---|---|---|
| Learning Expansion Phases 1–8 | **Deployed 1 December 2026** at `0f7de55b805d195e7f2c44b0ba9f5cb714437131`, migration head `e0a2c4e6f8b0` | complete |
| Platform Hardening Batch A | **not deployed** | complete at `984b55876249e5e059ea39bef66ee7a928b0a54e`, tested |
| Platform Hardening Batch B | **not deployed** | in progress: B1 (`3a12166`), B2 (`d0bd7b1`) and B3 complete and tested; B4 (wider CMS audit) to do |
| Batches C–E, including original Learning Expansion Phases 9–12 | — | see the roadmap below |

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
| **A** Critical CMS reliability | page-editor data loss, unsaved changes, save reliability, Learning Outcomes limits | — | — | **Complete, tested, not deployed** |
| **B** Recovery and wider CMS protection | page (then Article) revision view and restore; Article and Learning editor protection; remaining field limits and silent truncation; wider persistence audit | — | A (shared editor utilities) | **In progress** |
| **C** Legal, privacy, learning administration | legal inventory for LE features; postal-address visibility; policy-page coverage; consent verification; large-curriculum usability; structured-import assessment | — | B (revisions for legal pages) | Not started |
| **D** Original Learning Expansion | **LE 9** partner-hosted paid courses and checkout, **LE 10** revenue ledger and payouts, **LE 11** partner self-service publishing, **LE 12** bundles, discounts, affiliates, sponsorship, with partner and commerce reporting | LE 9–12 | B/C (editor safety for partners); owner decisions O1–O12 | Not started; the **LE 10 ledger groundwork comes before LE 9 checkout** |
| **E** Security, accessibility, final readiness | platform security review; accessibility; full backend regression; browser acceptance; handover | — | all | Not started |

**Recommended order inside HB-D** (from `LEARNING_EXPANSION_NEXT_STEPS.md` §9):
1. owner decisions;
2. LE 10 ledger groundwork (append-only, no payouts);
3. LE 9 partner checkout;
4. LE 11 partner roles and approval;
5. LE 12 bundles, then discounts, then affiliates and sponsorship.

## Requirement traceability: original Learning Expansion Phases 9–12

Status values: **Not started** / **Partial (existing foundation)** / **Done**.

| LE | Requirement | Status | HB | Depends on | Owner decision | Acceptance criteria | Deferred |
|---|---|---|---|---|---|---|---|
| 9 | Partner-owned programs (provider organisation) | **Partial:** `learning_programs.provider_organization_id`; partner courses are listed, never sold by WSF | D | — | O7, O8 | owner, provider, instructor, host, certificate issuer, enrolment, payment and support shown on the course page | — |
| 9 | Partner contracts and commercial arrangements | Not started | D | ledger | O7 | a contract record per partner (references only, no bank data); active and expired states | contract files |
| 9 | Partner-hosted **paid** programs through WSF checkout | Not started (deliberately blocked today) | D | ledger; O7 merchant of record | O7 | purchase through the existing course-purchase/Paystack pipeline with a partner flag; amount and currency integrity; no new payment flow | — |
| 9 | Clear provider and ownership attribution | **Partial:** provider shown; no "who sells / who supports" facts | D (or C) | — | — | every partner course page states owner, provider, sale, certificate and support | — |
| 9 | Partner access exclusions (no Circle or Lifetime) | **Done** in code (`learning_access`, `course_purchases` guards), tested | — | — | change only with O8 | stays enforced, re-tested in HB-E | — |
| 9 | Refund responsibility and boundaries | Not started | D | ledger | O7 | refund recorded against the ledger; entitlement revoked as for WSF courses | — |
| 9 | Certificate ownership rules | **Done:** partner courses never issue WSF certificates (tested) | — | — | O8 to change | unchanged unless O8 | — |
| 10 | Append-only partner revenue ledger | Not started | D (first) | — | O7 | entries never updated or deleted; one entry per captured payment and per refund; idempotent on the payment reference | — |
| 10 | Captured-payment and refund-adjustment entries | Not started | D | ledger | — | created by the existing payment verification and refund recording; reconcile to payments | — |
| 10 | Configurable revenue share | Not started | D | ledger | **O7 (percentages)** | stored per contract, effective-dated; no default invented | — |
| 10 | Monthly statements, per currency | Not started | D | ledger | O7 | KES and USD separate, never summed; CSV export with formula-injection protection | — |
| 10 | Manual payout recording and reconciliation | Not started | D | ledger | O7 | payouts recorded by staff with a reference; balance = earnings − refunds − payouts | — |
| 10 | Automated payouts | **Deferred** | — | — | **O13** separate approval | — | until approved |
| 11 | Organisation-scoped partner roles | Not started | D | — | O9 | a partner user sees only their own organisation's programs and drafts; enforced on every endpoint (tested) | — |
| 11 | Partner draft creation and staff approval before publishing | Not started | D | roles; HB-B editor safety | O9 | partners cannot publish; staff approve or return; audit log | — |
| 11 | Moderation, audit history, organisation permissions | Not started | D | roles | — | every partner action audited | — |
| 11 | Aggregate partner reporting and secure exports | **Partial:** staff-only reports (`learning_reports.py`) | D | roles | O10 (data sharing) | aggregates only; no learner emails; exports authorised and formula-safe | — |
| 11 | No cross-organisation data access | Not started | D/E | roles | — | negative tests for every partner endpoint | — |
| 12 | Products granting access to several programs (bundles) | Not started | D | ledger (if partner) | O11 | the purchase grants exactly the listed programs; existing purchases and memberships respected | — |
| 12 | Bundle entitlements; refund revokes exactly those grants | Not started | D | bundles | O11 | Lifetime and other purchases keep access after a bundle refund | — |
| 12 | Discount codes: server-side price, usage and per-user limits, reconciliation | Not started | D | — | **O11 (amounts)** | price computed only on the server; limits enforced under concurrency; code recorded on the payment | — |
| 12 | Affiliate referral codes and first-party attribution | Not started | D | ledger | O12 | no third-party trackers; respects consent categories | — |
| 12 | Affiliate commission ledger, refund-adjusted | Not started | D | ledger | **O12 (percentages)** | as for the partner ledger | — |
| 12 | Sponsored programs, sponsor attribution, disclosures | Not started | D | — | O12 | sponsor shown and labelled; never changes access or certificates | — |
| 12 | Relevant reporting | Not started | D | above | — | per currency; metric definitions documented | — |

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
| O16 | Legal wording of policies (with professional review) | HB-C |

## Technical debt and carried-over items

**D** = confirmed defect; **R** = risk; **F** = feature request; **V** = verification task.

| Item | Kind | Plan |
|---|---|---|
| `ResourceDownloadToken` (premium Resources) doesn't re-check entitlement when used; learning materials do | **R, security** | HB-E: assess and align with the learning-materials rule (re-check at redemption), with tests |
| Learning editor: shared `Field` labels not linked to controls | **D, accessibility** | HB-B/E: link labels in `AdminLearningProgramEditor.jsx` |
| Unlisted video links don't protect paid content (documented in Studio) | R | owner decision O14 |
| Assignments are text only | F | O3 |
| File submissions need malware scanning, limits and retention | F | O3; nothing built without approval |
| Rubric grading | F | O2 |
| Matching questions | F | later, accessibility design first |
| Retention of assessment and assignment records | V/F | O5; HB-C privacy review |
| Completion email sent on the next action after a rule change | known behaviour | O6 |
| No auto-submit when an assessment's time runs out | known behaviour | documented; revisit only if requested |
| Date-dependent `test_circle_payment_activation::…future_end_date` | **D (test only)** | HB-E: fix the test with a fixed clock; no change to Circle payment behaviour |
| 69 pre-existing lint warnings (mostly `set-state-in-effect`) | debt | don't add new ones; reduce only where touched |
| Production acceptance checklist for the 1 December deployment | **V** | owner confirms; repeated in HB-E |
| Full backend regression | **V** | last complete run: 4,359 passed and 1 failed (the date test) on the deployed code; next full run at the end of HB-B, then HB-E |
| Browser Back not blockable under `<BrowserRouter>` | R (mitigated by the safety copy) | HB-E: assess a move to a data router |

## Confirmed issues

**C** = confirmed in code or a test; **R** = potential risk; **O** = optional improvement.

| # | Kind | Issue | Status |
|---|---|---|---|
| A1 | C, data loss | **Mark reviewed replaced the whole editable form** with the server copy (`AdminPageEditor.jsx`, `setForm(toForm(saved))` in the review handler). The next Save stored the old content. This was the production incident (Cookie Policy 70 blocks and Editorial Policy 106 blocks saved as 6). | **Fixed** |
| A2 | C, data loss | The page save also called `setForm(toForm(saved))` after the `await`, so text typed while a save was in flight was overwritten. The Learning Program save had the same pattern. | **Fixed** (both editors) |
| A3 | C, data loss | **An expired session during a save** led to a full reload to `/login` (`redirectToLogin`), or a cleared session that made the Studio route guard leave the editor. Either way the editor and its unsaved work were gone. | **Fixed** for page editor writes (`keepSessionOnAuthFailure`). Other editors: Batch B. |
| A4 | C | No unsaved-changes detection or navigation protection in the page editor: refresh, links, Back. | **Fixed** (Pages). Other editors: Batch B/7. |
| A5 | C, publishing | **"Save draft" on a published page called the status endpoint with `draft`,** taking a live legal page offline whenever someone saved text. | **Fixed:** "Save changes" keeps the status; going offline is a separate, confirmed action. |
| A6 | C | Content and its revision snapshot were committed separately, so a save could exist without its revision (create, update, status). | **Fixed:** one transaction. |
| A7 | C | No concurrency protection: two tabs or two admins silently overwrote each other. | **Fixed (Pages):** optional `expectedUpdatedAt` gives 409 `edit_conflict`; the editor shows a conflict panel. Backward compatible. |
| A8 | C | **Learning Outcomes:** the 12-item limit wasn't shown before saving (the production 422). The textarea dropped empty lines on every keystroke, so **Enter didn't start a new line**. | **Fixed:** live `n/12` counter, per-line limit (300 characters), save blocked before any request, Enter works. |
| A9 | C, silent truncation | **Skills were silently cut to 12** (`slice(0, 12)`). | **Fixed:** counter and blocking message (12 items, 60 characters each). |
| A10 | C | The page editor showed no limits (title 200, slug 140, internal name 200). | **Fixed:** counters and validation. |
| B1 | C | Revision history shows metadata only; there is no way to view or restore old content (`page_revisions.data` holds full snapshots). Seeded pages had no snapshot of their current state at all. | **Fixed (B1):** view, compare, load into the editor, save as a new version; the untracked current state is recorded before the first change. |
| B2 | R | Other Studio editors (Articles, People, Learning curriculum, Products, Homepage, …) haven't been checked for the A1–A4 patterns. | Articles **fixed (B2a)**; the rest: Batch B4 (Phase 7) |
| B2a | C, data loss | **Article editor:** every workflow action (Submit for review, Request changes, Move to draft, Approve, Schedule, Reschedule, Unschedule, Publish now, Archive) did `setForm(toForm(saved))`, replacing unsaved edits; the save did the same after the `await`. No unsaved-changes guard, no concurrency check, an expired session redirected to `/login`. | **Fixed (B2):** workflow actions disabled (reason shown) while there are unsaved edits; stale-save fix; guard and dialog; per-tab safety copy with recovery (workflow state never restored from it); `expectedUpdatedAt` → 409 `edit_conflict` with load-newer / keep-mine; session kept on auth failure; a slug change now moves the editor to the new URL. |
| B3 | C, silent truncation | Sanitiser limits (knowledge checks 5 questions, options 6, prompt 300, …) were enforced by silently cutting content; Studio list fields dropped lines while typing; `maxLength` inputs cut pastes. | **Fixed (B3):** see `STUDIO_CONTENT_LIMITS.md`. |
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

## Known limitations after Batch A

- **Browser Back** can't be intercepted under `<BrowserRouter>`. The page is left, but the per-tab safety copy is offered on return. A full fix would mean moving to a data router (`createBrowserRouter`), a wider change deferred to Batch E only if justified.
- **The safety copy is per tab.** A different tab or browser won't see it; closing the tab ends it. That's deliberate, for confidentiality on shared computers.
- **Conflict comparison** shows that a newer version exists, but not a side-by-side diff yet. Revision view (Batch B) adds inspection.
- **Only the page editor and the Learning Program metadata form** have these protections. Others are Batch B/7.

## Migration and deployment considerations (Batch A)

- **No database migration, no new dependency, no environment variable, no Nginx or CSP change.**
- Backend and frontend must be deployed together. An older frontend still works with the new backend; the new frontend sends a field the old backend would reject with 422.

## Continuation instructions

1. B1 (page revisions) and B2 (Article editor) are done; see "Batch B progress".
2. B3 is done (`STUDIO_CONTENT_LIMITS.md`). B4a (Learning course editor) and B4b (all other record editors, via `useStudioEditorSafety` and `PublishingActions`) are done. Remaining B4 work:
   - (B4c, Article revision view and restore, is done.)
   - Then the end-of-Batch-B regression: full backend, full frontend, browser scripts B2/B4a/B4b (B1 needs a fresh seed), and lint/build against the baseline of 69.
3. Keep using `wsf-editor-draft:<user>:<type>:<id>`, so the inventory entry stays accurate.
4. Browser fixtures: a local seed reproduces the production page state (page ids 5 and 6 with 6 blocks).
