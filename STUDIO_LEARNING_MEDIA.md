# Studio: mixed-media courses, videos and learning materials

This covers the Learning expansion (Phases 2–4). Existing courses keep working unchanged.

## Course format

**Studio → Programs →** a course **→ Basic information → Primary format.**

| Choice | Shown to learners |
|---|---|
| Mixed media (default for new courses) | "Mixed media" |
| Text-based, Video-based, External course | that label |
| Automatic (existing courses) | worked out from the lesson types, as before |

The format is descriptive only. It never changes access, price, delivery mode or provider. **Audio** is listed but can't be chosen until audio lessons exist.

## Lesson content

Every lesson type, including video and recording lessons, has a block editor:
- text and activity lessons show it as **Lesson content**;
- the others show it as **Notes and supporting content**.

Add, reorder and remove blocks, then **Save curriculum**. Blocks include:
- paragraphs, headings, lists, images and callouts;
- key takeaways, try this, reflection, case study, checklist and knowledge check;
- Resource links and further reading;
- **Lesson summary** and **Article link**, a live link to an existing article that's checked on save;
- **Video**;
- **Learning material**.

Saving the course details never touches the curriculum. A lesson's blocks are kept unless you remove them.

## Videos

Add a **Video** block for each video, up to 12 per lesson:
- a title and the **watch link** (YouTube, Vimeo, Wistia or Loom only, never embed code);
- optional notes, minutes, thumbnail, transcript and captions link.

Videos load only after the visitor presses Play, or when they've allowed Preferences cookies.

**Two limits:**
- **An unlisted or private-link video is not protection.** Anyone with the link can watch it, so don't rely on it for paid content.
- **Watching isn't tracked.** Learners still mark each lesson complete.

## Learning materials (protected downloads)

1. **Studio → Programs →** the course **→ Learning materials**. Upload a PDF, DOCX, XLSX or PPTX (up to 50 MB, see below), with an optional title.
2. In a lesson, add a **Learning material** block, choose the file, and **Save curriculum**.

**Who can download:**
- learners whose access to the course is current. A refund, withdrawal or unpublished course stops new links and any unused link.
- staff who manage Learning (preview).
- anyone, **only** if the block's *Free preview download* box is ticked **and** the lesson is open to everyone (a public free course, or a free-preview lesson).

**How the files are handled:**
- Files sit in the same protected storage as premium Resource files, never under `/media`.
- Each download uses a 10-minute link.
- A material can't be deleted while a lesson still uses it.

**Server note:** uploads above 12 MB need the `location = /api/v1/learning/admin/materials/upload` block from `deploy/nginx/womenshapingfutures.conf.example` added to the live Nginx configuration. Until then, Nginx rejects larger files.

Back up `PROTECTED_MEDIA_ROOT` together with the database, as you already do for premium Resource files.
