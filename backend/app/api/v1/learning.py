"""WSF Learning: structured educational offerings — see
app/models/learning.py's module docstring for the architecture decision
and what this deliberately does not own (pricing/scheduling/editorial
body/downloads, all left to Product/Event/Article/Resource).
"""
from flask import Blueprint, current_app, request
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_restful import Api, Resource
from sqlalchemy import and_, or_, text

from datetime import date as date_cls

from sqlalchemy import func

from app.extensions import db, limiter
from app.models.learning_certificate import LearningCertificate
from app.models.learning_enrollment import LearningAssessmentAttempt
from app.models.commerce import Product
from app.models.learning import (
    ACCESS_TYPES,
    LearningLesson,
    LearningModule,
    LearningProgram,
    LearningProgramEvent,
    LearningProgramRelatedArticle,
    VIDEO_LESSON_TYPES,
)
from app.models.article import Article
from app.models.learning_enrollment import LearningEnrollment
from app.models.media import Media
from app.models.opportunity import Event
from app.models.people import Author, Organization
from app.models.resource import Resource as ResourceModel
from app.models.taxonomy import CAREER_GOALS, Topic
from app.models.user import User
from app.schemas.learning import (
    LearningCurriculumInputSchema,
    LearningLessonSchema,
    LearningProgramInputSchema,
    LearningProgramSchema,
    admin_learning_program_summary_schema,
    learning_program_summary_schema,
    public_learning_program_schema,
)
from app.services.learning_catalog import FORMAT_LABELS, catalog_stats, program_ids_with_format
from app.services.curriculum_version import check_curriculum_version
from app.services.edit_conflicts import check_version, pop_expected_version
from app.services.content_blocks import MAX_ASSESSMENT_QUESTIONS, sanitize_questions, sanitize_editor_blocks
from app.services.homepage import validate_cta_url
from app.services.video_embed import is_safe_video_url, resolve_video_provider
from app.services.audit import log_action
from app.services.indexnow import capture_public_urls, notify_public_change
from app.services.career_hub import viewer_membership_label
from app.services.circle import circle_tier
from app.services.learning_access import (
    can_access_program_content,
    continuing_learner,
    lesson_is_open_preview,
    lessons_are_public,
    program_circle_inclusion,
)
from app.services.learning_certificates import program_issues_certificates
from app.services.learning_enrollments import progress_summary
from app.services.learning_assessments import check_knowledge_answers
from app.services.learning_paths import paths_containing_program
from app.services.public_visibility import public_learning_dump
from app.services.slugs import generate_unique_slug, validate_explicit_slug
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

learning_bp = Blueprint("learning", __name__)
api = Api(learning_bp)

program_schema = LearningProgramSchema(context={"include_answers": True})


def _require_active_user():
    verify_jwt_in_request()
    if not current_user or not current_user.is_active:
        raise ApiError("Account is inactive or no longer exists.", 403, code="forbidden")
    return current_user


def _current_user_or_none():
    """Optional-auth viewer resolution for the public endpoints below —
    anonymous access is always preserved (a missing/invalid token never
    raises); only used to compute the safe `viewerCanAccess` hint, never
    as authorization itself (see app/services/learning_access.py).
    """
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    if not current_user or not current_user.is_active:
        return None
    return current_user


# /learning/paths is the Learning Paths index, so no Program may take it.
RESERVED_LEARNING_SLUGS = ("paths",)


def _learning_slug(slug):
    if slug in RESERVED_LEARNING_SLUGS:
        raise ApiError(f'"{slug}" is reserved in WSF Learning. Choose another slug.', 400, code="reserved_slug")
    return slug


def _require_manage():
    user = _require_active_user()
    if not user.has_permission("learning.manage"):
        raise ApiError("You do not have permission to manage Learning programs.", 403, code="forbidden")
    return user


def _lookup_all(model, slugs, label):
    if not slugs:
        return []
    found = model.query.filter(model.slug.in_(slugs)).all()
    found_slugs = {item.slug for item in found}
    missing = [s for s in slugs if s not in found_slugs]
    if missing:
        raise ApiError(f'{label.capitalize()} "{missing[0]}" not found.', 404, code="not_found")
    return found


def _resolve_program_relations(data):
    resolved = {}

    resolved["primary_instructor"] = None
    if data.get("primary_instructor_slug"):
        author = Author.query.filter_by(slug=data["primary_instructor_slug"]).first()
        if author is None:
            raise ApiError(f'Instructor "{data["primary_instructor_slug"]}" not found.', 404, code="not_found")
        resolved["primary_instructor"] = author

    resolved["co_instructors"] = _lookup_all(Author, data.get("co_instructor_slugs", []), "instructor")

    resolved["provider_organization"] = None
    if data.get("provider_organization_slug"):
        org = Organization.query.filter_by(slug=data["provider_organization_slug"]).first()
        if org is None:
            raise ApiError(f'Organization "{data["provider_organization_slug"]}" not found.', 404, code="not_found")
        resolved["provider_organization"] = org

    resolved["product"] = None
    if data.get("product_slug"):
        product = Product.query.filter_by(slug=data["product_slug"]).first()
        if product is None:
            raise ApiError(f'Product "{data["product_slug"]}" not found.', 404, code="not_found")
        resolved["product"] = product

    resolved["events"] = _lookup_all(Event, data.get("event_slugs", []), "event")
    resolved["topics"] = _lookup_all(Topic, data.get("topic_slugs", []), "topic")
    resolved["related_articles"] = _lookup_all(Article, data.get("related_article_slugs", []), "article")
    resolved["related_resources"] = _lookup_all(ResourceModel, data.get("related_resource_slugs", []), "resource")

    return resolved


def _apply_course_checkout_mode(program, data):
    """Purchase-first only for an eligible WSF-owned paid digital course;
    anything else is (and stays) "account". Existing programmes keep their
    mode unless the editor sends one."""
    from app.services.course_purchases import checkout_mode_error

    if "checkout_mode" in data:
        error = checkout_mode_error(program, data["checkout_mode"])
        if error:
            raise ApiError(error, 422, code="validation_error", errors={"checkoutMode": [error]})
        program.checkout_mode = data["checkout_mode"]
    elif program.checkout_mode == "purchase_first" and checkout_mode_error(program, "purchase_first"):
        program.checkout_mode = "account"  # no longer eligible (e.g. access type changed)


def _existing_media_id(media_id, field, label):
    """`media_id` if that Media Library record exists, else a 404 naming
    the field (instead of a database foreign-key error at commit)."""
    if media_id is None:
        return None
    if db.session.get(Media, media_id) is None:
        raise ApiError(f"{label} not found in the Media Library.", 404, code="not_found",
                       errors={field: [f"{label} not found in the Media Library."]})
    return media_id


def _apply_final_assessment(program, data):
    """Only what was sent changes. Questions: omitted = keep, a list =
    replace (an empty list or null removes them all). Required/passing
    score: omitted = keep. "Required" is never left on without questions."""
    if "final_assessment" in data:
        from app.services.content_limits import assert_assessment_within_limits

        assert_assessment_within_limits(data["final_assessment"] or [], MAX_ASSESSMENT_QUESTIONS, "Final assessment")
        program.final_assessment = sanitize_questions(data["final_assessment"] or [], MAX_ASSESSMENT_QUESTIONS)
    if "final_assessment_required" in data:
        program.final_assessment_required = bool(data["final_assessment_required"])
    if "final_assessment_passing_score" in data:
        program.final_assessment_passing_score = data["final_assessment_passing_score"]
    elif program.final_assessment_passing_score is None:
        program.final_assessment_passing_score = 70
    if program.final_assessment is None:
        program.final_assessment = []
    program.final_assessment_required = bool(program.final_assessment_required) and bool(program.final_assessment)
    if "final_assessment_settings" in data:  # Phase 6; omitted = keep, null = original behaviour
        from app.services.learning_quizzes import sanitize_settings

        raw = data["final_assessment_settings"]
        if isinstance(raw, dict):
            from app.services.content_limits import quiz_setting_problems, raise_if_over_limits

            raise_if_over_limits(quiz_setting_problems(raw, "Final assessment settings"), "Final assessment settings")
        settings = sanitize_settings(raw) if isinstance(raw, dict) else None
        if settings is not None:
            settings.pop("required", None)  # the legacy columns stay authoritative
            settings.pop("passingScore", None)
        program.final_assessment_settings = settings


