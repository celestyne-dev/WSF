# WSF Learning Expansion Phases 1–8: deployment handover

> **Deployment status update (recorded after the fact; history below unchanged):**
> - Phases 1–8 were **deployed to production on 1 December 2026** at `0f7de55b805d195e7f2c44b0ba9f5cb714437131`, migration head `e0a2c4e6f8b0`.
> - The "Production" values below describe the state *before* that deployment.
> - Remaining work (original Phases 9–12 plus the newer hardening batches) is tracked in **`WSF_PLATFORM_HARDENING_PROGRESS.md`**, which is now the master roadmap.

| | |
|---|---|
| **Branch** | `claude/eloquent-mendel-b4cuif` |
| **Final code commit** (last code change; everything after it is documentation) | `a3efee0721c619c263feca6fb84acdc7d509e8f5` |
| **Final release commit** | the branch head, the commit that adds this file. Its hash is given in the handover message and with `git log -1 origin/claude/eloquent-mendel-b4cuif`. |
| **Production code** | `671cdcedff0ef242cd1d486f624f480fc6562d70` |
| **Production database revision** | `e8f2b4d6a1c3` |
| **Target database revision** | `e0a2c4e6f8b0` |
| **Phases 1–4 checkpoint** | `5dd80c590f84739bfaf7e2be026189c300a81e10` |

**Not done:**
- nothing deployed;
- no VPS, production database, live Nginx or payment-provider change;
- no live payment or email.

**Development is frozen after Phase 8.** Phases 9–12 are not started; see `LEARNING_EXPANSION_NEXT_STEPS.md`.

## 1. Implementation summary

| Phase | Delivered |
|---|---|
| 1 | Manual orders are staff-only: `POST /api/v1/orders` needs `orders.manage`. Commerce workflows documented. |
| 2 | Optional descriptive primary format (Mixed media is the default for new courses; existing courses keep the automatic label). Block editor on every lesson type. Lesson summary and Article link blocks. Saving without a lesson's content keeps it. |
| 3 | Up to 12 video blocks per lesson (YouTube, Vimeo, Wistia, Loom), consent-gated, link-only, embed URL worked out on the server. |
| 4 | Protected learning materials (PDF, DOCX, XLSX, PPTX) in protected storage. 10-minute hashed links, re-checked when used. Public download only when opted in on an open lesson. |
| 5 | Audio blocks: Spotify, SoundCloud and Apple Podcasts embeds or plain links, and protected MP3/M4A uploads streamed with HTTP Range and re-checked on every request. Speed control, transcript, opt-in download, resume. Audio-based format. Format inference counts media blocks. |
| 6 | Lesson quizzes, module assessments and the final assessment on one server-scored engine: attempt limits, best or latest score, weighting, scenarios, shuffling, server-enforced time limits, feedback levels, autosave and resume, duplicate-safe submission, versioned history. |
| 7 | Text assignments with drafts, revisions and manual staff review with feedback. Configurable completion requirements, versioned for current learners. Optional sequential unlocking (off by default). |
| 8 | My Learning overview of to-dos and feedback (constant query count). "What's in this course". Full lesson player. Certificates issued through the existing service under the new rules. |

**Detail:**
- `docs/LEARNING_EXPANSION_PHASES_5-8_REPORT.md`. The Phases 1–4 report was delivered in the earlier session; its key facts are in this file.
- Staff guides:
  - `STUDIO_COMMERCE_WORKFLOWS.md`
  - `STUDIO_LEARNING_MEDIA.md`
  - `STUDIO_LEARNING_ASSESSMENTS.md`

## 2. Final test results

| Check | Result |
|---|---|
| **Full backend suite**: clean worktree of `d0d1914`, 4 isolated Postgres databases, complete frontend build | **4,359 passed, 1 failed, 0 skipped** (163 test files) |
| └ the 1 failure | `test_circle_payment_activation.py::TestActivationNewAndRenewal::test_same_plan_renewal_extends_from_existing_future_end_date`. **Confirmed baseline failure:** it fails identically on untouched production `671cdce`. It hard-codes an end date of 30 Nov 2026, which is now in the past. Not a regression; Circle payment code was not changed. |
| Regressions found by full and browser runs | all fixed: `5dd80c5` (Phase 4), `0b7e139` (Phase 6 summary), `d0d1914` (history parameters), `a3efee0` (audio resume) |
| Commits after the full run | `a3efee0` changes **frontend only** (`AudioBlock.jsx` plus its test), and the rest are documentation. **No backend file changed after `d0d1914`**, so the full run covers the final backend code exactly. |
| Frontend tests (`node --test`) | **331 / 331** pass (final code) |
| Lint (oxlint) | **69 warnings, 0 errors**, the same as the production baseline |
| Production build (`vite build`) | passes |
| `npm audit` and `npm audit --omit=dev` | **0 vulnerabilities** for both; no dependency changes since production |
| `git diff --check 671cdce..HEAD` | clean |
| Migration round trips | pass (§3) |
| **Browser, Phases 5–8** (24 scenarios, desktop 1440 px and mobile 390 px, final code) | **85 / 85** checks, no page errors |
| **Browser, Phases 1–4** suite rerun on the new code | 57 / 58. The one difference is the old "audio disabled" check, deliberately superseded by the approved Phase 5 decision. |
| Earlier, Phases 1–4 (full backend run at `d49e1b8`) | 4,333 passed and 2 failed: the same baseline Circle test, plus a regression fixed in `5dd80c5` |

