"""Hardening Batch C6b/C6c: versioned course JSON (import and export).

Format "wsf-program", version 1 (STUDIO_CONTENT_IMPORT_GUIDE.md):

    {"format": "wsf-program", "version": 1,
     "program": {title, subtitle, shortDescription, programType, ...,
                 finalAssessment: {questions, settings, required, passingScore}},
     "modules": [{title, description, assessment, lessons: [
         {title, lessonType, summary, durationMinutes, externalUrl,
          articleSlug, resourceSlug, content: [blocks] | markdown: "..."}]}]}

What an import can change: course text, curriculum shape, lesson blocks and
assessment questions. What it never can: roles, prices, payment settings,
products, access type or entitlements, publish status (always a draft),
learner progress, attempts, submissions, certificates, other courses or
protected files. Those keys are listed in IGNORED_* below and reported as
"not imported"; any other unknown key is an error naming where it is.

Validation is path-aware (Module 2 "Title" > Lesson 3 "Title" > Block 4
(Quiz) > Question 2) and then, for a new course, the real create + curriculum
code runs inside a transaction that is rolled back, so "valid" means the save
would succeed. Existing courses are never written here: the validated
curriculum and a diff go back to the editor, which applies them to its
unsaved draft; the editor's normal Save (version check, learner-progress
guard, one transaction) does the write and keeps ids.
"""
import copy

from app.services.content_blocks import (
    MAX_ASSESSMENT_QUESTIONS,
    sanitize_content_blocks,
    unsafe_inline_problem,
)
from app.services.content_limits import (
    block_problems,
    question_problems,
    quiz_setting_problems,
)
from app.services.content_markdown import TARGET_TYPES, TYPE_LABELS, block_stats, markdown_to_blocks

FORMAT = "wsf-program"
VERSION = 1
MAX_JSON_BYTES = 2_000_000
MAX_MODULES = 60
MAX_LESSONS = 400
MAX_BLOCKS_PER_LESSON = 200

PROGRAM_FIELDS = {
    "title", "subtitle", "shortDescription", "programType", "difficultyLevel", "audience", "topicSlugs", "overview",
    "overviewMarkdown", "learningOutcomes", "skills", "prerequisites", "durationValue", "durationUnit", "deliveryMode",
    "primaryFormat", "sequentialUnlock", "finalAssessment",
}
# Commercial, access, publishing and identity settings: never imported.
IGNORED_PROGRAM_FIELDS = {
    "id", "slug", "status", "accessType", "checkoutMode", "productSlug", "product", "price", "salePrice", "currency",
    "prices", "externalUrl", "registrationRequired", "lifetimeAccess", "circleInclusion", "featured", "seo",
    "heroMediaId", "heroMedia", "primaryInstructorSlug", "coInstructorSlugs", "providerOrganizationSlug", "eventSlugs",
    "relatedArticleSlugs", "relatedResourceSlugs", "certificateEnabled", "certificateTitle", "certificateSignatoryName",
    "certificateSignatoryTitle", "completionRules", "completionRulesApplyTo", "publishedAt", "createdAt", "updatedAt",
}
MODULE_FIELDS = {"id", "title", "description", "assessment", "lessons"}
LESSON_FIELDS = {
    "id", "title", "lessonType", "summary", "durationMinutes", "externalUrl", "articleSlug", "resourceSlug", "content",
    "markdown", "transcript", "captionsUrl", "videoProvider",
}
IGNORED_LESSON_FIELDS = {"isPreview", "thumbnailMediaId", "thumbnail", "sortOrder", "progress", "completed"}
FINAL_ASSESSMENT_FIELDS = {"questions", "settings", "required", "passingScore"}

PLACEHOLDER_TITLE = "File to add: "


class ImportResult:
    def __init__(self):
        self.errors = []
        self.notices = []
        self.ignored = []

    def error(self, path, message, field=None):
        self.errors.append({"path": path, "field": field, "message": message})

    def notice(self, path, message):
        self.notices.append({"path": path, "message": message})


