from marshmallow import fields, validate

from app.extensions import ma
from app.models.learning import (
    SELECTABLE_PRIMARY_FORMATS,
    ACCESS_TYPES,
    AUDIENCE_TYPES,
    DELIVERY_MODES,
    DIFFICULTY_LEVELS,
    DURATION_UNITS,
    LEARNING_PROGRAM_TYPES,
    LEARNING_STATUSES,
    LESSON_TYPES,
    LIFETIME_ACCESS_OPTIONS,
    VIDEO_LESSON_TYPES,
    LearningLesson,
    LearningModule,
    LearningProgram,
)
from app.schemas.commerce import ProductSchema
from app.schemas.media import MediaSchema
from app.schemas.people import AuthorSchema, OrganizationSchema
from app.services.video_embed import VIDEO_PROVIDERS, video_embed_url

# A lesson's Article/Resource reference is only ever shown to a public
# reader when that Article/Resource is itself currently eligible for
# public view — a lesson pointing at a draft/unpublished Article must
# never leak its existence (title, slug) to an anonymous reader (spec
# section 68/46: "do not index unpublished lessons ... private data").
_LESSON_ARTICLE_ONLY = ("id", "slug", "title")
_LESSON_RESOURCE_ONLY = ("id", "slug", "name")


def _include_answers(schema):
    return bool((schema.context or {}).get("include_answers"))


class LearningLessonSchema(ma.SQLAlchemyAutoSchema):
    # Knowledge-check answers are stripped from lesson content for every
    # learner/public payload; only the Studio editor (context
    # include_answers=True) receives them. See content_blocks.public_lesson_content.
    content = fields.Method("get_content")
    article = fields.Method("get_article")
    resource = fields.Method("get_resource")
    thumbnail = fields.Nested(MediaSchema, dump_only=True)
    # Derived server-side from the stored watch URL for the allowlisted
    # providers only (app/services/video_embed.py); never stored or edited.
    embed_url = fields.Method("get_embed_url")

    class Meta:
        model = LearningLesson
        load_instance = False
        exclude = ("module_id", "thumbnail_media_id")

    def get_content(self, obj):
        from app.services.content_blocks import places_material, public_lesson_content, with_material_details, with_video_embeds

        content = obj.content or []
        content = with_video_embeds(content if _include_answers(self) else public_lesson_content(content))
        if not any(places_material(b) for b in content):
            return content
        program_id = obj.module.learning_program_id if obj.module is not None else None
        return with_material_details(content, program_id) if program_id else content

    def get_embed_url(self, obj):
        if obj.lesson_type not in VIDEO_LESSON_TYPES or not obj.external_url:
            return None
        return video_embed_url(obj.external_url, obj.video_provider)

    def get_article(self, obj):
        if obj.article is None or obj.article.status != "published":
            return None
        return {k: getattr(obj.article, k) for k in _LESSON_ARTICLE_ONLY}

    def get_resource(self, obj):
        if obj.resource is None or obj.resource.status != "published":
            return None
        return {k: getattr(obj.resource, k) for k in _LESSON_RESOURCE_ONLY}


class LearningModuleSchema(ma.SQLAlchemyAutoSchema):
    lessons = fields.Nested(LearningLessonSchema, many=True, dump_only=True)
    # Phase 6: the full definition (questions with answers) only for the
    # Studio editor; everyone else gets rules and counts, never questions.
    assessment = fields.Method("get_assessment")

    class Meta:
        model = LearningModule
        load_instance = False
        exclude = ("learning_program_id",)

    def get_assessment(self, obj):
        from app.services.learning_quizzes import assessment_public_summary

        if not isinstance(obj.assessment, dict) or not obj.assessment.get("questions"):
            return obj.assessment if _include_answers(self) and isinstance(obj.assessment, dict) else None
        return obj.assessment if _include_answers(self) else assessment_public_summary(obj.assessment)


