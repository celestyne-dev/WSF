# Learning images and final assessments: diagnosis and selective recovery

## Background

Until the Phase 1 fix, every save from the course editor (Save draft, Publish, Archive) cleared two things on the course:

- the cover image (`learning_programs.hero_media_id`);
- the final assessment (`learning_programs.final_assessment`, with `final_assessment_required` forced off).

The editor's payload was mapped twice. This happened from the first release of WSF Learning.

**What was not affected:**

- The Media Library records and files. Covers can simply be chosen again.
- Lessons and the curriculum.
- Enrollments, lesson progress and certificates.
- Learning paths.

## 1. Read-only diagnosis

Run this on the server. It runs only SELECTs and checks whether files exist. It changes nothing.

```bash
flask learning-media-audit
```

For the full list:

```bash
flask learning-media-audit --json > learning-media-audit.json
```

| Section | Meaning |
|---|---|
| `coursesWithoutCover` | Courses with no cover. `editorSaves` counts `learning.update` audit entries. With at least one save, the cover *may* have been cleared. With none, the course probably never had one. |
| `coursesWithBrokenCover` | A cover is set, but its Media record or files are missing. |
| `coursesWithEmptyAssessmentAndEvidence` | No questions, with supporting evidence. `strongSignal: true` means learners have a final-assessment score or pass recorded, so questions existed. Courses with no evidence are not listed: most courses never had an assessment. |
| `mediaWithMissingFiles` | Media rows whose original or variant files are not on disk. |
| `pathsWithBrokenImage`, `lessonsWithBrokenThumbnail` | The image is set, but its record or files are missing. |
| `brokenEmbeddedImages` | Image blocks in lesson content, course overviews, path descriptions and article bodies whose media record or file is missing, plus image blocks with no image. |

**None of these is proof of data loss.** Confirm each course with its editor before restoring anything.

## 2. Restoring covers

The media files still exist, so the course editor can choose the original cover again from the Media Library. Nothing is assigned automatically.

If nobody remembers which image a course used, the backup query below also returns `hero_media_id`.

## 3. Selective recovery of final-assessment questions from a backup

**Never restore the backup over production.** Restore it into a separate, temporary database, read the old values, and copy back only reviewed rows.

1. **Pick a backup from before the course was last saved in the editor.** Use the `lastEditorSave` value from the audit. The earliest editor save is the safest cut-off.

2. **Restore it to a scratch database on a non-production host** (or locally):

   ```bash
   createdb wsf_recovery
   ```

   ```bash
   pg_restore --no-owner -d wsf_recovery backup.dump
   ```

3. **Read the candidates there.** This is read-only:

   ```sql
   SELECT id, slug, hero_media_id, final_assessment, final_assessment_required,
          final_assessment_passing_score, updated_at
   FROM learning_programs
   WHERE id IN (/* ids from the audit */);
   ```

4. **Review each course with its editor.**
   - The questions may have been deliberately changed since the backup was taken.
   - Learner scores (`learning_enrollments.final_assessment_best_score`) are kept regardless.

5. **Apply only the approved courses**, one course per statement, with its old JSON inside a transaction. Compare the current value first so you never overwrite newer work:

   ```sql
   BEGIN;
   UPDATE learning_programs
      SET final_assessment = '<reviewed JSON from the backup>'::json,
          final_assessment_required = <old value>,
          final_assessment_passing_score = <old value>
    WHERE id = <id>
      AND (final_assessment IS NULL OR final_assessment::text = '[]');
   -- expect "UPDATE 1"; otherwise ROLLBACK and investigate
   COMMIT;
   ```

   Alternatively, an editor can retype the questions in the course editor. That keeps a normal audit trail.

6. **Drop the scratch database** when you're done:

   ```bash
   dropdb wsf_recovery
   ```

## 4. Orphaned media files

A delete removes files only after the database commit. If removing a file fails, it is logged (`file ... could not be removed`) and the file stays on disk.

List orphaned files (older than 24 hours by default):

```bash
flask media-orphans
```

Remove them:

```bash
flask media-orphans --delete
```

Files that a Media row still points to are never touched.