def _label(kind, index, title):
    title = (title or "").strip() if isinstance(title, str) else ""
    return f'{kind} {index}' + (f' "{title[:60]}"' if title else "")


def _join(*parts):
    return " › ".join(p for p in parts if p)


def _check_keys(obj, allowed, ignored, path, result, what):
    for key in obj:
        if key in allowed:
            continue
        if key in ignored:
            result.ignored.append({"path": path or "Course", "field": key})
            continue
        result.error(path or "Course", f'Unknown {what} field "{key}".', field=key)


QUESTION_FIELDS = {"id", "prompt", "kind", "options", "explanation", "points", "scenario"}
OPTION_FIELDS = {"id", "text", "correct"}


def _check_question_keys(questions, path, result):
    """Questions and options: a misspelt field (e.g. "explaination") is an
    error, never silently dropped by the sanitiser."""
    for qi, question in enumerate(questions if isinstance(questions, list) else [], start=1):
        if not isinstance(question, dict):
            continue
        qpath = _join(path, f"Question {qi}")
        _check_keys(question, QUESTION_FIELDS, set(), qpath, result, "question")
        for oi, option in enumerate(question.get("options") if isinstance(question.get("options"), list) else [], start=1):
            if isinstance(option, dict):
                _check_keys(option, OPTION_FIELDS, set(), _join(qpath, f"Option {oi}"), result, "option")


def placeholder_block(block, reason):
    """A Callout that says plainly a file still has to be uploaded. It never
    claims a file exists, and a course cannot be published while one remains
    (learning._validate_for_publish)."""
    label = (block.get("label") or block.get("title") or "untitled file") if isinstance(block, dict) else "untitled file"
    kind = "audio" if isinstance(block, dict) and block.get("type") == "audio" else "file"
    note = block.get("note") or "" if isinstance(block, dict) else ""
    text = (f"Placeholder from an import: {reason} Upload the {kind} in this course's Materials, add a "
            f"{'Audio' if kind == 'audio' else 'Learning material'} block, then delete this callout.")
    if note:
        text += f" Note: {note}"
    return {"type": "highlight", "title": f"{PLACEHOLDER_TITLE}{str(label)[:140]}", "text": text, "listStyle": None,
            "items": [], "importPlaceholder": kind}


def _resolve_files(blocks, program, path, result):
    """Material / uploaded-audio blocks keep their file only when it belongs
    to THIS course; anything else becomes a placeholder."""
    from app.extensions import db
    from app.models.learning_material import LearningMaterial

    out = []
    for index, block in enumerate(blocks, start=1):
        is_file = block.get("type") == "material" or (block.get("type") == "audio" and block.get("source") == "upload")
        if not is_file:
            out.append(block)
            continue
        mid = block.get("materialId")
        material = None
        if program is not None and program.id is not None and isinstance(mid, int) and not isinstance(mid, bool):
            material = db.session.get(LearningMaterial, mid)
            if material is not None and material.learning_program_id != program.id:
                material = None
            if material is not None and block.get("type") == "audio" and not material.is_audio:
                material = None
        if material is not None:
            out.append(block)
            continue
        reason = ("the file is not part of this course." if mid else "no file was uploaded yet.")
        result.notice(_join(path, f"Block {index} ({TYPE_LABELS.get(block['type'])})"),
                      "Became a placeholder: upload the file after importing.")
        out.append(placeholder_block(block, reason))
    return out