class LearningLessonOutlineSchema(ma.Schema):
    """SAFE curriculum-outline shape — deliberately excludes `content`,
    `external_url`, and the article/resource target details (spec
    section C). Used for circle_only/external/product public detail;
    `free` programs keep the full LearningLessonSchema above since
    `free` explicitly means publicly accessible with no login required.
    """

    id = fields.Integer(dump_only=True)
    title = fields.String(dump_only=True)
    lesson_type = fields.String(dump_only=True, data_key="lessonType")
    summary = fields.String(dump_only=True)
    duration_minutes = fields.Integer(dump_only=True, data_key="durationMinutes")
    sort_order = fields.Integer(dump_only=True, data_key="sortOrder")
    # Safe, non-protected video facts only (never the URL/transcript).
    video_provider = fields.String(dump_only=True, data_key="videoProvider")
    has_transcript = fields.Method("get_has_transcript", data_key="hasTranscript")
    is_preview = fields.Boolean(dump_only=True, data_key="isPreview")
    content_available = fields.Constant(False, dump_only=True, data_key="contentAvailable")

    def get_has_transcript(self, obj):
        return bool(obj.transcript)


class LearningModuleOutlineSchema(ma.Schema):
    id = fields.Integer(dump_only=True)
    title = fields.String(dump_only=True)
    description = fields.String(dump_only=True)
    sort_order = fields.Integer(dump_only=True, data_key="sortOrder")
    lessons = fields.Nested(LearningLessonOutlineSchema, many=True, dump_only=True)


_INSTRUCTOR_ONLY = ("id", "slug", "name", "role", "photo")


class LearningProgramSchema(ma.SQLAlchemyAutoSchema):
    """Full program shape — used for the admin detail view and (via
    public_learning_program_schema below, which excludes nothing extra
    since this model carries no internal-only fields) the public detail
    page. Modules/lessons are never independently filtered by status —
    visibility is entirely the parent Program's (see LearningModule's own
    docstring) — so once a Program is eligible for public view, its whole
    curriculum comes along with it, only with any draft-Article/Resource
    lesson references nulled out by LearningLessonSchema above.
    """

    hero_media = fields.Nested(MediaSchema, dump_only=True)
    primary_instructor_id = fields.Integer(dump_only=True)
    primary_instructor = fields.Nested(AuthorSchema, dump_only=True, only=_INSTRUCTOR_ONLY)
    co_instructors = fields.Nested(AuthorSchema, many=True, dump_only=True, only=_INSTRUCTOR_ONLY)
    provider_organization_id = fields.Integer(dump_only=True)
    provider_organization = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    product_id = fields.Integer(dump_only=True)
    # Product stays the sole source of truth for price/currency — only a
    # minimal shape is surfaced here (spec: "do not duplicate pricing").
    product = fields.Nested(ProductSchema, dump_only=True, only=("id", "slug", "name", "price", "sale_price", "currency", "status", "is_available"))
    topics = fields.Method("get_topics")
    modules = fields.Nested(LearningModuleSchema, many=True, dump_only=True)
    related_articles = fields.Method("get_related_articles")
    related_resources = fields.Method("get_related_resources")
    events = fields.Method("get_events")
    # WSF Career Hub display metadata (never an access decision): format
    # label, the estimate derived from duration/delivery mode, and whether
    # WSF Circle includes this program (mirrors can_access_program_content).
    career_format = fields.Method("get_career_format", data_key="format")
    estimated_time = fields.Method("get_estimated_time", data_key="estimatedTime")
    circle_inclusion = fields.Method("get_circle_inclusion", data_key="circleInclusion")
    # Derived curriculum facts (module/lesson counts, total minutes,
    # Text-based/Mixed/Video-led) — see app/services/learning_catalog.py.
    # List endpoints pass precomputed `catalog_stats` in context (one
    # grouped query); a detail dump derives from the loaded modules.
    stats = fields.Method("get_stats")
    # Full questions (with answers) only for the Studio editor; everyone
    # else gets the public summary below.
    final_assessment = fields.Method("get_final_assessment")
    final_assessment_settings = fields.Method("get_final_assessment_settings")
    final_assessment_summary = fields.Method("get_final_assessment_summary", data_key="finalAssessment")
    lifetime_included = fields.Method("get_lifetime_included", data_key="lifetimeIncluded")
    # Platform hardening Batch B4: Studio's version token for the whole
    # curriculum (admin payloads only; see services/curriculum_version.py).
    curriculum_version = fields.Method("get_curriculum_version", data_key="curriculumVersion")

    class Meta:
        model = LearningProgram
        load_instance = False

    def get_stats(self, obj):
        from app.services.learning_catalog import EMPTY_STATS, program_stats

        prefetched = (self.context or {}).get("catalog_stats")
        if prefetched is not None:
            return prefetched.get(obj.id, EMPTY_STATS)
        return program_stats(obj)

    def get_curriculum_version(self, obj):
        if not _include_answers(self):
            return None
        from app.services.curriculum_version import curriculum_version

        return curriculum_version(obj)

    def get_final_assessment(self, obj):
        return obj.final_assessment or [] if _include_answers(self) else None

    def get_final_assessment_settings(self, obj):
        from app.services.learning_quizzes import final_settings

        return final_settings(obj) if _include_answers(self) else None

    def get_final_assessment_summary(self, obj):
        from app.services.learning_assessments import assessment_summary

        return assessment_summary(obj)

    def get_lifetime_included(self, obj):
        from app.services.learning_access import is_lifetime_eligible_program

        return is_lifetime_eligible_program(obj)

    def get_career_format(self, obj):
        from app.services.career_hub import program_format

        return program_format(obj)

    def get_estimated_time(self, obj):
        from app.services.career_hub import program_estimated_time

        return program_estimated_time(obj)

    def get_circle_inclusion(self, obj):
        from app.services.career_hub import CIRCLE_INCLUSION_LABELS
        from app.services.learning_access import program_circle_inclusion

        inclusion = program_circle_inclusion(obj)
        return {**inclusion, "label": CIRCLE_INCLUSION_LABELS.get(inclusion["scope"])}

    def get_topics(self, obj):
        return [{"slug": t.slug, "name": t.name} for t in obj.topics]

    def get_related_articles(self, obj):
        # Ordered, and only ever an Article an editor explicitly linked —
        # never auto-related — filtered to published (spec: no draft leak).
        return [
            {"id": link.article.id, "slug": link.article.slug, "title": link.article.title}
            for link in obj.related_article_links
            if link.article is not None and link.article.status == "published"
        ]

    def get_related_resources(self, obj):
        return [
            {"id": r.id, "slug": r.slug, "name": r.name}
            for r in obj.related_resources
            if r.status == "published"
        ]

    def get_events(self, obj):
        from app.schemas.opportunity import EventSchema

        # Only Events that are themselves publicly eligible are ever
        # surfaced (spec section 41/88) — mirrors api/v1/events.py's own
        # public-visibility rule exactly.
        eligible = EventSchema(only=("id", "slug", "title", "date", "end_date", "location", "format", "status", "registration_url", "ticket_price", "currency"))
        return [
            eligible.dump(link.event)
            for link in obj.event_links
            if link.event is not None and link.event.status in ("published", "cancelled", "postponed")
        ]