def _apply_completion_rules(program, data):
    """Phase 7. Omitted = keep. A change never touches learners who already
    completed; unfinished learners follow the explicit choice
    (completionRulesApplyTo, default "new_learners": they keep the rules
    they had). Learners moved to looser rules are completed (and certified)
    if they now qualify."""
    from app.services.learning_progression import RULE_KEYS, change_program_rules, sanitize_rules

    if "sequential_unlock" in data:
        program.sequential_unlock = data["sequential_unlock"]
    elif program.sequential_unlock is None:
        program.sequential_unlock = "off"
    if "completion_rules" not in data:
        return
    raw = data["completion_rules"]
    rules = sanitize_rules(raw) if isinstance(raw, dict) else None
    if rules is not None and not any(rules[k] for k in RULE_KEYS):
        raise ApiError("Completion needs at least one requirement.", 422, code="validation_error",
                       errors={"completionRules": ["Choose at least one requirement."]})
    apply_to = data.get("completion_rules_apply_to") or "new_learners"
    change_program_rules(program, rules, apply_to)
    if apply_to == "unfinished_learners" and program.id is not None:
        from app.models.learning_enrollment import LearningEnrollment
        from app.services.learning_enrollments import _apply_completion, progress_summary

        db.session.flush()
        for enrollment in LearningEnrollment.query.filter(LearningEnrollment.learning_program_id == program.id,
                                                          LearningEnrollment.status == "active",
                                                          LearningEnrollment.completed_at.is_(None)).all():
            _apply_completion(enrollment, progress_summary(enrollment, program))


def _refuse_new_partner_circle(program, data, relations):
    """Batch D2 / O22: a partner programme can't newly become Circle-only
    (Circle would then grant it with no partner compensation model).
    Existing partner Circle-only programmes keep their access and can still
    be saved; they are listed for reconciliation instead (O27)."""
    was_partner_circle = (program.id is not None and program.provider_organization_id is not None
                          and program.access_type == "circle_only")
    if relations["provider_organization"] is not None and data.get("access_type", "free") == "circle_only" \
            and not was_partner_circle:
        raise ApiError("A partner programme can't be WSF Circle-only until a partner compensation model for "
                       "memberships is approved (owner decision O22).", 422, code="partner_circle_not_allowed",
                       errors={"access_type": ["Not available for partner programmes."]})


def _apply_program_fields(program, data, relations):
    _refuse_new_partner_circle(program, data, relations)  # before anything is changed
    program.title = data["title"]
    program.subtitle = data.get("subtitle")
    program.short_description = data.get("short_description")
    program.program_type = data.get("program_type", "course")
    program.difficulty_level = data.get("difficulty_level")
    program.audience = data.get("audience", [])
    program.overview = sanitize_editor_blocks(data.get("overview", []), "Overview")
    program.learning_outcomes = [o.strip() for o in data.get("learning_outcomes", []) if o and o.strip()]
    program.skills = [k.strip() for k in data.get("skills", []) if k and k.strip()]
    program.lifetime_access = data.get("lifetime_access") or "default"
    _apply_final_assessment(program, data)
    _apply_completion_rules(program, data)
    program.prerequisites = data.get("prerequisites", [])
    program.duration_value = data.get("duration_value")
    program.duration_unit = data.get("duration_unit")
    if "hero_media_id" in data:  # omitted = keep the current cover; null = remove it
        program.hero_media_id = _existing_media_id(data["hero_media_id"], "heroMediaId", "Cover image")
    program.primary_instructor = relations["primary_instructor"]
    program.co_instructors = relations["co_instructors"]
    program.provider_organization = relations["provider_organization"]
    program.delivery_mode = data.get("delivery_mode", "self_paced")
    if "primary_format" in data:  # omitted = keep; null = automatic
        program.primary_format = data["primary_format"]
    program.access_type = data.get("access_type", "free")
    if "registration_required" in data:  # omitted = keep (new courses default to True)
        program.registration_required = bool(data["registration_required"])
    program.product = relations["product"]
    _apply_course_checkout_mode(program, data)
    program.external_url = data.get("external_url")
    program.topics = relations["topics"]
    program.related_resources = relations["related_resources"]
    program.featured = data.get("featured", False)
    program.seo = data.get("seo")
    for field in ("certificate_enabled", "certificate_title", "certificate_signatory_name", "certificate_signatory_title"):
        if field in data:
            value = data[field]
            setattr(program, field, value.strip() or None if isinstance(value, str) else value)

    program.related_article_links = [
        LearningProgramRelatedArticle(article_id=article.id, position=i)
        for i, article in enumerate(relations["related_articles"])
    ]
    program.event_links = [
        LearningProgramEvent(event_id=event.id, position=i) for i, event in enumerate(relations["events"])
    ]


def _is_meaningful_lesson(lesson):
    """True iff `lesson` actually carries the content its own lesson_type
    promises — never requires video/audio (Module 10, part B: "do not
    force video"), and a pure-text program satisfies this through
    text/activity lessons alone. Same "real content, not an empty shell"
    check Resource/Job/Event already apply to their own body fields.
    """
    if lesson.lesson_type in ("text", "activity"):
        return bool(
            lesson.content
            and any(
                (block.get("text") or block.get("items")) for block in lesson.content if isinstance(block, dict)
            )
        )
    if lesson.lesson_type == "article":
        return lesson.article_id is not None
    if lesson.lesson_type == "resource":
        return lesson.resource_id is not None
    # external_link and video both resolve through external_url (see
    # app/models/learning.py's LearningLesson docstring) — video is never
    # required, but a video lesson an editor did add is just as
    # "meaningful" as an external_link one once its URL is set.
    return bool(lesson.external_url)


def _resolve_lesson_video(lesson_data, lesson_type, external_url):
    """Video/recording metadata for one submitted lesson. Non-video
    lessons always store none (so switching a lesson's type never leaves
    stale video facts behind). Provider is detected from the URL; a
    contradicting explicit provider, an unsafe captions URL or an unknown
    thumbnail media id is rejected (422/404)."""
    empty = {"video_provider": None, "transcript": None, "captions_url": None, "thumbnail_media_id": None}
    if lesson_type not in VIDEO_LESSON_TYPES:
        return empty
    title = lesson_data["title"]
    try:
        provider = resolve_video_provider(external_url, lesson_data.get("video_provider"))
    except ValueError as exc:
        raise ApiError(f'Lesson "{title}": {exc}', 422, code="invalid_url")
    captions_url = (lesson_data.get("captions_url") or "").strip() or None
    if captions_url and not is_safe_video_url(captions_url):
        raise ApiError(f'Lesson "{title}" has an unsafe captions URL.', 422, code="invalid_url")
    thumbnail_id = lesson_data.get("thumbnail_media_id")
    if thumbnail_id is not None and db.session.get(Media, thumbnail_id) is None:
        raise ApiError(f'Lesson "{title}": thumbnail image not found.', 404, code="not_found")
    transcript = (lesson_data.get("transcript") or "").strip() or None
    video = {"video_provider": provider, "transcript": transcript, "captions_url": captions_url}
    # Omitted thumbnail = keep the lesson's current one (null removes it).
    if "thumbnail_media_id" in lesson_data:
        video["thumbnail_media_id"] = thumbnail_id
    return video


def _validate_for_publish(program):
    """Enforced only when a program's effective status is "published" — a
    draft may stay incomplete indefinitely, but the public CTA a published
    program promises must actually work (spec: "no fake course gating",
    "public CTA uses Product relationship").

    circle_only additionally requires a real curriculum (Module 10, part
    B) — at least one module containing at least one meaningful lesson —
    so a paid-member program can never be published as an empty shell.
    Entirely satisfied by plain text/activity lessons; video/audio is
    never required. Normal workflow is unaffected: a draft may still
    carry zero modules indefinitely (this only runs when status is
    actually "published").
    """
    errors = []
    if program.access_type == "product" and program.product_id is None:
        errors.append('A "product" access program must be linked to a Product before publishing.')
    if program.access_type == "external":
        if not program.external_url:
            errors.append('An "external" access program needs an external URL before publishing.')
        else:
            try:
                validate_cta_url(program.external_url, field_name="external_url")
            except Exception:
                errors.append("The external URL is not a safe http(s) link.")
    if program.primary_instructor_id is None:
        errors.append("An instructor is required before publishing.")
    if program.access_type == "circle_only":
        if not program.modules:
            errors.append("A WSF Circle program needs at least one curriculum module before publishing.")
        elif not any(_is_meaningful_lesson(lesson) for module in program.modules for lesson in module.lessons):
            errors.append("A WSF Circle program needs at least one lesson with real content before publishing.")
    placeholders = sum(
        1 for module in program.modules for lesson in module.lessons for block in (lesson.content or [])
        if isinstance(block, dict) and block.get("type") == "highlight" and block.get("importPlaceholder")
    )
    if placeholders:
        # Batch C6: an imported course never claims a file it does not have.
        errors.append(f"{placeholders} file placeholder(s) from an import still need their files: upload them in "
                      "Materials, add the file blocks and delete the placeholders before publishing.")
    if errors:
        raise ApiError(errors[0], 422, code="publish_validation_failed", errors=errors)


def _dump_from_id(program_id, schema):
    program = LearningProgram.query.get(program_id)
    return schema.dump(program)