## 3. Migrations, in upgrade order (production is at `e8f2b4d6a1c3`)

| # | Revision | Phase | Adds |
|---|---|---|---|
| 1 | `f2b4d6a8c0e1` | 2 | `learning_programs.primary_format` (nullable, CHECK) |
| 2 | `a3c5e7f9b1d2` | 4 | `learning_materials`, `learning_material_tokens` |
| 3 | `b4d6f8a0c2e3` | 5 | `learning_material_tokens.purpose`, `learning_media_positions` |
| 4 | `c6e8a0b2d4f6` | 6 | `learning_modules.assessment`, `learning_programs.final_assessment_settings`, attempt context columns (`scope` defaults to `final`), `learning_assessment_sessions`, `learning_assessment_versions` |
| 5 | `e0a2c4e6f8b0` | 7 | `learning_programs.completion_rules` and `sequential_unlock` (defaults to `off`), `learning_enrollments.completion_rules`, `learning_assignment_submissions` |

**All five only add things.** Existing rows keep their exact values, and the defaults reproduce current behaviour. The round trip (upgrade, downgrade, re-upgrade from `e8f2b4d6a1c3` and from `a3c5e7f9b1d2`) was tested on seeded data. Phases 1, 3 and 8 have no migration.

**Upgrade:**

```bash
cd /var/www/womenshapingfutures/backend && source venv/bin/activate && flask db upgrade
```

Then confirm:

```bash
flask db current
```

It should print `e0a2c4e6f8b0 (head)`.

## 4. Dependencies and environment variables

- **No new Python or npm dependencies.** `requirements*.txt`, `package.json` and `package-lock.json` are unchanged since production.
- PostgreSQL 12 or later (`jsonb_path_exists`; already required by the existing media-usage guard).
- **New optional environment variables** (backend `.env`). The defaults are the recommended values, so nothing is required:

| Variable | Default | Meaning |
|---|---|---|
| `MAX_PROTECTED_AUDIO_UPLOAD_SIZE` | `52428800` (50 MB) | maximum size of a protected MP3 or M4A |
| `LEARNING_AUDIO_STREAM_TOKEN_TTL_MINUTES` | `30` | life of a playback link (re-checked on every request) |

- **Existing variables used unchanged:**
  - `PROTECTED_MEDIA_ROOT`;
  - `MAX_PROTECTED_UPLOAD_SIZE` (50 MB, also the document limit);
  - `RESOURCE_DOWNLOAD_TOKEN_TTL_MINUTES` (10, download links).
- `MAX_CONTENT_LENGTH` is now the largest of the image, document and audio limits (unchanged at the defaults).

## 5. Nginx (example: `deploy/nginx/womenshapingfutures.conf.example`)

**Required change:** add this exact block next to the existing `location = /api/v1/resources/uploads/protected` block (line 101 of the example; the new block is lines 111–122):

```nginx
    # Learning expansion Phase 4: protected learning materials use the same
    # storage and limit. Until this block is added on the server, material
    # uploads are capped by the general 12m limit below.
    location = /api/v1/learning/admin/materials/upload {
        client_max_body_size 55m;
        proxy_pass http://127.0.0.1:8020;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
```

**Use the same upstream port as the live config's existing protected-upload block.** The example uses `8020` for both; the example's general `/api/` block uses `8000`.

To apply:

```bash
sudo nginx -t
```

```bash
sudo systemctl reload nginx
```

**Without this block,** uploads of documents or audio larger than about 12 MB are refused by Nginx. Smaller files work.

**No other Nginx change is needed:**
- **audio streaming** uses the existing `/api/` proxy, which forwards `Range` and `If-Range` and returns Flask's `206` responses unchanged;
- don't enable `proxy_cache` for `/api/v1/learning/materials/`: the responses are `private, no-store`;
- `proxy_buffering` may stay at its default.