class LearningProgramOutlineSchema(LearningProgramSchema):
    """Identical to LearningProgramSchema except `modules` is the SAFE
    OUTLINE shape (spec section C) — used for circle_only/external/
    product public detail, where protected lesson content/external_url/
    article+resource target details must never be publicly exposed.
    Everything else about the program (title, overview, instructor,
    product/external_url CTA, etc.) stays identical to the full schema,
    since only the curriculum itself is restricted.
    """

    modules = fields.Nested(LearningModuleOutlineSchema, many=True, dump_only=True)


def public_learning_program_schema(program=None, many=False):
    """Public detail — a PUBLIC course (free, registration not required)
    keeps the full curriculum; every other course (free with registration,
    circle_only, external, product) gets the safe outline instead (see
    LearningProgramOutlineSchema). Free-preview lessons are added back in
    full by build_public_program_payload().
    `program=None`/`many=True` (list contexts) default to the full shape
    since callers that need outline-only behavior always pass a single
    program instance.
    """
    from app.services.learning_access import lessons_are_public

    if many or program is None or lessons_are_public(program):
        return LearningProgramSchema(many=many)
    return LearningProgramOutlineSchema(many=many)


def learning_program_summary_schema(many=False):
    """Lightweight shape for the public Learning index — a card, never
    full curriculum (spec section 76).
    """
    return LearningProgramSchema(
        many=many,
        exclude=("overview", "learning_outcomes", "prerequisites", "modules", "related_articles", "related_resources", "seo"),
    )