def _programs_with_lesson_type(lesson_type):
    return (
        db.session.query(LearningModule.learning_program_id)
        .join(LearningLesson, LearningLesson.module_id == LearningModule.id)
        .filter(LearningLesson.lesson_type == lesson_type)
    )


class LearningFacetsResource(Resource):
    """Which optional public filters have real content behind them, so the
    Learning page never shows a filter that would return nothing (e.g.
    "Video lessons" before any published program has one). Two EXISTS
    checks over published programs; no per-program work."""

    def get(self):
        published = LearningProgram.query.filter_by(status="published")
        formats = {
            t: db.session.query(published.filter(LearningProgram.id.in_(_programs_with_lesson_type(t))).exists()).scalar()
            for t in VIDEO_LESSON_TYPES
        }
        # Career goals with at least one published course (via its published
        # Topics), and the derived formats that actually exist — so the
        # Learning page never offers a goal or format filter that is empty.
        goal_rows = (
            db.session.query(Topic.career_goal)
            .join(LearningProgram.topics)
            .filter(LearningProgram.status == "published", Topic.status == "published", Topic.career_goal.isnot(None))
            .distinct()
            .all()
        )
        goals = sorted({row[0] for row in goal_rows if row[0] in CAREER_GOALS}, key=CAREER_GOALS.index)
        published_ids = [row[0] for row in published.with_entities(LearningProgram.id).all()]
        derived = {stats["format"] for stats in catalog_stats(published_ids).values() if stats["format"]}
        return success_response({
            "lessonFormats": [t for t in VIDEO_LESSON_TYPES if formats[t]],
            "careerGoals": goals,
            "formats": [f for f in FORMAT_LABELS if f in derived],
        })


class LearningProgramPublicListResource(Resource):
    def get(self):
        query = LearningProgram.query.filter_by(status="published")

        if request.args.get("program_type"):
            query = query.filter(LearningProgram.program_type == request.args["program_type"])
        if request.args.get("difficulty_level"):
            query = query.filter(LearningProgram.difficulty_level == request.args["difficulty_level"])
        if request.args.get("delivery_mode"):
            query = query.filter(LearningProgram.delivery_mode == request.args["delivery_mode"])
        if request.args.get("access_type"):
            query = query.filter(LearningProgram.access_type == request.args["access_type"])
        if request.args.get("topic"):
            query = query.filter(LearningProgram.topics.any(slug=request.args["topic"]))
        if request.args.get("audience"):
            # audience is a small JSON list column (a handful of controlled
            # values from AUDIENCE_TYPES, never large or user-authored) —
            # a plain text-cast ILIKE on the serialized JSON is simplest and
            # correct here (a real `@>` containment operator needs a JSONB
            # column, which nothing else in this app uses either).
            query = query.filter(db.cast(LearningProgram.audience, db.Text).ilike(f'%"{request.args["audience"]}"%'))
        if request.args.get("featured") == "true":
            query = query.filter(LearningProgram.featured.is_(True))
        if request.args.get("format") in FORMAT_LABELS:
            query = query.filter(LearningProgram.id.in_(program_ids_with_format(request.args["format"])))
        goal = (request.args.get("goal") or "").strip().lower().replace("-", "_")
        if goal in CAREER_GOALS:
            query = query.filter(LearningProgram.topics.any(and_(Topic.career_goal == goal, Topic.status == "published")))
        if request.args.get("lesson_format") in VIDEO_LESSON_TYPES:
            query = query.filter(LearningProgram.id.in_(_programs_with_lesson_type(request.args["lesson_format"])))
        if request.args.get("q"):
            like = f"%{request.args['q']}%"
            query = query.filter(
                or_(
                    LearningProgram.title.ilike(like),
                    LearningProgram.subtitle.ilike(like),
                    LearningProgram.short_description.ilike(like),
                )
            )

        query = query.order_by(LearningProgram.featured.desc(), LearningProgram.created_at.desc())
        result = paginate(query, schema=None)
        summary_schema = learning_program_summary_schema()
        summary_schema.context = {"catalog_stats": catalog_stats([p.id for p in result["items"]])}
        # Linked instructors/provider/topics only when each is itself public.
        items = [public_learning_dump(summary_schema.dump(p), p) for p in result["items"]]
        from app.services.sponsorships import live_for_programs

        sponsored = live_for_programs([p.id for p in result["items"]])
        for item, program in zip(items, result["items"]):  # card facts (never invented)
            item["certificateAvailable"] = program_issues_certificates(program)
            live = sponsored.get(program.id) or []
            item["sponsorship"] = ({"label": live[0]["label"], "sponsorName": live[0]["sponsorName"]}
                                   if live else None)
        return success_response(items, meta=result["meta"])


PRIVATE_NO_STORE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}


def _add_preview_lessons(payload, program):
    """Outline payloads carry no lesson bodies. A free-preview lesson
    (explicit editor opt-in; never on external courses) is put back in
    full, with the same answer-free public lesson shape a public course
    uses: knowledge-check answers stay hidden and the final assessment is
    never part of a lesson."""
    if program.access_type == "external":
        return
    previews = {lesson.id: lesson for module in program.modules for lesson in module.lessons if lesson.is_preview}
    if not previews:
        return
    schema = LearningLessonSchema()
    for module in payload.get("modules") or []:
        for index, lesson in enumerate(module.get("lessons") or []):
            if lesson.get("id") in previews:
                full = schema.dump(previews[lesson["id"]])
                full.update({"isPreview": True, "contentAvailable": True})
                module["lessons"][index] = full


def learning_components(program):
    counts = {"videos": 0, "audio": 0, "materials": 0, "quizzes": 0, "knowledgeChecks": 0, "assignments": 0,
              "moduleAssessments": 0}
    for module in program.modules:
        if isinstance(module.assessment, dict) and module.assessment.get("questions"):
            counts["moduleAssessments"] += 1
        for lesson in module.lessons:
            if lesson.lesson_type in ("video", "recording"):
                counts["videos"] += 1
            for block in lesson.content or []:
                kind = block.get("type") if isinstance(block, dict) else None
                key = {"video": "videos", "audio": "audio", "material": "materials", "quiz": "quizzes",
                       "knowledgeCheck": "knowledgeChecks", "assignment": "assignments"}.get(kind)
                if key:
                    counts[key] += 1
    counts["finalAssessment"] = bool(program.final_assessment)
    return counts


def completion_summary(program):
    from app.services.learning_progression import program_rules, unlock_mode

    rules = program_rules(program)
    labels = {
        "requireAllLessons": "Complete every lesson",
        "requireLessonQuizzes": "Pass the required lesson quizzes",
        "requireModuleAssessments": "Pass the required module assessments",
        "requireAssignmentsSubmitted": "Submit the required assignments",
        "requireAssignmentsPassed": "Have the required assignments passed by a reviewer",
    }
    items = [labels[k] for k in labels if rules.get(k) and not (k == "requireAssignmentsSubmitted" and rules.get("requireAssignmentsPassed"))]
    if program.final_assessment_required and program.final_assessment:
        items.append(f"Pass the final assessment ({program.final_assessment_passing_score}%)")
    return {"requirements": items, "sequentialUnlock": unlock_mode(program)}


def build_public_program_payload(program, viewer):
    """The public detail payload — full curriculum for `free`, a SAFE
    OUTLINE for circle_only/external/product (see
    public_learning_program_schema). `requiresCircle`/`viewerCanAccess`
    are UI guidance only (spec section K) — the real rule is
    app/services/learning_access.py's can_access_program_content, never
    re-derived here; backend endpoints remain the actual authority.
    """
    payload = public_learning_dump(public_learning_program_schema(program).dump(program), program)
    public = lessons_are_public(program)
    payload["lessonsPublic"] = public
    payload["registrationRequired"] = program.access_type == "free" and not public
    if not public:
        _add_preview_lessons(payload, program)
    payload["requiresCircle"] = program.access_type == "circle_only"
    # Only advertised when this program actually issues WSF certificates.
    payload["certificateAvailable"] = program_issues_certificates(program)
    payload["viewerCanAccess"] = can_access_program_content(program, viewer)
    # Standalone purchase (eligible product courses only): price, checkout
    # mode, and whether this viewer already owns it. Guidance only.
    from app.services.course_purchases import has_course_purchase, public_course_pricing

    purchase = public_course_pricing(program)
    if purchase is not None:
        purchase["viewerOwns"] = has_course_purchase(viewer, program)
    payload["purchase"] = purchase
    # Published Learning Paths that include this course (title/slug only).
    payload["learningPaths"] = [{"slug": p.slug, "title": p.title} for p in paths_containing_program(program.id)]
    # Phase 8: what the course contains and what completion asks for —
    # counts and rules only (never questions, answers or file details).
    payload["learningComponents"] = learning_components(program)
    payload["completionSummary"] = completion_summary(program)
    # Batch D6b: live sponsorships only (acknowledgement, never access or price).
    from app.services.sponsorships import live_for_programs

    payload["sponsorships"] = live_for_programs([program.id]).get(program.id, [])
    # Viewer-specific (null for anonymous / not covered): e.g. "Included
    # with your Lifetime membership" for an eligible product program —
    # UI guidance only; enrollment/curriculum endpoints stay authoritative.
    payload["viewerMembershipLabel"] = viewer_membership_label(
        program_circle_inclusion(program)["scope"], circle_tier(viewer) if viewer else None,
        free=program.access_type == "free",
    )
    return payload


