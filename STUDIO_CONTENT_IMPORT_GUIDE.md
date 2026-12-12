# Studio content import and export guide

Hardening Batch C6. How to bring long content into the Studio and take it out again, without retyping it block by block.

* **Markdown** for one page, article or lesson.
* **Course JSON** (`wsf-program`, version 1) for a whole course: details, modules, lessons with all their blocks, module assessments and the final assessment.

There is no paid AI service in this workflow. You can draft the files with any assistant you already use (a ready-made prompt is at the end), but the Studio only checks and converts what you give it.

## The workflow (every import)

1. **Paste or upload** the Markdown or JSON.
2. **Check.** The Studio converts it with the same rules as a normal save and shows a summary first: blocks, words, block types (Markdown) or modules, lessons, assessments, questions, assignments and placeholders (JSON).
3. **Preview and fix.** Every problem names exactly where it is, and every element that could not be converted is listed with what happened to it. Edit the text and check again. Nothing is ever dropped silently.
4. **Apply to the draft.**
   * Markdown is added to the editor's **unsaved** draft, either after the current content or replacing it. Replacing needs a confirmation.
   * A new course is created as a **draft** course.
   * A curriculum import into an existing course replaces the editor's **unsaved** curriculum after you confirm what will be removed.
5. **Save explicitly** with the editor's normal Save button. Every save rule still applies: Studio limits, safe links, edit-conflict checks, and the learner-progress guard.
6. **Publish separately.** An import never publishes anything.

## What an import can never do

Imports are content only. Whatever the file says, an import cannot:

* run code or insert raw HTML (tags are removed and reported);
* bypass sanitisation (the server's sanitiser and Studio limits run on everything);
* change roles, prices, products, payment settings, access type, entitlements or Circle inclusion;
* publish, or change publish status (new courses are always drafts);
* change learner progress, attempts, submissions or certificates;
* touch another course;
* create, link or claim a protected file.

These fields are **reported as "not imported"** if a file contains them: `status`, `slug`, `accessType`, `checkoutMode`, `productSlug`, `price`, `registrationRequired`, `lifetimeAccess`, `circleInclusion`, `featured`, `seo`, cover image, instructors, organisation, events, related content, certificate settings, completion rules, and a lesson's `isPreview` and thumbnail.

A new course starts with the same defaults as one created by hand: a draft, free access type, no product and no instructor. Set access, instructors, pricing and certificates in the course editor before publishing.

Any other field the Studio does not know on the course, a module, a lesson, an assessment (module or final, including `settings`), a question or an answer option is an **error** that names its place, so a typo such as `explaination` cannot be silently ignored. Inside other blocks the editor's own rules apply: a block keeps only the fields that block type has (see the block list below), exactly as when it is saved from the editor.

## Limits

These are checked before anything is converted.

| | Limit |
|---|---|
| Markdown text | 200,000 characters, 400 blocks |
| Course JSON file | 2 MB, 60 modules, 400 lessons, 200 blocks per lesson |
| Block content | the Studio limits in `STUDIO_CONTENT_LIMITS.md` (for example 5 reflection prompts, 25 quiz questions) |
| Lesson rules | at most 12 videos, 12 audio items, 3 assignments and 1 quiz per lesson |
| Request size | the 2 MB is the whole request; a larger one is refused with "The file is larger than 2 MB" before it is read, and nothing is created |

Nothing is truncated to fit: content over a limit is reported as a problem to fix, and the import is refused until it is fixed.

### How big a course fits

Measured with the automated tests (each lesson about 1,000 words in headings, paragraphs and lists, plus key takeaways, a reflection, a 3-question quiz and a knowledge check; each module with a 5-question assessment):

| Lessons | File size | Result |
|---|---|---|
| 24 | 0.22 MB | imports |
| 40 | 0.37 MB | imports |
| 72 | 0.67 MB | imports (about 5 seconds) |

That is about 9 KB per detailed lesson, so roughly **200 such lessons fit in 2 MB**. For a course larger than that, or with very long lessons:

1. Import the **structure** as course JSON: every module and lesson with its title, summary, duration and assessments, and short or empty lesson content.
2. Then fill each lesson with **Markdown** (Curriculum → open the lesson → Import Markdown, up to 200,000 characters per lesson) and press **Save curriculum** as you go.

The second step uses the editor's normal save, so ids, learner progress and edit-conflict checks behave exactly as for hand-made edits. Re-importing the structure file later does not empty the lessons you filled: a lesson of this course whose `content` is left out keeps its content (see "Existing course" below).

## Markdown

### Where to find it

| Editor | Location | Blocks available |
|---|---|---|
| Pages | Content section: **Import Markdown** / **Export Markdown** | text blocks |
| Articles | Content step: same buttons | text blocks plus Call to action, Button and Related articles (as `wsf-block`) |
| Lessons | each open lesson, above its blocks | text blocks plus every learning block |

### What converts

| Markdown | Becomes |
|---|---|
| `## Heading`, `###`, `####` | Heading (H2–H4). The first `# H1` is shown as a title suggestion and not added; a later H1 becomes H2; H5 and H6 become H4 (reported). |
| paragraphs, `**bold**`, `*italic*`, `[text](https://…)`, `<https://…>` | Paragraph with bold, italic and safe links. A line ending in two spaces is a line break. |
| `- item`, `1. item` (or `3.` to start at 3) | List (bullet or numbered; a list that starts at another number keeps it as "Start at…"). There is no limit on the number of items. Nested items are moved into the main list (reported). |
| `- [ ] item` lists | Checklist in a lesson; a normal list elsewhere (reported). |
| `> quote` with a last line `> — Name` | Quote with attribution |
| `> [!NOTE] Title` followed by `> text` | Callout |
| `---` | Divider |
| `:::callout Title` … `:::` | Callout (text and an optional bullet list) |
| `:::pullquote Name` … `:::` | Pull quote |
| `:::keyTakeaways Title`, `:::checklist`, `:::reflection` with a `- list` | Key takeaways, Checklist, Reflection (lessons) |
| `:::tryThis Title`, `:::summary Title` with text | Try this, Lesson summary (lessons) |
| `:::caseStudy Title` with text, then `- questions` | Case study (lessons) |
| `:::video Title`, then the URL on the first line, then notes | Video (YouTube, Vimeo, Wistia or Loom; lessons) |
| `` ```wsf-block `` fence holding one JSON block or a list of them | That block, exactly (quiz, knowledge check, assignment, audio, material, further reading, CTA and so on). It goes through the same checks as the editor. |

Outside a lesson, a lesson-only `:::` block becomes a Callout (reported).

### What does not convert

Every item below is listed in the report with its line number and what happened.

| Element | What happens |
|---|---|
| Tables | Not imported. Use a list or headings, or add the table as an image. |
| Images (`![alt](…)`) | Not imported. Add them with an Image block from the media library. |
| Raw HTML | Tags removed, text kept. |
| Code blocks | Converted to plain text with line breaks. Inline code becomes plain text. |
| Unsafe links (`javascript:`, `/admin`, and so on) | Text kept, link removed. |
| Front matter (`---` … `---` at the top) | Not imported. Set those fields in the editor. |

### Export

**Export Markdown** writes the editor's current content, including unsaved changes. Re-importing the file gives the same blocks (this is tested for every sample).

* Blocks with no Markdown form are written as `wsf-block` fences.
* Images are noted, not exported.
* Numbered lists are written with the numbers readers see. A list set to "Continue previous" is written from its resolved number (for example `4.`), so it re-imports at that number. Markdown has no "continue" setting: the re-imported list is "Start at 4", and it no longer follows if an earlier list later grows. The export notes say which lists this applies to. Course JSON (`wsf-program`) keeps `numberingMode` and `startNumber` exactly.
* Lesson quizzes and knowledge checks are exported **without** correct answers and explanations, unless you tick "Include correct answers". Keep such files within the course team.

## Course JSON (`wsf-program`, version 1)

```json
{
  "format": "wsf-program",
  "version": 1,
  "program": {
    "title": "Required",
    "subtitle": "", "shortDescription": "", "programType": "course",
    "difficultyLevel": "beginner | intermediate | advanced | all_levels",
    "audience": [], "topicSlugs": [], "learningOutcomes": [], "skills": [], "prerequisites": [],
    "durationValue": 2, "durationUnit": "minutes | hours | days | weeks",
    "deliveryMode": "self_paced", "primaryFormat": null, "sequentialUnlock": "off | lessons | modules",
    "overview": [ "blocks" ],
    "overviewMarkdown": "## Or Markdown instead of overview blocks",
    "finalAssessment": {
      "settings": {"title": "", "instructions": "", "maxAttempts": 3, "timeLimitMinutes": null},
      "required": true, "passingScore": 70,
      "questions": [ "questions (see below)" ]
    }
  },
  "modules": [
    {
      "title": "Required", "description": "",
      "assessment": {"title": "", "passingScore": 70, "maxAttempts": 3, "questions": [ "questions" ]},
      "lessons": [
        {
          "title": "Required",
          "lessonType": "text | activity | video | recording | external_link | article | resource",
          "summary": "", "durationMinutes": 10,
          "externalUrl": "needed for video, recording and external_link",
          "articleSlug": "an existing article", "resourceSlug": "an existing resource",
          "content": [ "blocks" ],
          "markdown": "or Markdown instead of content"
        }
      ]
    }
  ]
}
```

Notes on the format:

* `topicSlugs` must name existing topics.
* A block has the same shape as in the editor: `{"type": "paragraph", "text": "…"}`, `{"type": "heading", "level": 2, "text": "…"}`, `{"type": "list", "style": "bullet", "items": ["…"]}`, and so on.
* `id` on a module or lesson is only meaningful when importing back into the **same** course (it comes from an export).
* A lesson may also carry `transcript`, `captionsUrl` and `videoProvider` (as in an export).

### Required and optional fields

| Object | Required | Optional |
|---|---|---|
| Top level | `format` = `"wsf-program"`, `version` = `1`, `program`, `modules` (a list, may be empty) | — |
| `program` | `title` (up to 200 characters) | everything else in the reference above |
| module | `title` (up to 200 characters) | `id`, `description`, `assessment`, `lessons` |
| lesson | `title` (up to 200 characters) | `lessonType` (default `text`), `summary`, `durationMinutes` (0–6000), `content` **or** `markdown` (not both), `externalUrl` (required for `video`, `recording`, `external_link`), `articleSlug`, `resourceSlug`, `transcript`, `captionsUrl`, `videoProvider`, `id` |
| module assessment | `questions` (at least one) | `title`, `instructions`, `required`, `passingScore` (1–100), `maxAttempts` (1–50), `scorePolicy`, `shuffleQuestions`, `shuffleOptions`, `timeLimitMinutes` (1–240), `feedback`, `allowRetakeAfterPass` |
| `finalAssessment` | `questions` | `settings` (the same settings as a module assessment), `required`, `passingScore` |
| question | `prompt`, `options` (2–6, at least one correct) | `kind` (default `single`), `explanation`, `points` (1–10), `scenario`, `id` |
| option | `text` | `correct` (default false), `id` |

A version other than `1`, or a `format` other than `wsf-program`, is refused with a message saying so.

### Block types by target

| Target | Blocks |
|---|---|
| Page | Paragraph, Heading, List, Quote, Pull quote, Callout, Divider, Image |
| Article | the Page blocks plus Call to action (`cta`), Button (`button`), Related articles (`relatedBlock`) |
| Lesson | the Page blocks plus Key takeaways, Checklist, Reflection, Try this, Summary, Case study, Video, Audio, Learning material, Quiz, Knowledge check, Assignment, Article link, Resource link, Further reading |

A block type that is not available for the target is an error naming the block, never dropped.

### Media references

* **Image blocks** refer to the Media Library: `{"type": "image", "media": {"id": 12}, "alt": "…", "caption": "…"}`. Exports keep the reference. On import the id must exist on this site; otherwise it is an error (field `media`) naming the block. Choose the image again in the editor if a file comes from another site.
* **Course files** (`material` blocks and uploaded `audio`) are protected and belong to one course. They are never claimed across courses: see "Files" below.
* Markdown `![alt](…)` images are not imported (reported); add an Image block from the Media Library instead.

### Questions

These rules apply to quizzes, knowledge checks, module assessments and the final assessment.

```json
{"prompt": "…", "kind": "single | multiple | true_false", "explanation": "shown after answering",
 "points": 1, "scenario": "optional situation shown above the prompt",
 "options": [{"text": "…", "correct": true}, {"text": "…", "correct": false}]}
```

* A graded question (quiz, module or final assessment) needs at least two options with text and a correct answer.
* `single` keeps only the first correct option.
* `true_false` options are `True` then `False`.

### Files: placeholders, never invented files

A `material` block, or an `audio` block with `"source": "upload"`, keeps its file only when the file is already uploaded to **this** course. That happens when you re-import an export into the same course.

Anything else arrives as a **placeholder**: a Callout titled "File to add: …" that says plainly the file still has to be uploaded. Placeholders are:

* counted in the import summary;
* flagged on the lesson in the curriculum outline ("file placeholder to replace");
* a **block on publishing**: the course cannot be published until every placeholder is replaced (upload the file in Materials, add the file block, delete the callout).

Material blocks added through a lesson's **Markdown** import stay material blocks with no file chosen. The lesson shows "file not chosen", and saving asks you to choose the file.

### Errors name the exact place

For example: `Module 2 "Feedback" › Lesson 1 "A structure for feedback" › Block 3 (Video)`, field `url`: "use a YouTube, Vimeo, Wistia or Loom link".

Course, module, lesson, block, assessment and question are all named. A JSON syntax error gives its line and column. For a new course, a file that passes every check is also run once through the real save code inside a transaction that is then undone, so "valid" means the save will succeed.

### New course: Learning → Import course

**Check file** shows the summary and every problem. **Create draft course** stays disabled until the check is clean and the text has not changed since. The course is created in one transaction and recorded in the audit log (`learning.import`).

### Existing course: Curriculum → Import curriculum JSON

Use this to rework a course outside the Studio and bring it back.

1. Export the course.
2. Edit the file.
3. Import it into the same course.

How the import treats the file:

* Modules and lessons that carry this course's own `id`s are updated **in place**, so learner progress stays attached. Ids from elsewhere are dropped and those items added as new, which is reported; they are never reattached.
* The check shows a **diff**: kept, added and removed modules and lessons, with how many learners have progress in each removed lesson. Removals need a tick before the draft is replaced.
* Saving then goes through the normal **Save curriculum**: edit-conflict check, the learner-progress confirmation, and one transaction.
* Course details, access and the final assessment are not changed by this import. A lesson keeps its free-preview setting and thumbnail.
* **Left out means kept.** For a lesson of this course (matched by `id`), a field the file leaves out keeps its current value: `content` (the check says "the lesson's current content is kept"), `summary`, `externalUrl`, `articleSlug`, `resourceSlug`, `transcript` and `captionsUrl`. A module that leaves out `assessment` keeps its assessment. To clear something, send it explicitly empty (`"content": []`, `"summary": ""`, `"assessment": null`).
* Moving a lesson to another module through an import makes it a new lesson there; its learner progress does not move with it. This is a server rule, carried to Batch E.

### Export: Curriculum → Export course JSON

The export is the saved course content only. It never contains:

* learners, enrolments, progress, attempts, submissions or certificates;
* prices, products or access settings;
* file paths, download links or tokens. Files are referenced by id and display name only.

Image blocks keep their Media Library reference (id and public image path). On import, every Media Library reference must still exist on this site; one that does not is an error naming the block (field `media`), never a silently broken image.

Correct answers and explanations are included only if you tick the box. That choice is recorded in the audit log (`learning.export`, `includesAnswers`). Anyone with the Learning editing permission (`learning.manage`) can export.

## Known limitations

* Markdown tables and images are not imported (reported with their line).
* `.docx` and other formats are not imported; convert to Markdown first.
* An import into an existing course changes the curriculum only, not course details or the final assessment.
* Moving a lesson to another module makes it a new lesson there; learner progress does not move with it (planned for Batch E).
* Course files cannot travel between courses or sites: they arrive as placeholders to upload.
* Importing never sets access, prices, instructors, certificates or publishing; do that in the course editor.
* A course over 2 MB of JSON needs the two-step workflow above.

## Samples (`docs/studio-import-samples/`)

Each sample is checked by the automated tests: it validates with no problems, and the Markdown samples round-trip exactly. The examples, field names and limits in this guide are also checked against the importer by `backend/tests/test_import_guide_examples.py`.

| File | Use with | Shows |
|---|---|---|
| `1-legal-policy-structure.md` | a Page | Policy layout: H2/H3/H4, lists, links, a callout. **Structure only**: every bracketed item must be replaced with wording your organisation has approved. It contains no legal terms. |
| `2-long-article.md` | an Article | Long-form article: headings, quote with attribution, lists, callout, divider, internal link |
| `3-complete-program.json` | Import course | Complete course: details, Markdown overview, 2 modules, 6 lessons (text, Markdown, video), lesson quiz, assignment, reflection, module assessment, final assessment |
| `4-multi-lesson-module.json` | Import course | One module with several lessons of different kinds |
| `5-mixed-media-lesson.md` | a Lesson | Video, podcast audio, takeaways, try-this, reflection, checklist, a file block (needs its file), knowledge check, assignment |
| `6-module-assessment.json` | Import course | A module assessment with settings |
| `7-final-assessment.json` | Import course | A required final assessment with single, multiple and true/false questions |

## Reusable drafting prompt

Paste this into the assistant you use, then add your source notes below it. Always read and check the result: the Studio validates structure, not accuracy.

```text
You are helping me prepare content for import into a learning platform's Studio.
Produce ONE file only, with no commentary before or after it.

[Choose one]
A) A Markdown lesson / article / page.
B) A course in JSON with "format": "wsf-program" and "version": 1.