def summary_schema_for(programs):
    """A summary schema whose derived `stats` for these programs come from
    ONE grouped query (app/services/learning_catalog.catalog_stats) instead
    of loading every program's modules/lessons — use it for any list."""
    from app.services.learning_catalog import catalog_stats

    schema = learning_program_summary_schema()
    schema.context = {"catalog_stats": catalog_stats([p.id for p in programs])}
    return schema


def admin_learning_program_summary_schema(many=False):
    """Row shape for the admin Learning list (spec section 50) — no full
    curriculum/overview, but includes status (never shown publicly).
    """
    return LearningProgramSchema(
        many=many,
        exclude=("overview", "learning_outcomes", "prerequisites", "modules", "related_articles", "related_resources", "events"),
    )


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------


class LearningProgramInputSchema(ma.Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    subtitle = fields.String(required=False, allow_none=True, validate=validate.Length(max=300))
    short_description = fields.String(required=False, allow_none=True, data_key="shortDescription")

    program_type = fields.String(required=False, load_default="course", data_key="programType", validate=validate.OneOf(LEARNING_PROGRAM_TYPES))
    difficulty_level = fields.String(required=False, allow_none=True, data_key="difficultyLevel", validate=validate.OneOf(DIFFICULTY_LEVELS))
    audience = fields.List(fields.String(validate=validate.OneOf(AUDIENCE_TYPES)), required=False, load_default=list)
    topic_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="topicSlugs")

    overview = fields.List(fields.Dict(), required=False, load_default=list)
    learning_outcomes = fields.List(fields.String(validate=validate.Length(max=300)), required=False, load_default=list, data_key="learningOutcomes", validate=validate.Length(max=12))
    skills = fields.List(fields.String(validate=validate.Length(max=60)), required=False, load_default=list, validate=validate.Length(max=12))
    lifetime_access = fields.String(required=False, load_default="default", data_key="lifetimeAccess", validate=validate.OneOf(LIFETIME_ACCESS_OPTIONS))
    # Final assessment and cover: an OMITTED key keeps what is stored (a
    # save never clears data it didn't send). `finalAssessment: []` or null
    # removes every question; `heroMediaId: null` removes the cover.
    final_assessment = fields.List(fields.Dict(), required=False, allow_none=True, data_key="finalAssessment")
    final_assessment_required = fields.Boolean(required=False, data_key="finalAssessmentRequired")
    final_assessment_passing_score = fields.Integer(required=False, data_key="finalAssessmentPassingScore", validate=validate.Range(min=1, max=100))
    # Phase 6: attempts, policy, shuffling, time limit, feedback (omitted = keep).
    final_assessment_settings = fields.Dict(required=False, allow_none=True, data_key="finalAssessmentSettings")
    # Phase 7: completion requirements (omitted = keep; null = original rule),
    # who they apply to, and optional sequential unlocking.
    completion_rules = fields.Dict(required=False, allow_none=True, data_key="completionRules")
    completion_rules_apply_to = fields.String(required=False, data_key="completionRulesApplyTo",
                                              validate=validate.OneOf(("new_learners", "unfinished_learners")))
    sequential_unlock = fields.String(required=False, data_key="sequentialUnlock", validate=validate.OneOf(("off", "lessons", "modules")))
    prerequisites = fields.List(fields.String(), required=False, load_default=list)
    duration_value = fields.Integer(required=False, allow_none=True, data_key="durationValue", validate=validate.Range(min=1))
    duration_unit = fields.String(required=False, allow_none=True, data_key="durationUnit", validate=validate.OneOf(DURATION_UNITS))

    hero_media_id = fields.Integer(required=False, allow_none=True, data_key="heroMediaId")

    primary_instructor_slug = fields.String(required=False, allow_none=True, data_key="primaryInstructorSlug")
    co_instructor_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="coInstructorSlugs")
    provider_organization_slug = fields.String(required=False, allow_none=True, data_key="providerOrganizationSlug")

    delivery_mode = fields.String(required=False, load_default="self_paced", data_key="deliveryMode", validate=validate.OneOf(DELIVERY_MODES))
    # Omitted = keep; null = automatic (derived). "audio" is not accepted yet.
    primary_format = fields.String(required=False, allow_none=True, data_key="primaryFormat",
                                   validate=validate.OneOf(SELECTABLE_PRIMARY_FORMATS))
    event_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="eventSlugs")

    access_type = fields.String(required=False, load_default="free", data_key="accessType", validate=validate.OneOf(ACCESS_TYPES))
    # Free courses: omitted = keep (new courses default to True).
    registration_required = fields.Boolean(required=False, data_key="registrationRequired")
    # Standalone course checkout: "account" | "purchase_first" (validated
    # against eligibility in app/api/v1/learning.py). Omitted = keep.
    checkout_mode = fields.String(required=False, data_key="checkoutMode",
                                  validate=validate.OneOf(("account", "purchase_first")))
    product_slug = fields.String(required=False, allow_none=True, data_key="productSlug")
    external_url = fields.String(required=False, allow_none=True, data_key="externalUrl")

    # Certificate of completion (explicit opt-in). No load_default: omitted
    # -> stored settings untouched, so older clients never switch it off.
    certificate_enabled = fields.Boolean(required=False, data_key="certificateEnabled")
    certificate_title = fields.String(required=False, allow_none=True, data_key="certificateTitle", validate=validate.Length(max=120))
    certificate_signatory_name = fields.String(required=False, allow_none=True, data_key="certificateSignatoryName", validate=validate.Length(max=120))
    certificate_signatory_title = fields.String(required=False, allow_none=True, data_key="certificateSignatoryTitle", validate=validate.Length(max=120))

    related_article_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="relatedArticleSlugs")
    related_resource_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="relatedResourceSlugs")

    featured = fields.Boolean(required=False, load_default=False)
    status = fields.String(required=False, load_default="draft", validate=validate.OneOf(LEARNING_STATUSES))
    seo = fields.Dict(required=False, allow_none=True)

    # Publish-time requirements (title/slug/instructor/at least one module)
    # are enforced in the route layer, same pattern as every other content
    # type's `_validate_for_publish` — a draft may stay incomplete.