If you raise `MAX_PROTECTED_AUDIO_UPLOAD_SIZE` or `MAX_PROTECTED_UPLOAD_SIZE` above 50 MB, raise `client_max_body_size` in **both** exact-match blocks to a few MB above the new limit.

## 6. Upload, streaming and storage requirements

| | Learning materials | Protected audio |
|---|---|---|
| Formats | PDF, DOCX, XLSX, PPTX (content-checked) | MP3 (ID3 plus MPEG frame), M4A (`ftyp` brand `M4A `/`M4B `), content-checked |
| Size limit | 50 MB (`MAX_PROTECTED_UPLOAD_SIZE`) | 50 MB (`MAX_PROTECTED_AUDIO_UPLOAD_SIZE`), about 50 min at 128 kbit/s |
| Upload endpoint | `POST /api/v1/learning/admin/materials/upload` (Studio, `learning.manage`, 30 per minute) | same |
| Delivery | `GET /api/v1/learning/materials/download/<token>`: attachment, 10-minute token | `GET /api/v1/learning/materials/stream/<token>`: inline, **HTTP Range / 206**, 30-minute token, re-checked on **every** request |
| Stored as | `resource_<uuid>.<ext>` | `learning_audio_<uuid>.<ext>` |

**Shared requirements:**
- **Storage:** the existing `PROTECTED_MEDIA_ROOT`, outside the web root and never served by Nginx directly. The app user needs read and write access. No new storage system.
- **Deletion:** a file can't be deleted while any lesson block places it. Once unreferenced, it is removed only after its row is deleted.

## 7. Backups

- `deploy/backup/wsf-backup.sh` already archives `PROTECTED_MEDIA_ROOT` together with the database (`DEPLOYMENT.md` §10). **No change is needed.**
- **Growth:**
  - audio is about 0.5–1 MB per minute;
  - documents vary;
  - the new tables are small (text and JSON; assignment answers are at most 150,000 characters per revision).
- Watch the size of the off-site backup bucket if audio is used heavily.

## 8. CSP

- **Managed by the app** (`backend/app/services/security_headers.py`), not by Nginx. Currently report-only unless `CSP_MODE=enforce`.
- **The only change:** `frame-src` gains exactly `https://open.spotify.com`, `https://w.soundcloud.com` and `https://embed.podcasts.apple.com`, for the consent-gated podcast players.
- Protected audio is same-origin, so `media-src 'self'` is unchanged.
- **No Nginx CSP change is needed.** If the live Nginx config adds its own CSP header, add the same three hosts there.

## 9. Deployment prerequisites

1. Take a fresh backup (database plus `PROTECTED_MEDIA_ROOT`) and confirm that it restores.
2. Check out branch `claude/eloquent-mendel-b4cuif` at the final release commit.
3. Backend: install from the unchanged requirements, then `flask db upgrade` (§3).
4. Frontend: `npm ci && npm run build`, then deploy `dist/`.
5. Add the Nginx block (§5), check with `nginx -t`, then reload.
6. Restart the Gunicorn services.
7. Confirm `flask db current` shows `e0a2c4e6f8b0`.

## 10. Production acceptance checklist (test accounts only, no real payments)

- [ ] **Existing courses:** catalogue and course pages look as before. Text courses have no new section; labels are unchanged.
- [ ] **Existing learners:** My Learning shows the same progress, Continue links and certificates (Download PDF, Verify).
- [ ] **Studio, new course:** the format defaults to Mixed media. Save, reopen and save again: nothing is lost.
- [ ] **Studio, materials:** upload a PDF over 12 MB (proves Nginx) and an MP3, and place them in a lesson. Deleting a placed file is refused.
- [ ] **Learner, protected audio:**
  - it plays, and seeking works (206 in the browser network tab);
  - speed and transcript work;
  - download appears only when allowed;
  - reload resumes at the saved position.
- [ ] **Anonymous visitor:** protected audio and files are refused except on opt-in preview lessons. The podcast player loads only after "Load player" or consent.
- [ ] **Video and podcast players** load. With `CSP_MODE=enforce`, check the CSP report endpoint shows no new violations.
- [ ] **Quiz:** start, answer, submit (confirmation), feedback, retake, attempt limit, previous attempts.
- [ ] **Module assessment** after the module's last lesson. **Timed assessment:** the countdown shows.
- [ ] **Assignment:** draft, then submit, then Studio → Submissions review, then the learner sees the feedback.
- [ ] **Completion rules:** the checklist shows; completing the requirements completes the course and issues a certificate (verified email).
- [ ] **Sequential unlocking:** on a test course, later lessons are locked until the earlier ones are complete.
- [ ] **Refunded test purchase:** content and audio refused. A Lifetime member keeps access.
- [ ] **Unchanged areas:** Shop and Paystack test-mode checkout, premium Resource downloads, Circle access, and `POST /api/v1/orders` refused for non-staff.
- [ ] **Account export** includes the learning records; account deletion still works.

