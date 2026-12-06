# Studio: quizzes, assessments, assignments and completion

This covers Learning expansion Phases 6 and 7. Courses that don't use these features behave exactly as before.

## Three kinds of graded assessment

| Kind | Where you add it | Shown to learners |
|---|---|---|
| **Lesson quiz** | a **Lesson quiz** block in a lesson (one per lesson) | inside the lesson |
| **Module assessment** | **Add module assessment** under a module in the curriculum | after the module's last lesson |
| **Final assessment** | **Final assessment** section of the course | on the course page |

**Knowledge checks** are separate. They give instant feedback and never count towards anything.

**Question types:**
- single choice;
- multiple choice ("choose all that apply");
- true/false.

Any question can have:
- a **scenario**, a short situation shown above it, which makes it a scenario-based question;
- **points** (1–10). The score is the share of points earned.

Matching questions are not available.

### Rules for each assessment

| Setting | Default |
|---|---|
| Pass mark | **70%** |
| Attempts | **Unlimited** (or 1–50) |
| Result that counts | **Best score** (or the latest attempt) |
| Shuffle questions / answers | Off |
| Time limit | None (or 1–240 minutes, enforced by the server) |
| After submitting, show | **Right or wrong per question** (or the score only, or the correct answers with explanations) |
| Retakes after a pass | Allowed |
| Required | Off (see *Completion*) |

**Tip:** showing correct answers together with unlimited attempts lets anyone pass by retaking. Use that combination for practice quizzes only.

### How grading is protected

- The server does all the scoring.
- Questions never appear inside lesson pages. They are sent only when a learner starts an attempt, and always without the answers.
- An attempt is saved as the learner answers, so she can leave and resume it.
  - A double click or a repeated request can't record two attempts or go past the attempt limit.
  - With a time limit, answers saved after the deadline are ignored.
- Each attempt keeps its score, its outcome and right/wrong per question, plus the exact version of the questions it was taken on. The learner's answers themselves are not kept.
- **Editing a published question never changes past results.**
  - The Submissions page marks attempts that were taken on an earlier version.
  - An attempt that was open while you edited is closed, and the learner starts again.
- **Existing final-assessment attempts are kept.** They count towards an attempt limit you add later.

## Assignments

Add an **Assignment** block to a lesson (up to 3 per lesson).

**Settings:**
- title and type: short answer, written response, scenario or practical project;
- instructions and an optional scenario;
- word limits;
- **Required**;
- **Allow a revised answer after review**.

For supporting files, put a Learning material block next to it.

**What learners do:**
- write in the lesson, save drafts, and **submit** explicitly (with a confirmation step);
- once a reviewer has decided, see the status and the feedback.

**Reviewing:** go to **Studio → the course → Submissions**.
- Drafts are never shown.
- Choose **Pass**, **Ask for a revision** or **Not passed**, and add feedback if you like.
- A revision is a new answer; earlier answers and feedback are kept.
- A passed assignment is final.

**Limits and privacy:**
- Answers are **text only**. File uploads aren't accepted yet.
- People do all the grading: no automated or AI grading, no plagiarism tools and no outside services.
- Only the learner and staff with Learning permissions can read an answer.
- **Private reflections** (Reflection blocks) still stay on the learner's device and are never sent to WSF, unless she pastes them into an assignment herself.

## Completion

**Studio → the course → Completion and progression**

| Requirement | Default |
|---|---|
| Every lesson marked complete | **On** |
| Required lesson quizzes passed | Off |
| Required module assessments passed | Off |
| Required assignments submitted | Off |
| Required assignments passed by a reviewer | Off |

The **final assessment** keeps its own *Required* switch.

**How completion behaves:**
- Learners only ever complete lessons themselves, with **Mark complete**. Opening a page, or playing a video or audio file, completes nothing.
- When the requirements are met, the course completes and any certificate is issued. This can happen when a reviewer passes the last assignment.
- Learners see a checklist of what is still missing.

**Changing the requirements of a running course:**
- Learners who already **completed** are never affected, and certificates are never taken back.
- For learners part-way through, you choose:
  - **Keep them on the rules they started with** (the default). New learners get the new rules.
  - **Apply the new rules to them too.** Anyone who now meets looser rules is completed straight away.

## Lesson order (sequential unlocking)

**Off by default.** You can choose:
- **One lesson at a time:** each lesson opens after the previous one is complete.
- **One module at a time:** a module opens after the previous module is complete. If module assessments are required, its assessment must also be passed.

**Always open:**
- completed lessons;
- free-preview lessons;
- every lesson, for Studio staff.

**Enforced by the server:** the content, files, audio, quizzes and assignments of a locked lesson are not available. The learner is told which lesson to finish first.

## Importing, exporting and copying assessments (Batch C)

- Lesson quizzes, knowledge checks, module assessments and the final assessment can be written in course JSON or in a lesson's Markdown (`wsf-block`). The format, required fields and limits are in `STUDIO_CONTENT_IMPORT_GUIDE.md`; every question goes through the same checks as the editor (at least two options and a correct answer for graded questions). A misspelt question or option field is an error.
- **Correct answers leave the Studio only on request.** Course JSON and Markdown exports omit correct answers and explanations unless staff with `learning.manage` tick "Include correct answers"; course exports are recorded in the audit log.
- **Duplicate course / module / lesson** copies the questions with their answers (it is the same course content) but never any attempt, score or certificate. Inside a course, a duplicated lesson's quiz and assignment blocks get new ids; a course copy is a new course with new modules and lessons. Learner records are keyed to those, so they can never attach to a copy.
- **Changing questions while learners are mid-attempt:** that open attempt is closed without a score ("abandoned") the next time the learner starts or submits, and its autosaved answers are cleared, because they can never be graded fairly or shown again. Unchanged attempts resume normally, and graded attempts are never touched.