class LearningLessonInputSchema(ma.Schema):
    id = fields.Integer(required=False, allow_none=True)  # present when updating an existing lesson
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    lesson_type = fields.String(required=False, load_default="text", data_key="lessonType", validate=validate.OneOf(LESSON_TYPES))
    summary = fields.String(required=False, allow_none=True)
    content = fields.List(fields.Dict(), required=False, allow_none=True)  # omitted = keep (existing lesson)
    article_slug = fields.String(required=False, allow_none=True, data_key="articleSlug")
    resource_slug = fields.String(required=False, allow_none=True, data_key="resourceSlug")
    external_url = fields.String(required=False, allow_none=True, data_key="externalUrl")
    duration_minutes = fields.Integer(required=False, allow_none=True, data_key="durationMinutes", validate=validate.Range(min=0))
    video_provider = fields.String(required=False, allow_none=True, data_key="videoProvider", validate=validate.OneOf(VIDEO_PROVIDERS))
    transcript = fields.String(required=False, allow_none=True, validate=validate.Length(max=100_000))
    captions_url = fields.String(required=False, allow_none=True, data_key="captionsUrl", validate=validate.Length(max=500))
    thumbnail_media_id = fields.Integer(required=False, allow_none=True, data_key="thumbnailMediaId")
    is_preview = fields.Boolean(required=False, data_key="isPreview")  # omitted = keep


class LearningModuleInputSchema(ma.Schema):
    id = fields.Integer(required=False, allow_none=True)  # present when updating an existing module
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    description = fields.String(required=False, allow_none=True)
    lessons = fields.List(fields.Nested(LearningLessonInputSchema), required=False, load_default=list)
    # Phase 6: module assessment (omitted = keep; null = remove).
    assessment = fields.Dict(required=False, allow_none=True)


class LearningCurriculumInputSchema(ma.Schema):
    """The whole modules+lessons tree, replaced atomically in one request
    (spec section 70: "a validation failure should not leave half the
    curriculum saved"). Ordering is implicit in list order.
    """

    modules = fields.List(fields.Nested(LearningModuleInputSchema), required=True)
    # Removing lessons that learners have progress on needs explicit
    # confirmation (the progress rows are deleted with the lesson).
    confirm_removal = fields.Boolean(required=False, load_default=False, data_key="confirmRemoval")
