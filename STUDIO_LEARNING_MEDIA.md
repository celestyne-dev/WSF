# Studio: mixed-media courses, videos and learning materials

This covers the Learning expansion (Phases 2–4). Existing courses keep working unchanged.

## Course format

**Studio → Programs →** a course **→ Basic information → Primary format.**

| Choice | Shown to learners |
|---|---|
| Mixed media (default for new courses) | "Mixed media" |
| Text-based, Video-based, External course | that label |
| Automatic (existing courses) | worked out from the lesson types, as before |

The format is descriptive only. It never changes access, price, delivery mode or provider. **Audio-based** can be chosen since audio lessons exist (Phase 5).

**Automatic** looks at what the lessons actually contain: a lesson counts as video when it is a video/recording lesson or holds a Video block, and as audio when it holds an Audio block. Text-only courses, and every course made before media blocks existed, keep the label they had.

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

## Audio (Phase 5)

Add an **Audio** block for each item, up to 12 per lesson. Choose one source:

- **Uploaded audio file (protected):** upload an MP3 or M4A under **Learning materials** (up to 50 MB, about 50 minutes at 128 kbit/s), then choose it in the block.
  - The file is checked by its actual content, not its name.
  - Learners with access play it with the browser's own player: play/pause, seek, time, volume and a speed menu.
  - Playback uses a 30-minute link that the server re-checks on **every** request, including each seek, so refunds, withdrawals, unpublishing and membership expiry stop it straight away.
  - **Allow download** is off unless you tick it.
  - **Free preview** works only on a public course or a free-preview lesson, and only if ticked.
  - Enrolled learners resume where they paused. Listening never marks a lesson complete.
- **Podcast or audio link:** paste the episode link, never embed code.
  - Spotify, SoundCloud and Apple Podcasts links play on the page after the visitor allows the player (same consent rule as video).
  - Any other https link becomes a "Listen on …" link.
  - Only link to audio you are allowed to share. WSF never copies or rehosts third-party audio.

Add a transcript for accessibility. An audio file can't be deleted while a block uses it.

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

**Server note:** uploads (documents and audio) above 12 MB need the `location = /api/v1/learning/admin/materials/upload` block from `deploy/nginx/womenshapingfutures.conf.example` added to the live Nginx configuration. Until then, Nginx rejects larger files.

Back up `PROTECTED_MEDIA_ROOT` together with the database, as you already do for premium Resource files.

## Files in imports and course copies (Batch C)

- Course files (`material` blocks and uploaded audio) belong to one course. An import or a Duplicate course never claims another course's file: the block arrives as a **"File to add: …" placeholder**, counted in the import summary, flagged on the lesson, and **publishing is blocked** until each placeholder is replaced by uploading the file to this course.
- Re-importing a course's own export into the same course keeps its files.
- Image blocks keep their Media Library reference through export and import; a reference that does not exist on this site is reported as an error naming the block.
- Duplicate lesson / module inside the same course keeps references to this course's own files (and they stay protected: a file used by any lesson cannot be deleted).