def missing_media(blocks):
    """(block number, problem) for every Media Library reference that does
    not exist (an image deleted since the export, or a file from another
    site). Never silently kept as a broken image."""
    from app.extensions import db
    from app.models.media import Media

    out = []
    for index, block in enumerate(blocks, start=1):
        ref = block.get("media") if isinstance(block, dict) else None
        if ref is None:
            continue
        mid = ref.get("id") if isinstance(ref, dict) else None
        if not isinstance(mid, int) or isinstance(mid, bool) or db.session.get(Media, mid) is None:
            out.append((index, f"media {mid if mid is not None else '(no id)'} is not in this site's Media Library; "
                               "choose the image again after importing, or remove the reference."))
    return out


def _validate_blocks(raw_blocks, path, result, program, target="lesson"):
    """-> sanitized blocks (or None when the shape itself is wrong)."""
    from app.api.v1.learning import _question_problem
    from app.models.article import Article
    from app.models.resource import Resource as ResourceModel

    if not isinstance(raw_blocks, list):
        result.error(path, "content must be a list of blocks.", field="content")
        return None
    if len(raw_blocks) > MAX_BLOCKS_PER_LESSON:
        result.error(path, f"{len(raw_blocks)} blocks; the import limit is {MAX_BLOCKS_PER_LESSON} per lesson.", field="content")
        return None
    allowed = TARGET_TYPES[target]
    ok = True
    for index, block in enumerate(raw_blocks, start=1):
        where = _join(path, f"Block {index}")
        if not isinstance(block, dict):
            result.error(where, "each block must be an object with a \"type\".", field="type")
            ok = False
        elif block.get("type") not in allowed:
            result.error(where, f'"{block.get("type")}" is not a block type available here.', field="type")
            ok = False
        else:
            if block["type"] in ("quiz", "knowledgeCheck"):
                before_errors = len(result.errors)
                _check_question_keys(block.get("questions"), where + f" ({TYPE_LABELS.get(block['type'])})", result)
                ok = ok and len(result.errors) == before_errors
            for value in _strings(block):
                problem = unsafe_inline_problem(value)
                if problem:
                    result.error(_join(where + f" ({TYPE_LABELS.get(block['type'])})"), problem)
                    ok = False
                    break
    if not ok:
        return None
    blocks = _resolve_files([copy.deepcopy(b) for b in raw_blocks], program, path, result)
    for problem in block_problems(blocks):
        result.error(path, problem)
    for index, problem in missing_media(blocks):
        result.error(_join(path, f"Block {index} ({TYPE_LABELS.get(blocks[index - 1].get('type'))})"), problem, field="media")
    sanitized = sanitize_content_blocks(blocks)
    counts = {}
    for index, (before, after) in enumerate(zip(blocks, sanitized), start=1):
        kind = after.get("type")
        counts[kind] = counts.get(kind, 0) + 1
        where = _join(path, f"Block {index} ({TYPE_LABELS.get(kind, kind)})")
        if kind == "video" and not after.get("provider"):
            result.error(where, "use a YouTube, Vimeo, Wistia or Loom link (a full https:// URL).", field="url")
        if kind == "audio" and after.get("source") == "external" and not after.get("provider"):
            result.error(where, "use a full https:// link to the audio or podcast episode.", field="url")
        if kind == "articleLink":
            if not after.get("articleSlug") or Article.query.filter_by(slug=after["articleSlug"]).first() is None:
                result.error(where, f'no article with the slug "{before.get("articleSlug")}".', field="articleSlug")
        if kind == "resourceLink" and before.get("resourceSlug"):
            if not after.get("resourceSlug") or ResourceModel.query.filter_by(slug=after["resourceSlug"]).first() is None:
                result.error(where, f'no resource with the slug "{before.get("resourceSlug")}".', field="resourceSlug")
        if kind == "furtherReading" and len(after.get("links") or []) < len(before.get("links") or []):
            result.error(where, "every link needs a label and a safe https:// (or internal /path) URL.", field="links")
        if kind == "quiz":
            problem = _question_problem(after.get("questions"), "quiz")
            if problem:
                result.error(where, problem.split(": ", 1)[-1] if ": " in problem else problem, field="questions")
    if counts.get("video", 0) > 12:
        result.error(path, "at most 12 videos per lesson.")
    if counts.get("audio", 0) > 12:
        result.error(path, "at most 12 audio items per lesson.")
    if counts.get("quiz", 0) > 1:
        result.error(path, "one quiz per lesson (use knowledge checks for extra practice questions).")
    if counts.get("assignment", 0) > 3:
        result.error(path, "at most 3 assignments per lesson.")
    ids = [b.get("id") for b in sanitized if b.get("type") == "assignment"]
    if len(set(ids)) != len(ids):
        result.error(path, "each assignment needs its own id.")
    return sanitized


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _validate_assessment(raw, path, result, max_questions):
    """Module or final assessment -> sanitized definition (or None)."""
    from app.api.v1.learning import _question_problem
    from app.services.learning_quizzes import sanitize_assessment

    if raw is None:
        return None
    if not isinstance(raw, dict):
        result.error(path, "must be an object with \"questions\".")
        return None
    from app.services.learning_quizzes import DEFAULT_SETTINGS

    # A misspelt setting must not be dropped silently (the sanitiser below
    # discards unknown keys): name it, like any other unknown field.
    _check_keys(raw, set(DEFAULT_SETTINGS) | {"questions"}, set(), path, result, "assessment")
    _check_question_keys(raw.get("questions"), path, result)
    for problem in question_problems(raw.get("questions"), max_questions, path):
        result.error(path, problem.split(": ", 1)[-1] if problem.startswith(path) else problem)
    for problem in quiz_setting_problems(raw, path):
        result.error(path, problem.split(": ", 1)[-1] if problem.startswith(path) else problem)
    for value in _strings(raw):
        problem = unsafe_inline_problem(value)
        if problem:
            result.error(path, problem)
            break
    definition = sanitize_assessment(raw)
    problem = _question_problem(definition["questions"], path)
    if problem:
        result.error(path, problem.split(": ", 1)[-1])
    return definition


