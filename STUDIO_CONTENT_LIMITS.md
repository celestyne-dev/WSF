# Studio content limits

Platform hardening Batch B3. This lists every limit a Studio editor can run into, where it is enforced, and how it is shown.

**The rule: nothing legitimate is ever cut off without the editor knowing.**
- Over a limit, the save is refused with a message naming the block and field (for example `Module 2, lesson "Feedback": Block 4 (Reflection): 7 prompts; the limit is 5.`).
- Nothing is stored, and everything typed stays in the editor.
- The editors show the same limits as counters and check them before sending anything.

**Single source of the numbers:**
- server: `backend/app/services/content_limits.py`;
- editors: `frontend/src/constants/contentLimits.js`.

`backend/tests/test_content_limits.py` fails if the two disagree. The sanitiser (`content_blocks.py`) still bounds everything as the last line of defence, but it is no longer reached with over-limit content from Studio.

## Structured content blocks

These apply in lessons, pages, articles and every other block editor.

| Block | Limits |
|---|---|
| Key takeaways | title 80; up to **12** items |
| Try this | title 80; text unlimited |
| Reflection | title 80; up to **5** prompts, **300** characters each |
| Case study | title 160; scenario text unlimited; up to **5** discussion questions, **300** each |
| Checklist | title 80; up to **20** items, **200** each |
| Knowledge check | title 80; up to **5** questions (see Questions) |
| Summary | title 80; text unlimited |
| Further reading | title 80; up to **8** links, label 160 |
| Resource link | label 120; note 300 |
| Article link | label 160; note 300 |
| Video | title 160; transcript **50,000**; up to 12 videos per lesson |
| Audio | title 160; transcript **50,000**; up to 12 audio items per lesson |
| Learning material | label 160; note 300 |
| Lesson quiz | title 160; up to **25** questions; one quiz per lesson |
| Assignment | title 160; scenario **3,000**; minimum words 1–5,000; maximum words 1–20,000; minimum ≤ maximum; up to 3 per lesson |
| Call to action | eyebrow 80; title 160; text 600; button label 60 |
| Button | label 80 |
| Related articles | heading 80; up to 3 articles |

Paragraphs, headings, lists, quotes and callouts have no length limit.

Characters are counted as the reader sees them: formatting tags aren't counted, and `&amp;` counts as one character.

## Questions

This covers knowledge checks, lesson quizzes, module assessments and the final assessment. They all use one engine.

| Field | Limit |
|---|---|
| Question prompt | 300 |
| Answer options | up to **6** (true/false always has 2), **200** characters each |
| Explanation | 600 |
| Scenario | 1,500 |
| Points | 1–10 |
| Knowledge check | 5 questions |
| Lesson quiz / module assessment / final assessment | **25** questions |
| Passing score | 1–100 % |
| Attempts | unlimited, or 1–50 |
| Time limit | none, or 1–240 minutes |

**Reconciled with the older engine:** the original final assessment (`MAX_ASSESSMENT_QUESTIONS`) and the Phase 6 quiz engine (`MAX_QUIZ_QUESTIONS`) are both 25 questions. Every graded assessment has the same limits; only knowledge checks (ungraded practice) stop at 5.

## Course, module and lesson fields

These were already explicit 422 errors (marshmallow), not silent.

| Field | Limit |
|---|---|
| Course subtitle | 300 |
| Course slug | 220 |
| Learning outcomes | up to 12, 300 each: counter and pre-save check (Batch A) |
| Skills | up to 12, 60 each: counter and pre-save check (Batch A) |
| Certificate title / signatory name / signatory title | 120 each |
| Module title, lesson title | 200 |
| Video-lesson transcript (lesson field) | 100,000 |
| Captions URL | 500 |

## Pages, articles and other records

| Field | Limit |
|---|---|
| Page title / internal name / slug | 200 / 200 / 140: counters (Batch A) |
| SEO description | 160 recommended (guide counter; not enforced) |
| Article title / slug | 300 / 220 |
| Site default SEO title / description | 70 / 300 |
| Homepage newsletter module "What readers get" | up to 6, 90 each |
| Newsletter page "What readers get" | up to 8, 90 each |

## Uploads

| Upload | Limit | Where it's said |
|---|---|---|
| Media Library images | **10 MB** (`MAX_UPLOAD_SIZE`); JPG, PNG, WebP | shown in the uploader; a larger file is refused before uploading |
| Protected learning materials | **50 MB** (`MAX_PROTECTED_UPLOAD_SIZE`); PDF, DOCX, XLSX, PPTX, ZIP | Learning materials section |
| Protected lesson audio | **50 MB** (`MAX_PROTECTED_AUDIO_UPLOAD_SIZE`); MP3, M4A | Learning materials section |
| Nginx | must allow the material size on the upload location | `docs/LEARNING_EXPANSION_DEPLOYMENT_REPORT.md` §5 |

## Silent-truncation audit (Batch B3)

| Where | Was | Now |
|---|---|---|
| Server sanitiser for every structured block above | cut text and lists silently | refused at save with field-specific errors (`content_limits.py`, called from `sanitize_editor_blocks`, the module assessment and the final assessment paths) |
| Studio `LinesField` (reflection prompts, case-study questions, checklist items) | dropped lines past the limit on every keystroke; Enter did nothing at the limit | `LineListField` with an n/max counter and per-line length |
| Block, question and assessment text inputs (`maxLength`) | a long paste was silently cut | counted fields (`LimitedInput` / `LimitedTextarea`): everything kept, red counter, save refused |
| Video and audio transcripts | no limit shown; server cut at 50,000 | counter; save refused past 50,000 |
| Any other Studio field with `maxLength` | a long paste was silently cut | Studio-wide paste guard (`useNoSilentPasteTruncation`): a paste that won't fit is refused with the limit stated, and nothing is inserted |
| Homepage and newsletter "What readers get" | lines past 6/8 dropped while typing | `LineListField` with counter |
| Skills (Batch A) | cut to 12 | counter and blocking message |
| Out-of-range quiz settings and assignment word limits | silently reset to defaults | refused with the allowed range |

Typing into a `maxLength` field still stops at the limit, which the editor sees happen. Only pastes were silent, and those are now refused.

## Imports (Batch C6, verified at the Batch C checkpoint)

Imports use the same limits as saves, checked **before** anything is converted, and never truncate:

| Import | Limits | Over the limit |
|---|---|---|
| Markdown (page, article, lesson) | 200,000 characters; 400 blocks; then every block limit above | refused with the count; split the text |
| Course JSON | 2 MB request; 60 modules; 400 lessons; 200 blocks per lesson; then every block, question and lesson rule above | refused before reading (413) or with the exact place |

A detailed lesson (about 1,000 words with a quiz and a knowledge check) is about 9 KB, so about 200 fit in 2 MB. Larger courses use the two-step workflow in `STUDIO_CONTENT_IMPORT_GUIDE.md` ("How big a course fits"). Unknown fields on courses, modules, lessons, assessments, questions and options are errors, not dropped.