class LearningKnowledgeCheckResource(Resource):
    """Immediate feedback for a lesson's knowledge-check questions. The
    lesson's Program must be published and the lesson open to this viewer
    (a public course, a free preview, or the can_access_program_content
    rule of the protected curriculum). Never blocks or records progress.
    Rate limited per client (it reveals the correct options)."""

    decorators = [limiter.limit("60 per minute")]

    def post(self, lesson_id):
        lesson = db.session.get(LearningLesson, lesson_id)
        program = lesson.module.program if lesson is not None and lesson.module is not None else None
        viewer = _current_user_or_none()
        if program is None or not (program.status == "published" or continuing_learner(program, viewer)):
            raise ApiError("Lesson not found.", 404, code="not_found")
        if not (lesson_is_open_preview(lesson) or can_access_program_content(program, viewer)):
            raise ApiError("You do not have access to this lesson.", 403, code="access_denied")
        data = request.get_json(silent=True) or {}
        return success_response({"results": check_knowledge_answers(lesson, data.get("answers"))})


class LearningProgramPublicDetailResource(Resource):
    def get(self, slug):
        program = LearningProgram.query.filter_by(slug=slug).first()
        viewer = _current_user_or_none()
        # Batch D3c: an unpublished partner programme under revision stays
        # openable ONLY by learners already actively enrolled in it — for
        # everyone else it does not exist (same 404 as an unknown slug).
        if program is None or not (program.status == "published" or continuing_learner(program, viewer)):
            raise ApiError("Learning program not found.", 404, code="not_found")
        body = build_public_program_payload(program, viewer)
        if program.status != "published":
            body["underRevision"] = True
        # Viewer-specific (access, enrollment hints, preview bodies): never
        # stored by a shared or browser cache.
        payload, status = success_response(body)
        return payload, status, PRIVATE_NO_STORE


class AdminLearningProgramListResource(Resource):
    def get(self):
        _require_manage()
        query = LearningProgram.query

        if request.args.get("status"):
            query = query.filter(LearningProgram.status == request.args["status"])
        if request.args.get("program_type"):
            query = query.filter(LearningProgram.program_type == request.args["program_type"])
        if request.args.get("delivery_mode"):
            query = query.filter(LearningProgram.delivery_mode == request.args["delivery_mode"])
        if request.args.get("access_type"):
            query = query.filter(LearningProgram.access_type == request.args["access_type"])
        if request.args.get("instructor"):
            query = query.join(Author, LearningProgram.primary_instructor_id == Author.id).filter(
                Author.slug == request.args["instructor"]
            )
        if request.args.get("featured") == "true":
            query = query.filter(LearningProgram.featured.is_(True))
        if request.args.get("q"):
            like = f"%{request.args['q']}%"
            from sqlalchemy import or_

            query = query.filter(or_(LearningProgram.title.ilike(like), LearningProgram.subtitle.ilike(like)))

        query = query.order_by(LearningProgram.updated_at.desc())
        result = paginate(query, schema=None)
        schema = admin_learning_program_summary_schema()
        schema.context = {"catalog_stats": catalog_stats([p.id for p in result["items"]])}
        return success_response(schema.dump(result["items"], many=True), meta=result["meta"])

    def post(self):
        user = _require_manage()
        data = LearningProgramInputSchema().load(request.get_json(silent=True) or {})
        relations = _resolve_program_relations(data)

        program = LearningProgram()
        if data.get("slug"):
            program.slug = _learning_slug(validate_explicit_slug(LearningProgram, data["slug"]))
        else:
            program.slug = generate_unique_slug(LearningProgram, data["title"])
            if program.slug in RESERVED_LEARNING_SLUGS:
                program.slug = generate_unique_slug(LearningProgram, f"{data['title']} course")

        _apply_program_fields(program, data, relations)
        program.status = data.get("status", "draft")
        db.session.add(program)
        if program.status == "published":
            program.published_at = db.func.now()
            # Flush so the primary_instructor relationship assigned above is
            # synchronized to primary_instructor_id before validation reads
            # it — on a brand-new object nothing has flushed yet, so the FK
            # column would otherwise still read None even with a valid
            # instructor attached.
            db.session.flush()
            _validate_for_publish(program)
        db.session.commit()

        log_action(user, "learning.create", "LearningProgram", program.id, {"status": program.status})
        notify_public_change({}, program)
        return success_response(program_schema.dump(program), status=201)


class AdminLearningProgramDetailResource(Resource):
    def get(self, program_id):
        _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        return success_response(program_schema.dump(program))

    def patch(self, program_id):
        user = _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        public_before = capture_public_urls(program)

        payload = request.get_json(silent=True) or {}
        # Batch B4: the version the editor loaded (optional, for older clients).
        check_version(program, pop_expected_version(payload), "This course")
        data = LearningProgramInputSchema().load(payload)
        relations = _resolve_program_relations(data)

        old_slug = program.slug
        if data.get("slug") and data["slug"] != old_slug:
            program.slug = _learning_slug(validate_explicit_slug(LearningProgram, data["slug"], current_id=program.id))

        old_status = program.status
        old_access_type = program.access_type
        new_status = data.get("status", old_status)
        publishing = new_status == "published" and old_status != "published"
        if publishing and program.review_status is not None:
            # D3a: a partner-authored draft is published only after WSF
            # approved this exact content. Checked before any field changes.
            from app.services.partner_content import publish_blocker

            blocker = publish_blocker(program)
            if blocker:
                raise ApiError(blocker, 409, code="partner_review_required")
        _apply_program_fields(program, data, relations)

        if publishing:
            program.published_at = db.func.now()
            if program.review_status is not None:
                from app.services.partner_content import mark_published

                mark_published(program, current_user)
        if new_status == "archived" and old_status != "archived":
            program.archived_at = db.func.now()
        program.status = new_status
        if program.status == "published":
            _validate_for_publish(program)

        db.session.commit()

        changes = {}
        if old_status != new_status:
            changes["from_status"] = old_status
            changes["to_status"] = new_status
        if old_access_type != program.access_type:
            changes["access_type_changed"] = {"from": old_access_type, "to": program.access_type}
        log_action(user, "learning.update", "LearningProgram", program.id, changes or None)

        notify_public_change(public_before, program)
        return success_response(program_schema.dump(program))


def _question_problem(questions, label):
    """A graded assessment must be answerable: each question needs a prompt,
    at least two options and a correct answer."""
    if not questions:
        return f"{label}: add at least one question."
    for i, q in enumerate(questions, start=1):
        if not (q.get("prompt") or "").strip():
            return f"{label}, question {i}: write the question."
        options = q.get("options") or []
        if len(options) < 2 or any(not (o.get("text") or "").strip() for o in options):
            return f"{label}, question {i}: give at least two answer options, each with text."
        if not any(o.get("correct") for o in options):
            return f"{label}, question {i}: mark the correct answer."
    return None


MAX_VIDEO_BLOCKS_PER_LESSON = 12
MAX_AUDIO_BLOCKS_PER_LESSON = 12