def _lesson_blocks(lesson, path, result, program):
    has_content, has_markdown = "content" in lesson, "markdown" in lesson
    if has_content and has_markdown:
        result.error(path, 'use either "content" (blocks) or "markdown", not both.', field="markdown")
        return None
    if has_markdown:
        if not isinstance(lesson["markdown"], str):
            result.error(path, "markdown must be text.", field="markdown")
            return None
        parsed = markdown_to_blocks(lesson["markdown"], "lesson")
        for item in parsed["report"].unsupported:
            result.notice(path, f'Markdown line {item["line"]}: {item["element"]} {item["action"]}. {item["detail"]}'.strip())
        for message in parsed["report"].notices:
            result.notice(path, f"Markdown: {message}")
        if parsed["title"]:
            result.notice(path, "Markdown: the H1 heading was not added (the lesson title comes from \"title\").")
        return _validate_blocks(parsed["blocks"], path, result, program)
    return _validate_blocks(lesson.get("content") or [], path, result, program)


def _int_or_error(value, path, field, result, low=0, high=10_000):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        result.error(path, f"{field} must be a whole number from {low} to {high:,}.", field=field)
        return None
    return value


def validate_document(doc, program=None):
    """-> (ImportResult, normalized) where normalized = {"program": {...},
    "modules": [...]} in the admin API's own input shape (camelCase keys),
    ready for LearningProgramInputSchema / LearningCurriculumInputSchema.
    `program` is the existing course for an update, or None for a new one."""
    from app.models.article import Article
    from app.models.learning import LESSON_TYPES
    from app.models.resource import Resource as ResourceModel

    result = ImportResult()
    if not isinstance(doc, dict):
        result.error("File", "the JSON must be an object.")
        return result, None
    if doc.get("format") != FORMAT:
        result.error("File", f'"format" must be "{FORMAT}".', field="format")
    if doc.get("version") != VERSION:
        result.error("File", f'"version" must be {VERSION} (this Studio reads version {VERSION}).', field="version")
    for key in doc:
        if key not in ("format", "version", "program", "modules", "exportedAt", "source", "includesAnswers"):
            result.error("File", f'Unknown top-level field "{key}".', field=key)
    if result.errors:
        return result, None

    meta = doc.get("program") if isinstance(doc.get("program"), dict) else None
    if meta is None:
        result.error("Course", '"program" must be an object with at least a "title".', field="program")
        return result, None
    _check_keys(meta, PROGRAM_FIELDS, IGNORED_PROGRAM_FIELDS, "Course", result, "course")
    out_program = {k: copy.deepcopy(v) for k, v in meta.items() if k in PROGRAM_FIELDS and k not in (
        "overviewMarkdown", "finalAssessment")}
    if not isinstance(meta.get("title"), str) or not meta["title"].strip():
        result.error("Course", "a title is required.", field="title")
    if "overview" in meta and "overviewMarkdown" in meta:
        result.error("Course", 'use either "overview" (blocks) or "overviewMarkdown", not both.', field="overviewMarkdown")
    elif "overviewMarkdown" in meta or "overview" in meta:
        if "overviewMarkdown" in meta:
            raw_overview = markdown_to_blocks(meta["overviewMarkdown"] if isinstance(meta["overviewMarkdown"], str) else "",
                                              "page")["blocks"]
        else:
            raw_overview = meta["overview"]
        overview = _validate_blocks(raw_overview, "Course › Overview", result, program, target="page")
        if overview is not None:
            out_program["overview"] = overview
    if program is None and meta.get("topicSlugs"):
        from app.models.taxonomy import Topic

        for slug in meta["topicSlugs"] if isinstance(meta["topicSlugs"], list) else []:
            if Topic.query.filter_by(slug=slug).first() is None:
                result.error("Course", f'no topic with the slug "{slug}".', field="topicSlugs")

    final = meta.get("finalAssessment")
    if final is not None:
        path = "Course › Final assessment"
        if not isinstance(final, dict):
            result.error(path, 'must be an object with "questions".', field="finalAssessment")
        else:
            _check_keys(final, FINAL_ASSESSMENT_FIELDS, set(), path, result, "final assessment")
            questions = final.get("questions") or []
            definition = _validate_assessment({**(final.get("settings") or {}), "questions": questions}, path, result,
                                              MAX_ASSESSMENT_QUESTIONS)
            if definition is not None:
                out_program["finalAssessment"] = questions
                if isinstance(final.get("settings"), dict):
                    out_program["finalAssessmentSettings"] = final["settings"]
                if "required" in final:
                    out_program["finalAssessmentRequired"] = final["required"] is True
                if final.get("passingScore") is not None:
                    out_program["finalAssessmentPassingScore"] = _int_or_error(final["passingScore"], path, "passingScore",
                                                                                result, 1, 100)

    modules_in = doc.get("modules", [])
    if not isinstance(modules_in, list):
        result.error("Course", '"modules" must be a list.', field="modules")
        return result, None
    if len(modules_in) > MAX_MODULES:
        result.error("Course", f"{len(modules_in)} modules; the import limit is {MAX_MODULES}.", field="modules")
        return result, None
    lesson_total = sum(len(m.get("lessons") or []) for m in modules_in if isinstance(m, dict))
    if lesson_total > MAX_LESSONS:
        result.error("Course", f"{lesson_total} lessons; the import limit is {MAX_LESSONS}.", field="modules")
        return result, None

    own_modules = {m.id: m for m in program.modules} if program is not None else {}
    out_modules = []
    for mi, module in enumerate(modules_in, start=1):
        mpath = _label("Module", mi, module.get("title") if isinstance(module, dict) else None)
        if not isinstance(module, dict):
            result.error(mpath, "each module must be an object.")
            continue
        _check_keys(module, MODULE_FIELDS, set(), mpath, result, "module")
        if not isinstance(module.get("title"), str) or not module["title"].strip():
            result.error(mpath, "a module title is required.", field="title")
        elif len(module["title"]) > 200:
            result.error(mpath, "the title is longer than 200 characters.", field="title")
        out_module = {"title": (module.get("title") or "").strip(), "description": module.get("description"), "lessons": []}
        module_id = module.get("id")
        existing = None
        if module_id is not None:
            existing = own_modules.get(module_id) if isinstance(module_id, int) else None
            if existing is None:
                if program is not None:
                    result.notice(mpath, f"id {module_id} is not a module of this course; it will be added as a new module.")
            else:
                out_module["id"] = module_id
        if "assessment" in module:
            definition = _validate_assessment(module["assessment"], _join(mpath, "Assessment"), result, 25)
            out_module["assessment"] = module["assessment"] if definition is not None else None
        own_lessons = {lesson.id: lesson for lesson in existing.lessons} if existing is not None else {}
        lessons_in = module.get("lessons") or []
        if not isinstance(lessons_in, list):
            result.error(mpath, '"lessons" must be a list.', field="lessons")
            lessons_in = []
        for li, lesson in enumerate(lessons_in, start=1):
            lpath = _join(mpath, _label("Lesson", li, lesson.get("title") if isinstance(lesson, dict) else None))
            if not isinstance(lesson, dict):
                result.error(lpath, "each lesson must be an object.")
                continue
            _check_keys(lesson, LESSON_FIELDS, IGNORED_LESSON_FIELDS, lpath, result, "lesson")
            title = lesson.get("title")
            if not isinstance(title, str) or not title.strip():
                result.error(lpath, "a lesson title is required.", field="title")
            elif len(title) > 200:
                result.error(lpath, "the title is longer than 200 characters.", field="title")
            lesson_type = lesson.get("lessonType", "text")
            if lesson_type not in LESSON_TYPES:
                result.error(lpath, f'lessonType must be one of: {", ".join(LESSON_TYPES)}.', field="lessonType")
            out_lesson = {k: lesson[k] for k in ("summary", "externalUrl", "articleSlug", "resourceSlug", "transcript",
                                                 "captionsUrl", "videoProvider") if k in lesson}
            out_lesson["title"] = (title or "").strip() if isinstance(title, str) else ""
            out_lesson["lessonType"] = lesson_type
            out_lesson["durationMinutes"] = _int_or_error(lesson.get("durationMinutes"), lpath, "durationMinutes", result, 0, 6000)
            if lesson_type in ("video", "recording", "external_link") and not lesson.get("externalUrl"):
                result.error(lpath, f'lessonType "{lesson_type}" needs an externalUrl.', field="externalUrl")
            if lesson.get("articleSlug") and Article.query.filter_by(slug=lesson["articleSlug"]).first() is None:
                result.error(lpath, f'no article with the slug "{lesson["articleSlug"]}".', field="articleSlug")
            if lesson.get("resourceSlug") and ResourceModel.query.filter_by(slug=lesson["resourceSlug"]).first() is None:
                result.error(lpath, f'no resource with the slug "{lesson["resourceSlug"]}".', field="resourceSlug")
            lesson_id = lesson.get("id")
            if lesson_id is not None:
                if isinstance(lesson_id, int) and lesson_id in own_lessons:
                    out_lesson["id"] = lesson_id
                elif program is not None:
                    result.notice(lpath, f"id {lesson_id} is not a lesson of this module; it will be added as a new lesson.")
            if "id" in out_lesson and "content" not in lesson and "markdown" not in lesson:
                # Existing course, lesson matched by id, no content in the file:
                # omitted keeps (the editor keeps its draft content; see
                # importedModulesToForm). An explicit [] still clears it.
                out_lesson["content"] = copy.deepcopy(own_lessons[out_lesson["id"]].content or [])
                out_lesson["contentKept"] = True
                result.notice(lpath, "no content in the file; the lesson's current content is kept.")
            else:
                blocks = _lesson_blocks(lesson, lpath, result, program)
                out_lesson["content"] = blocks if blocks is not None else []
            out_module["lessons"].append(out_lesson)
        out_modules.append(out_module)

    return result, {"program": out_program, "modules": out_modules}