## 11. Rollback

**Code:** redeploy `671cdcedff0ef242cd1d486f624f480fc6562d70`, both backend and the frontend build.

**Database:**

```bash
flask db downgrade e8f2b4d6a1c3
```

The downgrade runs the five migrations in reverse. **Data lost on downgrade:**

| Revision | Lost |
|---|---|
| `e0a2c4e6f8b0` | all assignment answers, reviews and feedback; completion rules (courses fall back to the original rule); sequential unlocking. Completion dates and certificates already issued are kept. |
| `c6e8a0b2d4f6` | module assessments; lesson-quiz and module attempts (final-assessment attempts are kept); open attempts and saved answers; question version snapshots; final-assessment rules (back to unlimited, best score) |
| `b4d6f8a0c2e3` | listening positions; active playback links (they expire) |
| `a3c5e7f9b1d2` | the learning-material records. **The files stay** in `PROTECTED_MEDIA_ROOT`, unreferenced; restore from backup if needed. |
| `f2b4d6a8c0e1` | chosen primary formats (automatic labels return) |

- Lesson JSON blocks (video, audio, material, quiz, assignment) stay in the database. Older code ignores them and shows nothing for them.
- **Prefer restoring the pre-deployment backup** over a downgrade if new data must be kept for a later retry.

## 12. Known limitations

- **External media:**
  - external video and audio aren't tracked (by design);
  - unlisted video links don't protect paid content (Studio says so).
- **Assignments:** text only; pass/fail with feedback (no rubric scores).
- **Assessments:**
  - no matching questions;
  - a timed attempt isn't auto-submitted at 0:00: answers saved in time are graded.
- **Completion and unlocking:**
  - in one-lesson-at-a-time mode, a required quiz doesn't hold back the next lesson (it does gate completion);
  - when a rule change completes learners immediately, the completion email is sent on their next action.
- **Audio files:** M4A files with `isom`/`mp42` brands are refused; re-export or convert to MP3.
- **Pre-existing:**
  - the Studio `Field` labels aren't linked to their controls;
  - the date-dependent Circle renewal test (§2).

## 13. Outstanding security and privacy concerns

- **No open security findings** in Phases 1–8.
- **Privacy:**
  - assignment answers and attempt scores are personal data, visible to the learner and to `learning.manage` staff only;
  - they're included in the account export and deleted with the account;
  - **retention after a course is retired is an owner decision** (currently kept with the enrollment).
- **Operational:** the Nginx block (§5) must use the correct upstream port.
- **Existing difference:** `ResourceDownloadToken` (premium Resources) still doesn't re-check entitlement when a link is used. Learning materials and audio do.

## 14. Final deployment readiness verdict

**Ready to deploy, once the prerequisites in §9 are done.**
- Nothing blocks deployment.
- The only failing backend test is a confirmed, date-dependent baseline failure that also fails on production today.
- Recommended: deploy at a quiet time with a fresh backup, add the Nginx block in the same change window, then run the acceptance checklist (§10) before announcing the new features.

## 15. Paths

**Deployment documentation:**
- `DEPLOYMENT.md`
- `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md` (this file)
- `docs/LEARNING_EXPANSION_PHASES_5-8_REPORT.md`
- `docs/learning-expansion-5-8-screenshots/`
- `LEARNING_EXPANSION_NEXT_STEPS.md`

**Staff guides:**
- `STUDIO_COMMERCE_WORKFLOWS.md`
- `STUDIO_LEARNING_MEDIA.md`
- `STUDIO_LEARNING_ASSESSMENTS.md`

**Configuration examples:**
- `deploy/nginx/womenshapingfutures.conf.example` (new block at lines 111–122)
- `deploy/backup/wsf-backup.sh`, `deploy/backup/backup.env.example`
- backend configuration defaults: `backend/config.py`

**Migrations:** `backend/migrations/versions/f2b4d6a8c0e1_learning_primary_format.py`, `a3c5e7f9b1d2_learning_materials.py`, `b4d6f8a0c2e3_learning_audio.py`, `c6e8a0b2d4f6_learning_assessments.py`, `e0a2c4e6f8b0_learning_assignments_completion.py`