def _validate_lesson_blocks(blocks, lesson_title, program):
    """Save-time checks for lesson blocks that point at other records, so
    an editor gets a clear error instead of a silently broken link."""
    videos = [b for b in blocks or [] if isinstance(b, dict) and b.get("type") == "video"]
    if len(videos) > MAX_VIDEO_BLOCKS_PER_LESSON:
        raise ApiError(f'Lesson "{lesson_title}": at most {MAX_VIDEO_BLOCKS_PER_LESSON} videos per lesson.', 422, code="validation_error")
    assignments = [b for b in blocks or [] if isinstance(b, dict) and b.get("type") == "assignment"]
    if len(assignments) > 3:
        raise ApiError(f'Lesson "{lesson_title}": at most 3 assignments per lesson.', 422, code="validation_error")
    if len({b.get("id") for b in assignments}) != len(assignments):
        raise ApiError(f'Lesson "{lesson_title}": each assignment needs its own id.', 422, code="validation_error")
    quizzes = [b for b in blocks or [] if isinstance(b, dict) and b.get("type") == "quiz"]
    if len(quizzes) > 1:
        raise ApiError(f'Lesson "{lesson_title}": one quiz per lesson (use knowledge checks for extra practice questions).',
                       422, code="validation_error")
    for quiz in quizzes:
        problem = _question_problem(quiz.get("questions"), f'Lesson "{lesson_title}" quiz')
        if problem:
            raise ApiError(problem, 422, code="validation_error")
    audios = [b for b in blocks or [] if isinstance(b, dict) and b.get("type") == "audio"]
    if len(audios) > MAX_AUDIO_BLOCKS_PER_LESSON:
        raise ApiError(f'Lesson "{lesson_title}": at most {MAX_AUDIO_BLOCKS_PER_LESSON} audio items per lesson.', 422,
                       code="validation_error")
    for index, block in enumerate(blocks or [], start=1):
        if not isinstance(block, dict):
            continue
        if block.get("type") == "video" and not block.get("provider"):
            # The sanitiser blanks anything that isn't a YouTube, Vimeo,
            # Wistia or Loom link; say so rather than save an empty player.
            raise ApiError(f'Lesson "{lesson_title}", block {index} (Video): use a YouTube, Vimeo, Wistia or Loom link '
                           "(a full https:// URL).", 422, code="validation_error")
        if block.get("type") == "audio":
            if block.get("source") == "external" and not block.get("provider"):
                raise ApiError(f'Lesson "{lesson_title}", block {index} (Audio): use a full https:// link to the audio '
                               "or podcast episode.", 422, code="validation_error")
            if block.get("source") == "upload":
                from app.models.learning_material import LearningMaterial

                audio = db.session.get(LearningMaterial, block.get("materialId")) if block.get("materialId") else None
                if audio is None or audio.learning_program_id != program.id or not audio.is_audio:
                    raise ApiError(f'Lesson "{lesson_title}", block {index} (Audio): choose an MP3 or M4A file uploaded '
                                   "to this course.", 422, code="validation_error")
        if block.get("type") == "material":
            from app.models.learning_material import LearningMaterial

            material = db.session.get(LearningMaterial, block.get("materialId")) if block.get("materialId") else None
            if material is None or material.learning_program_id != program.id:
                raise ApiError(f'Lesson "{lesson_title}", block {index} (Learning material): choose a material uploaded '
                               "to this course.", 422, code="validation_error")
        if block.get("type") == "articleLink":
            slug = block.get("articleSlug")
            if not slug or Article.query.filter_by(slug=slug).first() is None:
                raise ApiError(f'Lesson "{lesson_title}", block {index} (Article link): choose an existing article.',
                               422, code="validation_error")


def _progress_counts(lesson_ids):
    from sqlalchemy import func

    from app.models.learning_enrollment import LearningLessonProgress

    if not lesson_ids:
        return {}
    return dict(
        db.session.query(LearningLessonProgress.lesson_id, func.count(LearningLessonProgress.id))
        .filter(LearningLessonProgress.lesson_id.in_(list(lesson_ids))).group_by(LearningLessonProgress.lesson_id).all()
    )


def _guard_progress_removal(original_lessons, progress_counts, new_modules, confirmed):
    """Removing a lesson deletes learners' completion rows for it. Refuse
    (changing nothing) unless the editor confirmed, and say exactly what
    would be lost. Lessons without learner progress are removed freely."""
    kept = {lesson.id for module in new_modules for lesson in module.lessons if lesson.id is not None}
    affected = [
        {"lessonId": lid, "title": title, "learnersWithProgress": progress_counts[lid]}
        for lid, title in original_lessons.items() if lid not in kept and progress_counts.get(lid)
    ]
    if affected and not confirmed:
        db.session.rollback()
        learners = sum(a["learnersWithProgress"] for a in affected)
        raise ApiError(
            f"Removing {len(affected)} lesson(s) would delete completion records for {learners} learner(s). "
            "Confirm to remove them anyway.", 409, code="curriculum_removal_confirmation_required",
            errors={"lessons": affected},
        )


def _apply_curriculum(program, data):
    """Validate a loaded LearningCurriculumInputSchema payload against THIS
    program's own rows and replace its module/lesson tree in place (ids
    kept). Raises ApiError (nothing changed) on any problem. Shared by the
    curriculum PUT and the Batch C6 program import, so an import runs the
    exact same checks as a save. The caller commits."""
    existing_modules_by_id = {m.id: m for m in program.modules}
    # Snapshot BEFORE anything is reassigned (see _guard_progress_removal).
    original_lessons = {lesson.id: lesson.title for m in program.modules for lesson in m.lessons}
    progress_counts = _progress_counts(original_lessons)

    new_modules = []
    seen_module_ids = set()
    for module_index, module_data in enumerate(data["modules"]):
        module_id = module_data.get("id")
        existing_lessons_by_id = {}
        if module_id is not None:
            module = existing_modules_by_id.get(module_id)
            if module is None:
                raise ApiError(f"Module {module_id} not found in this program.", 404, code="not_found")
            if module_id in seen_module_ids:
                raise ApiError(f"Module {module_id} was submitted more than once.", 422, code="validation_error")
            seen_module_ids.add(module_id)
            existing_lessons_by_id = {lesson.id: lesson for lesson in module.lessons}
        else:
            module = LearningModule()

        module.title = module_data["title"]
        module.description = module_data.get("description")
        module.sort_order = module_index
        if "assessment" in module_data:  # Phase 6; omitted = keep, null = remove
            from app.services.learning_quizzes import sanitize_assessment

            raw = module_data.get("assessment")
            if isinstance(raw, dict):
                from app.services.content_limits import assert_assessment_within_limits
                from app.services.learning_quizzes import MAX_QUIZ_QUESTIONS

                assert_assessment_within_limits(raw, MAX_QUIZ_QUESTIONS, f'Module "{module.title}" assessment')
            definition = sanitize_assessment(raw) if isinstance(raw, dict) else None
            if definition is not None:
                problem = _question_problem(definition["questions"], f'Module "{module.title}" assessment')
                if problem:
                    raise ApiError(problem, 422, code="validation_error")
            module.assessment = definition

        lessons = []
        seen_lesson_ids = set()
        for lesson_index, lesson_data in enumerate(module_data.get("lessons", [])):
            lesson_type = lesson_data.get("lesson_type", "text")
            article = None
            if lesson_data.get("article_slug"):
                article = Article.query.filter_by(slug=lesson_data["article_slug"]).first()
                if article is None:
                    raise ApiError(f'Article "{lesson_data["article_slug"]}" not found.', 404, code="not_found")
            resource = None
            if lesson_data.get("resource_slug"):
                resource = ResourceModel.query.filter_by(slug=lesson_data["resource_slug"]).first()
                if resource is None:
                    raise ApiError(f'Resource "{lesson_data["resource_slug"]}" not found.', 404, code="not_found")
            external_url = lesson_data.get("external_url")
            if external_url:
                try:
                    validate_cta_url(external_url, field_name="external_url")
                except Exception:
                    raise ApiError(
                        f'Lesson "{lesson_data["title"]}" has an unsafe external URL.', 422, code="invalid_url"
                    )
            if lesson_type in ("video", "recording", "external_link") and not external_url:
                raise ApiError(
                    f'Lesson "{lesson_data["title"]}" needs an external URL for lesson type "{lesson_type}".',
                    422,
                    code="validation_error",
                )

            video = _resolve_lesson_video(lesson_data, lesson_type, external_url)

            lesson_id = lesson_data.get("id")
            if lesson_id is not None:
                lesson = existing_lessons_by_id.get(lesson_id)
                if lesson is None:
                    raise ApiError(f"Lesson {lesson_id} not found in this module.", 404, code="not_found")
                if lesson_id in seen_lesson_ids:
                    raise ApiError(f"Lesson {lesson_id} was submitted more than once.", 422, code="validation_error")
                seen_lesson_ids.add(lesson_id)
            else:
                lesson = LearningLesson()

            lesson.title = lesson_data["title"]
            lesson.lesson_type = lesson_type
            lesson.summary = lesson_data.get("summary")
            # Omitted on an existing lesson = keep its blocks (media,
            # transcripts, checks, materials); an explicit [] clears them.
            if "content" in lesson_data or lesson.id is None:
                lesson.content = sanitize_editor_blocks(lesson_data.get("content") or [],
                                                        f'Module {module_index + 1}, lesson "{lesson_data["title"]}"')
            _validate_lesson_blocks(lesson.content, lesson_data["title"], program)
            lesson.article_id = article.id if article else None
            lesson.resource_id = resource.id if resource else None
            lesson.external_url = external_url
            lesson.duration_minutes = lesson_data.get("duration_minutes")
            if "is_preview" in lesson_data or lesson.is_preview is None:  # omitted = keep
                lesson.is_preview = bool(lesson_data.get("is_preview"))
            for key, value in video.items():
                setattr(lesson, key, value)
            lesson.sort_order = lesson_index
            lessons.append(lesson)

        module.lessons = lessons
        new_modules.append(module)

    # Everything above is resolved/validated against this program's
    # own existing rows only — now, with no further way to fail, the
    # tree is replaced: delete-orphan cascade removes any omitted
    # module/lesson (and, via LearningLesson's own cascade, that
    # lesson's LearningLessonProgress rows — spec: "removed lesson
    # progress is safely removed"), while every reused object above
    # keeps its existing id and is updated, not recreated.
    _guard_progress_removal(original_lessons, progress_counts, new_modules, data.get("confirm_removal"))
    program.modules = new_modules
    return new_modules