def summarize(normalized, result):
    summary = {"modules": 0, "lessons": 0, "blocks": 0, "words": 0, "moduleAssessments": 0, "finalAssessmentQuestions": 0,
               "quizzes": 0, "knowledgeChecks": 0, "questions": 0, "assignments": 0, "videos": 0, "audio": 0,
               "placeholders": 0, "minutes": 0}
    if normalized:
        summary["finalAssessmentQuestions"] = len(normalized["program"].get("finalAssessment") or [])
        summary["questions"] += summary["finalAssessmentQuestions"]
        for module in normalized["modules"]:
            summary["modules"] += 1
            if module.get("assessment"):
                summary["moduleAssessments"] += 1
                summary["questions"] += len(module["assessment"].get("questions") or [])
            for lesson in module["lessons"]:
                summary["lessons"] += 1
                summary["minutes"] += lesson.get("durationMinutes") or 0
                stats = block_stats(lesson["content"])
                summary["blocks"] += stats["blocks"]
                summary["words"] += stats["words"]
                for b in lesson["content"]:
                    kind = b.get("type")
                    if kind == "quiz":
                        summary["quizzes"] += 1
                        summary["questions"] += len(b.get("questions") or [])
                    elif kind == "knowledgeCheck":
                        summary["knowledgeChecks"] += 1
                        summary["questions"] += len(b.get("questions") or [])
                    elif kind == "assignment":
                        summary["assignments"] += 1
                    elif kind == "video":
                        summary["videos"] += 1
                    elif kind == "audio":
                        summary["audio"] += 1
                    elif kind == "highlight" and b.get("importPlaceholder"):
                        summary["placeholders"] += 1
    summary["ignoredFields"] = result.ignored
    return summary