Rules for Markdown:
- Headings: ## for sections, ### and #### below them. Do not use # (the title is set separately).
- Use only: paragraphs, **bold**, *italic*, [links](https://...), - bullet lists, 1. numbered lists,
  > quotes (last line "> — Name" for attribution), --- dividers, and these blocks:
  :::callout Title / :::keyTakeaways Title / :::checklist Title / :::reflection Title (each with a - list)
  :::tryThis Title / :::summary Title (each with text), :::caseStudy Title (text, then - questions),
  :::video Title (first line: a YouTube, Vimeo, Wistia or Loom URL; then notes). Close each with :::
- For quizzes, knowledge checks and assignments use a fenced block marked wsf-block containing JSON, e.g.
  {"type":"knowledgeCheck","title":"Quick check","questions":[{"prompt":"...","kind":"single",
   "options":[{"text":"...","correct":true},{"text":"...","correct":false}],"explanation":"..."}]}
  {"type":"assignment","title":"...","kind":"long","instructions":"...","minWords":80,"maxWords":400}
- No tables, no images, no HTML, no code blocks.

Rules for course JSON:
- Top level: {"format":"wsf-program","version":1,"program":{...},"modules":[...]}
- program: title (required), subtitle, shortDescription, difficultyLevel (beginner|intermediate|advanced|all_levels),
  learningOutcomes (up to 12 short strings), skills (up to 12), durationValue + durationUnit (minutes|hours|days|weeks),
  overviewMarkdown, finalAssessment {settings:{title,instructions,maxAttempts}, required, passingScore, questions:[...]}.
- modules: [{title, description, assessment {title, passingScore, maxAttempts, questions:[...]}, lessons:[...]}]
- lessons: {title, lessonType ("text" unless it is a video), summary, durationMinutes, markdown: "<Markdown as above>"}
- Questions: {"prompt","kind":"single|multiple|true_false","explanation","options":[{"text","correct"}]};
  at least two options, at least one correct; at most 25 questions per assessment, 5 per knowledge check,
  6 options per question; prompts up to 300 characters, options up to 200, explanations up to 600.
- Never include prices, access settings, publish status, slugs, instructors, ids or file paths.
- If the source mentions a downloadable file, add a wsf-block {"type":"material","label":"<file name>","note":"..."}:
  the Studio turns it into a placeholder until the real file is uploaded.
- Do not invent facts, statistics, quotes, people, organisations, legal terms or URLs. If something is missing,
  write [TO CONFIRM: ...] in the text instead.

Source notes:
<paste your notes here>
```

`[TO CONFIRM: …]` markers are ordinary text. Search for them in the preview and resolve them before publishing.