class AdminLearningCurriculumResource(Resource):
    """Replaces a program's modules+lessons tree IN PLACE rather than
    discarding and recreating every row — an existing module/lesson `id`
    (which LearningModuleInputSchema/LearningLessonInputSchema already
    accept) is matched against this program's OWN current curriculum and
    updated on the SAME row, so its id survives a normal edit. This is
    load-bearing: app/services/learning_enrollments.py's
    LearningLessonProgress rows FK to learning_lessons.id, so an id that
    silently changed on every save would otherwise sever a learner's
    progress from lessons that, from an editor's point of view, never
    moved (see that module's own docstring for how a learner's earned
    completion is preserved across curriculum edits — it depends on this).

    Still transaction-safe: every referenced Article/Resource is
    resolved and every external_url/id validated BEFORE the tree is
    swapped, and nothing here ever touches the Article/Resource rows a
    lesson referenced, or the LearningEnrollment/progress rows
    themselves — this resource updates curriculum shape only.

    SECURITY: a submitted module/lesson id is only ever matched against
    THIS program's own current modules/lessons (never a global lookup),
    so an id belonging to a different LearningProgram — or a lesson id
    belonging to a different module within this SAME program — is
    rejected as not-found rather than silently reattached or edited
    cross-program/cross-module.
    """

    def put(self, program_id):
        user = _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        public_before = capture_public_urls(program)

        payload = request.get_json(silent=True) or {}
        check_curriculum_version(program, payload)  # Batch B4
        data = LearningCurriculumInputSchema().load(payload)

        new_modules = _apply_curriculum(program, data)
        # Closes the obvious loophole in "a circle_only program needs real
        # curriculum before it can be published" (Module 10, part B): this
        # is the one other place a published program's modules/lessons
        # can change, so an already-published program must satisfy the
        # same check here, not only at the moment status first flips to
        # "published" (_apply_program_fields's/the detail PATCH's own
        # call site above).
        if program.status == "published":
            _validate_for_publish(program)
        db.session.commit()

        log_action(
            user,
            "learning.curriculum_update",
            "LearningProgram",
            program.id,
            {"module_count": len(new_modules), "lesson_count": sum(len(m.lessons) for m in new_modules)},
        )
        notify_public_change(public_before, program)
        return success_response(program_schema.dump(program))


def _dump_admin_enrollment(enrollment, attempts=None, certificates=None):
    user = enrollment.user
    summary = progress_summary(enrollment, enrollment.learning_program)
    return {
        "id": enrollment.id,
        "status": enrollment.status,
        "enrolled_at": enrollment.enrolled_at.isoformat() if enrollment.enrolled_at else None,
        "withdrawn_at": enrollment.withdrawn_at.isoformat() if enrollment.withdrawn_at else None,
        "completed_at": enrollment.completed_at.isoformat() if enrollment.completed_at else None,
        "completed_lessons": summary["completed_lessons"],
        "total_lessons": summary["total_lessons"],
        "progress_percent": summary["progress_percent"],
        "learner_name": user.full_name if user else None,
        "learner_email": user.email if user else None,
        "learner_country": user.country.name if user and user.country else None,
        # Outcomes only (scores, pass, certificate number): never answers or
        # private reflection notes, which WSF does not store.
        "final_assessment_best_score": enrollment.final_assessment_best_score,
        "final_assessment_passed": enrollment.final_assessment_passed_at is not None,
        "final_assessment_attempts": attempts.get(enrollment.id, 0) if attempts is not None else None,
        "certificate_number": certificates.get(enrollment.id) if certificates is not None else None,
    }


class LearningEnrollmentAdminListResource(Resource):
    """Read-only operational view for learning.manage staff — spec:
    "primarily operational/read-only"; "do not let staff casually mark
    lessons complete" / "fabricate completion". No mutation endpoint is
    exposed here at all, so learner lifecycle/progress stays entirely
    self-service (the spec explicitly allows leaving it that way rather
    than adding a staff withdraw/reactivate action).
    """

    def get(self, program_id):
        _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")

        query = LearningEnrollment.query.filter_by(learning_program_id=program.id).join(LearningEnrollment.user)

        state = request.args.get("state")
        if state == "current":
            query = query.filter(LearningEnrollment.status == "active", LearningEnrollment.completed_at.is_(None))
        elif state == "completed":
            query = query.filter(LearningEnrollment.status == "active", LearningEnrollment.completed_at.isnot(None))
        elif state == "withdrawn":
            query = query.filter(LearningEnrollment.status == "withdrawn")

        for arg, op in (("enrolled_from", "ge"), ("enrolled_to", "le")):
            raw = request.args.get(arg)
            if raw:
                try:
                    day = date_cls.fromisoformat(raw)
                except ValueError:
                    raise ApiError(f"{arg} must be a date (YYYY-MM-DD).", 422, code="validation_error")
                column = func.date(LearningEnrollment.enrolled_at)
                query = query.filter(column >= day if op == "ge" else column <= day)

        search_term = request.args.get("q")
        if search_term:
            like = f"%{search_term}%"
            query = query.filter(or_(User.first_name.ilike(like), User.last_name.ilike(like), User.email.ilike(like)))

        query = query.order_by(LearningEnrollment.enrolled_at.desc())
        result = paginate(query, schema=None)

        counts = {
            "current": LearningEnrollment.query.filter_by(
                learning_program_id=program.id, status="active"
            ).filter(LearningEnrollment.completed_at.is_(None)).count(),
            "completed": LearningEnrollment.query.filter_by(
                learning_program_id=program.id, status="active"
            ).filter(LearningEnrollment.completed_at.isnot(None)).count(),
            "withdrawn": LearningEnrollment.query.filter_by(learning_program_id=program.id, status="withdrawn").count(),
        }
        ids = [e.id for e in result["items"]]
        attempts = dict(
            db.session.query(LearningAssessmentAttempt.enrollment_id, func.count(LearningAssessmentAttempt.id))
            .filter(LearningAssessmentAttempt.enrollment_id.in_(ids)).group_by(LearningAssessmentAttempt.enrollment_id).all()
        ) if ids else {}
        certificates = dict(
            db.session.query(LearningCertificate.enrollment_id, LearningCertificate.certificate_number)
            .filter(LearningCertificate.enrollment_id.in_(ids), LearningCertificate.status == "active").all()
        ) if ids else {}
        items = [_dump_admin_enrollment(e, attempts, certificates) for e in result["items"]]
        # Pagination nested inside `data` (not the `meta=` kwarg) so the
        # frontend apiClient's response interceptor — which only reshapes
        # a bare-array `data` into {items, pagination} — leaves `counts`
        # intact alongside `items` (same convention as the Event
        # Registration admin list; see frontend/src/api/client.js).
        return success_response({"items": items, "counts": counts, "pagination": result["meta"]})


class AdminLearningReportResource(Resource):
    """GET /learning/admin/reports?days=30 — first-party aggregate learning
    statistics (app/services/learning_reports.py). learning.manage only."""

    def get(self):
        _require_manage()
        from app.services.learning_reports import learning_report

        raw = request.args.get("days", "30")
        if not raw.isdigit():
            raise ApiError("days must be a whole number.", 422, code="validation_error")
        return success_response(learning_report(int(raw)))



# --- Learning expansion Phase 4: protected learning materials ------------------------
# Files live in PROTECTED_MEDIA_ROOT (same pipeline as premium Resource
# files); see app/services/learning_materials.py for the access rule.


def _admin_program(program_id):
    program = db.session.get(LearningProgram, program_id)
    if program is None:
        raise ApiError("Learning program not found.", 404, code="not_found")
    return program


class AdminLearningMaterialListResource(Resource):
    def get(self, program_id):
        _require_manage()
        from app.models.learning_material import LearningMaterial
        from app.services.learning_materials import material_in_use

        program = _admin_program(program_id)
        items = LearningMaterial.query.filter_by(learning_program_id=program.id).order_by(LearningMaterial.created_at.desc()).all()
        return success_response([{**m.to_dict(), "lessons": [lesson.title for lesson in material_in_use(m)]} for m in items])


class AdminLearningMaterialUploadResource(Resource):
    """One fixed path (so a single Nginx exact-match location can raise its
    body limit, like /resources/uploads/protected); the program is a form
    field."""

    decorators = [limiter.limit("30 per minute")]

    def post(self):
        user = _require_manage()
        from app.services.learning_materials import save_material_upload

        try:
            program_id = int(request.form.get("programId") or 0)
        except ValueError:
            program_id = 0
        program = _admin_program(program_id)
        material = save_material_upload(program, request.files.get("file"), request.form.get("title"), user)
        log_action(user, "learning_material.upload", "learning_material", material.id, {"programId": program.id})
        db.session.commit()
        return success_response(material.to_dict(), status=201)