def curriculum_diff(program, normalized):
    """What saving the imported curriculum over this course would do."""
    from app.api.v1.learning import _progress_counts

    kept_modules = {m["id"] for m in normalized["modules"] if m.get("id") is not None}
    kept_lessons = {lesson["id"] for m in normalized["modules"] for lesson in m["lessons"] if lesson.get("id") is not None}
    current_lessons = {lesson.id: lesson for m in program.modules for lesson in m.lessons}
    progress = _progress_counts(set(current_lessons))
    return {
        "modulesAdded": sum(1 for m in normalized["modules"] if m.get("id") is None),
        "modulesUpdated": len(kept_modules),
        "modulesRemoved": [{"id": m.id, "title": m.title} for m in program.modules if m.id not in kept_modules],
        "lessonsAdded": sum(1 for m in normalized["modules"] for lesson in m["lessons"] if lesson.get("id") is None),
        "lessonsUpdated": len(kept_lessons),
        "lessonsRemoved": [
            {"id": lid, "title": lesson.title, "learnersWithProgress": progress.get(lid, 0)}
            for lid, lesson in current_lessons.items() if lid not in kept_lessons
        ],
    }


def to_input_payloads(normalized):
    """normalized -> (program payload, curriculum payload) for the real
    marshmallow input schemas (which reject anything unexpected)."""
    program = dict(normalized["program"])
    program["status"] = "draft"
    curriculum = {"modules": []}
    for module in normalized["modules"]:
        m = {"title": module["title"], "description": module.get("description"), "lessons": []}
        if "assessment" in module:
            m["assessment"] = module["assessment"]
        for lesson in module["lessons"]:
            lesson_payload = {k: v for k, v in lesson.items() if k not in ("id", "contentKept")}
            m["lessons"].append(lesson_payload)
        curriculum["modules"].append(m)
    return program, curriculum


# --- export -----------------------------------------------------------------

def _strip_question_answers(questions):
    out = []
    for q in questions or []:
        q = {k: v for k, v in q.items() if k != "explanation"}
        q["options"] = [{k: v for k, v in o.items() if k != "correct"} for o in q.get("options") or []]
        out.append(q)
    return out


def _export_blocks(blocks, include_answers):
    from app.extensions import db
    from app.models.learning_material import LearningMaterial

    out = []
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        block = copy.deepcopy(block)
        # Media Library images keep their reference ({id, mediaPath}: public
        # images of this site); an import checks that they still exist.
        if block.get("type") in ("quiz", "knowledgeCheck") and not include_answers:
            block["questions"] = _strip_question_answers(block.get("questions"))
        if block.get("materialId"):
            material = db.session.get(LearningMaterial, block["materialId"])
            # The file's display name only: never a path, URL or token.
            block["materialTitle"] = getattr(material, "title", None) if material else None
        out.append(block)
    return out


_EXPORT_PROGRAM_FIELDS = (
    ("title", "title"), ("subtitle", "subtitle"), ("shortDescription", "short_description"),
    ("programType", "program_type"), ("difficultyLevel", "difficulty_level"), ("audience", "audience"),
    ("learningOutcomes", "learning_outcomes"), ("skills", "skills"), ("prerequisites", "prerequisites"),
    ("durationValue", "duration_value"), ("durationUnit", "duration_unit"), ("deliveryMode", "delivery_mode"),
    ("primaryFormat", "primary_format"), ("sequentialUnlock", "sequential_unlock"),
)