class AdminLearningMaterialDetailResource(Resource):
    def _get(self, program_id, material_id):
        from app.models.learning_material import LearningMaterial

        material = db.session.get(LearningMaterial, material_id)
        if material is None or material.learning_program_id != program_id:
            raise ApiError("Learning material not found.", 404, code="not_found")
        return material

    def patch(self, program_id, material_id):
        user = _require_manage()
        material = self._get(program_id, material_id)
        title = ((request.get_json(silent=True) or {}).get("title") or "").strip()
        if not title:
            raise ApiError("A title is required.", 422, code="validation_error")
        material.title = title[:200]
        log_action(user, "learning_material.rename", "learning_material", material.id, {})
        db.session.commit()
        return success_response(material.to_dict())

    def delete(self, program_id, material_id):
        user = _require_manage()
        from app.services.learning_materials import material_in_use, remove_material_file

        material = self._get(program_id, material_id)
        lessons = material_in_use(material)
        if lessons:
            raise ApiError("This material is still placed in: " + ", ".join(f'"{lesson.title}"' for lesson in lessons[:5])
                           + ". Remove it from those lessons first.", 409, code="in_use")
        path = material.protected_file_path
        db.session.delete(material)
        log_action(user, "learning_material.delete", "learning_material", material_id, {"programId": program_id})
        db.session.commit()
        remove_material_file(path)  # only after the row is gone, and only if unreferenced
        return success_response({"deleted": True})


class LearningMaterialAccessResource(Resource):
    """A 10-minute download link for one material placed in one lesson,
    issued only when the lesson's access rule passes for this viewer."""

    decorators = [limiter.limit("30 per minute")]

    def post(self, lesson_id, material_id):
        from app.models.learning_material import LearningMaterial
        from app.services.learning_materials import issue_material_token, viewer_may_download

        lesson = db.session.get(LearningLesson, lesson_id)
        material = db.session.get(LearningMaterial, material_id)
        viewer = _current_user_or_none()
        purpose = (request.get_json(silent=True) or {}).get("purpose") or "download"
        if purpose not in ("download", "stream"):
            raise ApiError("Unknown purpose.", 422, code="validation_error")
        allowed, reason = viewer_may_download(lesson, material, viewer, purpose)
        if not allowed:
            if reason == "not_found":
                raise ApiError("Learning material not found.", 404, code="not_found")
            if reason == "sign_in_required":
                raise ApiError("Sign in to download this material.", 401, code="sign_in_required")
            raise ApiError("Enroll in this course (or get access to it) to download this material.", 403, code=reason)
        from app.services.learning_materials import token_ttl_minutes

        raw = issue_material_token(material, lesson, viewer, purpose)
        db.session.commit()
        if purpose == "stream":
            body = {"streamUrl": f"/api/v1/learning/materials/stream/{raw}", "expiresInMinutes": token_ttl_minutes(purpose)}
        else:
            body = {"downloadUrl": f"/api/v1/learning/materials/download/{raw}", "expiresInMinutes": token_ttl_minutes(purpose)}
        payload, status = success_response(body)
        return payload, status, PRIVATE_NO_STORE


class LearningMaterialDownloadResource(Resource):
    decorators = [limiter.limit("60 per minute")]

    def get(self, token):
        from flask import send_file

        from app.services.learning_materials import resolve_material_download

        material, real_path = resolve_material_download(token)
        response = send_file(real_path, as_attachment=True, download_name=material.original_filename or f"material.{material.file_format.lower()}")
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