def export_program(program, include_answers=False):
    """Course content only: no learner data (enrollments, progress, attempts,
    submissions, certificates), no prices/products/access settings, no file
    paths or tokens. Answers only when include_answers (staff with
    learning.manage asked for them)."""
    from datetime import datetime, timezone

    meta = {key: copy.deepcopy(getattr(program, attr, None)) for key, attr in _EXPORT_PROGRAM_FIELDS}
    meta = {k: v for k, v in meta.items() if v not in (None, "", [])}
    meta["topicSlugs"] = [t.slug for t in program.topics]
    meta["overview"] = _export_blocks(program.overview, include_answers)
    final_questions = program.final_assessment or []
    if final_questions:
        meta["finalAssessment"] = {
            "questions": final_questions if include_answers else _strip_question_answers(final_questions),
            "settings": program.final_assessment_settings or {},
            "required": bool(program.final_assessment_required),
            "passingScore": program.final_assessment_passing_score,
        }
    modules = []
    for module in sorted(program.modules, key=lambda m: m.sort_order or 0):
        m = {"id": module.id, "title": module.title, "description": module.description}
        if module.assessment:
            assessment = copy.deepcopy(module.assessment)
            if not include_answers:
                assessment["questions"] = _strip_question_answers(assessment.get("questions"))
            m["assessment"] = assessment
        m["lessons"] = []
        for lesson in sorted(module.lessons, key=lambda x: x.sort_order or 0):
            entry = {"id": lesson.id, "title": lesson.title, "lessonType": lesson.lesson_type, "summary": lesson.summary,
                     "durationMinutes": lesson.duration_minutes, "externalUrl": lesson.external_url,
                     "articleSlug": lesson.article.slug if lesson.article else None,
                     "resourceSlug": lesson.resource.slug if lesson.resource else None,
                     "content": _export_blocks(lesson.content, include_answers)}
            m["lessons"].append({k: v for k, v in entry.items() if v is not None})
        modules.append(m)
    return {
        "format": FORMAT,
        "version": VERSION,
        "exportedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "includesAnswers": bool(include_answers),
        "source": {"programId": program.id, "title": program.title},
        "program": meta,
        "modules": modules,
    }