class LearningMaterialStreamResource(Resource):
    """Phase 5: inline playback of a protected audio file. send_file with
    conditional=True answers HTTP Range requests (206 Partial Content), so
    the browser can seek. Access is re-checked on every request; nothing is
    cached; the file is never served as a download here."""

    decorators = [limiter.limit("600 per minute")]

    def get(self, token):
        from flask import send_file

        from app.services.learning_materials import AUDIO_MIMETYPES, resolve_material_download

        material, real_path = resolve_material_download(token, purpose="stream")
        if not material.is_audio:
            raise ApiError("This download link is invalid or has expired.", 404, code="not_found")
        response = send_file(real_path, mimetype=AUDIO_MIMETYPES[material.file_format.lower()], conditional=True,
                             as_attachment=False, etag=False, max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Disposition"] = "inline"
        response.headers["Accept-Ranges"] = "bytes"
        return response


class AdminLearningAssessmentAttemptsResource(Resource):
    """Phase 6: graded attempts for a course (scores and outcomes only; the
    learners' answers are never stored). Flags attempts taken on an earlier
    version of the questions."""

    def get(self, program_id):
        _require_manage()
        from app.models.learning_enrollment import LearningAssessmentAttempt as A
        from app.services.learning_quizzes import program_assessments, version_hash

        program = _admin_program(program_id)
        titles, current = {}, {}
        for a in program_assessments(program):
            ident = (a.scope, a.lesson.id if a.scope == "lesson" else None, a.module.id if a.scope == "module" else None)
            titles[ident], current[ident] = a.title, version_hash(a.questions)
        rows = (db.session.query(A, User).join(LearningEnrollment, LearningEnrollment.id == A.enrollment_id)
                .join(User, User.id == LearningEnrollment.user_id).filter(A.learning_program_id == program.id)
                .order_by(A.submitted_at.desc(), A.id.desc()).limit(500).all())
        items = []
        for attempt, user in rows:
            ident = (attempt.scope, attempt.lesson_id if attempt.scope == "lesson" else None,
                     attempt.module_id if attempt.scope == "module" else None)
            items.append({
                "id": attempt.id, "learner": user.full_name,
                "email": user.email, "scope": attempt.scope, "title": titles.get(ident, "Removed assessment"),
                "score": attempt.score, "passed": attempt.passed, "passingScore": attempt.passing_score,
                "submittedAt": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
                "earlierVersion": bool(attempt.version_hash and ident in current and attempt.version_hash != current[ident]),
                "versionRecorded": attempt.version_hash is not None,
            })
        return success_response(items)


class AdminLearningSubmissionListResource(Resource):
    """Phase 7: submissions for a course (latest revision per learner and
    assignment by default; ?status= filters). Staff with learning.manage only."""

    def get(self, program_id):
        _require_manage()
        from app.models.learning_assignment import LearningAssignmentSubmission as Sub
        from app.services.learning_assignments import staff_payload

        program = _admin_program(program_id)
        query = Sub.query.filter(Sub.learning_program_id == program.id, Sub.status != "draft")
        status = request.args.get("status")
        if status in ("submitted", "passed", "needs_revision", "not_passed"):
            query = query.filter(Sub.status == status)
        rows = query.order_by(Sub.submitted_at.desc(), Sub.id.desc()).limit(500).all()
        latest = {}
        for row in rows:
            key = (row.enrollment_id, row.lesson_id, row.assignment_key)
            if key not in latest or row.revision > latest[key].revision:
                latest[key] = row
        items = sorted(latest.values(), key=lambda r: (r.status != "submitted", -(r.submitted_at.timestamp() if r.submitted_at else 0)))
        return success_response([staff_payload(r, include_body=False) for r in items])


class AdminLearningSubmissionResource(Resource):
    def _get(self, submission_id):
        from app.models.learning_assignment import LearningAssignmentSubmission as Sub

        row = db.session.get(Sub, submission_id)
        if row is None or row.status == "draft":  # drafts are never shown to staff
            raise ApiError("Submission not found.", 404, code="not_found")
        return row

    def get(self, submission_id):
        _require_manage()
        from app.services.learning_assignments import staff_payload

        payload, status = success_response(staff_payload(self._get(submission_id)))
        return payload, status, PRIVATE_NO_STORE


class AdminLearningSubmissionReviewResource(AdminLearningSubmissionResource):
    decorators = [limiter.limit("120 per hour")]

    def post(self, submission_id):
        user = _require_manage()
        from app.services.learning_assignments import review, staff_payload
        from app.services.learning_enrollments import _apply_completion, progress_summary

        row = self._get(submission_id)
        db.session.execute(text("SELECT id FROM learning_assignment_submissions WHERE id = :id FOR UPDATE"), {"id": row.id})
        data = request.get_json(silent=True) or {}
        review(row, data.get("decision"), data.get("feedback"), user)
        enrollment = row.enrollment
        if enrollment is not None and enrollment.status == "active":
            _apply_completion(enrollment, progress_summary(enrollment))  # a pass may complete the course
        log_action(user, "learning.assignment_review", "LearningAssignmentSubmission", row.id,
                   {"decision": row.status, "programId": row.learning_program_id})
        db.session.commit()
        return success_response(staff_payload(row))

# --- Hardening Batch C6: course JSON import / export ----------------------

def _import_document():
    import json as _json

    raw = request.get_data(cache=True) or b""
    from app.services.program_import import MAX_JSON_BYTES

    if len(raw) > MAX_JSON_BYTES + 10_000:
        raise ApiError(f"The file is larger than {MAX_JSON_BYTES // 1_000_000} MB, the import limit.", 413,
                       code="import_too_large")
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or "document" not in payload:
        raise ApiError('Send {"document": <course JSON>}.', 400, code="validation_error")
    document = payload["document"]
    if isinstance(document, str):  # pasted text: parse here so the error can say where
        try:
            document = _json.loads(document)
        except ValueError as exc:
            raise ApiError(f"This is not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno}).", 422,
                           code="invalid_json")
    return document


def _build_imported_program(normalized):
    """The real create + curriculum code (same schemas, sanitiser, limits and
    checks as the Studio's own saves). Flushes; the caller commits or rolls
    back. Always a draft; access, pricing and people stay at the defaults of
    a new course."""
    from app.services.program_import import to_input_payloads

    program_payload, curriculum_payload = to_input_payloads(normalized)
    data = LearningProgramInputSchema().load(program_payload)
    relations = _resolve_program_relations(data)
    program = LearningProgram()
    program.slug = generate_unique_slug(LearningProgram, data["title"])
    if program.slug in RESERVED_LEARNING_SLUGS:
        program.slug = generate_unique_slug(LearningProgram, f"{data['title']} course")
    _apply_program_fields(program, data, relations)
    program.status = "draft"
    db.session.add(program)
    db.session.flush()
    _apply_curriculum(program, LearningCurriculumInputSchema().load(curriculum_payload))
    db.session.flush()
    return program


def _validate_new_import(document):
    from marshmallow import ValidationError

    from app.services.program_import import summarize, validate_document

    result, normalized = validate_document(document)
    if not result.errors and normalized is not None:
        # Dry run of the real save, rolled back: "valid" means it will save.
        try:
            _build_imported_program(normalized)
        except ApiError as exc:
            result.error("Course", exc.message)
        except ValidationError as exc:
            result.error("Course", f"Not accepted by the course schema: {exc.messages}")
        finally:
            db.session.rollback()
    return result, normalized, summarize(normalized, result)


def _result_payload(result, summary, extra=None):
    return {"valid": not result.errors, "errors": result.errors[:200], "errorCount": len(result.errors),
            "notices": result.notices[:200], "summary": summary, **(extra or {})}


class AdminLearningImportValidateResource(Resource):
    """Validate + summary for a NEW draft course. Writes nothing."""

    def post(self):
        _require_manage()
        result, _normalized, summary = _validate_new_import(_import_document())
        return success_response(_result_payload(result, summary))


class AdminLearningImportResource(Resource):
    """Create a NEW draft course from validated JSON, in one transaction."""

    def post(self):
        user = _require_manage()
        document = _import_document()
        result, normalized, summary = _validate_new_import(document)
        if result.errors:
            raise ApiError(f"{len(result.errors)} problem(s) to fix before importing; nothing was created.", 422,
                           code="import_invalid", errors=_result_payload(result, summary))
        program = _build_imported_program(normalized)
        db.session.commit()
        log_action(user, "learning.import", "LearningProgram", program.id,
                   {"modules": summary["modules"], "lessons": summary["lessons"], "placeholders": summary["placeholders"]})
        return success_response({"program": program_schema.dump(program), **_result_payload(result, summary)}, status=201)


class AdminLearningProgramImportValidateResource(Resource):
    """Existing course: validate, diff and return the curriculum for the
    editor to apply to its UNSAVED draft. Writes nothing; the editor's normal
    Save (version check, learner-progress guard, one transaction) does."""

    def post(self, program_id):
        _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        from app.services.program_import import curriculum_diff, summarize, validate_document

        result, normalized = validate_document(_import_document(), program=program)
        db.session.rollback()
        summary = summarize(normalized, result)
        extra = {}
        if normalized is not None:
            result.notice("Course", "Only the curriculum (modules, lessons, module assessments) is applied to an existing "
                                    "course; course details and the final assessment are left as they are.")
            extra = {"diff": curriculum_diff(program, normalized), "modules": normalized["modules"]}
        return success_response(_result_payload(result, summary, extra))


class AdminLearningProgramDuplicateResource(Resource):
    """Hardening C7: a new DRAFT copy of a course's content, built by the
    same export -> validate -> create path as an import (one transaction).

    Copied: course text, curriculum, lesson blocks, module and final
    assessments (questions with answers), topics, instructors, provider
    organisation and cover image (content references).
    Never copied: learners (enrolments, progress, attempts, submissions,
    certificates), purchases, product and prices, access type and checkout,
    Circle and lifetime settings, certificate settings, completion rules,
    linked events, featured, SEO and slug, and protected files: file blocks
    arrive as placeholders that block publishing until the files are
    uploaded to the copy."""

    def post(self, program_id):
        user = _require_manage()
        source = LearningProgram.query.get(program_id)
        if source is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        from app.services.program_import import export_program, summarize, validate_document

        document = export_program(source, include_answers=True)
        title = f"{source.title} (copy)"
        document["program"]["title"] = title if len(title) <= 200 else f"{source.title[:193]} (copy)"
        result, normalized = validate_document(document)
        if result.errors:
            raise ApiError("This course cannot be copied as it is: " + result.errors[0]["path"] + ": "
                           + result.errors[0]["message"], 422, code="duplicate_invalid",
                           errors=_result_payload(result, summarize(normalized, result)))
        program = _build_imported_program(normalized)
        program.primary_instructor_id = source.primary_instructor_id
        program.co_instructors = list(source.co_instructors)
        program.provider_organization_id = source.provider_organization_id
        program.hero_media_id = source.hero_media_id
        db.session.commit()
        summary = summarize(normalized, result)
        log_action(user, "learning.duplicate", "LearningProgram", program.id,
                   {"from": source.id, "lessons": summary["lessons"], "placeholders": summary["placeholders"]})
        return success_response({"program": program_schema.dump(program), "summary": summary}, status=201)


class AdminLearningProgramExportResource(Resource):
    """Course content as wsf-program JSON. No learner data, prices, access
    settings, file paths or tokens. ?answers=1 adds correct answers and
    explanations (learning.manage only, audited)."""

    def get(self, program_id):
        user = _require_manage()
        program = LearningProgram.query.get(program_id)
        if program is None:
            raise ApiError("Learning program not found.", 404, code="not_found")
        from app.services.program_import import export_program

        include_answers = request.args.get("answers") in ("1", "true")
        log_action(user, "learning.export", "LearningProgram", program.id, {"includesAnswers": include_answers})
        return success_response(export_program(program, include_answers=include_answers))


api.add_resource(LearningProgramPublicListResource, "")
api.add_resource(AdminLearningReportResource, "/admin/reports")
api.add_resource(LearningFacetsResource, "/meta/facets")
api.add_resource(LearningKnowledgeCheckResource, "/lessons/<int:lesson_id>/knowledge-check")
api.add_resource(LearningProgramPublicDetailResource, "/<string:slug>")
api.add_resource(AdminLearningProgramListResource, "/admin/programs")
api.add_resource(AdminLearningImportValidateResource, "/admin/programs/import/validate")
api.add_resource(AdminLearningImportResource, "/admin/programs/import")
api.add_resource(AdminLearningProgramImportValidateResource, "/admin/programs/<int:program_id>/import/validate")
api.add_resource(AdminLearningProgramExportResource, "/admin/programs/<int:program_id>/export")
api.add_resource(AdminLearningProgramDuplicateResource, "/admin/programs/<int:program_id>/duplicate")
api.add_resource(AdminLearningProgramDetailResource, "/admin/programs/<int:program_id>")
api.add_resource(AdminLearningCurriculumResource, "/admin/programs/<int:program_id>/curriculum")
api.add_resource(LearningEnrollmentAdminListResource, "/admin/programs/<int:program_id>/enrollments")
api.add_resource(AdminLearningMaterialListResource, "/admin/programs/<int:program_id>/materials")
api.add_resource(AdminLearningMaterialUploadResource, "/admin/materials/upload")
api.add_resource(AdminLearningMaterialDetailResource, "/admin/programs/<int:program_id>/materials/<int:material_id>")
api.add_resource(LearningMaterialAccessResource, "/lessons/<int:lesson_id>/materials/<int:material_id>/access")
api.add_resource(LearningMaterialDownloadResource, "/materials/download/<string:token>")
api.add_resource(LearningMaterialStreamResource, "/materials/stream/<string:token>")
api.add_resource(AdminLearningAssessmentAttemptsResource, "/admin/programs/<int:program_id>/assessment-attempts")
api.add_resource(AdminLearningSubmissionListResource, "/admin/programs/<int:program_id>/submissions")
api.add_resource(AdminLearningSubmissionResource, "/admin/submissions/<int:submission_id>")
api.add_resource(AdminLearningSubmissionReviewResource, "/admin/submissions/<int:submission_id>/review")
