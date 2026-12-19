from marshmallow import ValidationError, fields, post_dump, post_load, validate

from app.extensions import db, ma
from app.models.article import (
    AI_INVOLVEMENT_VALUES,
    ARTICLE_STATUSES,
    COMMENTS_CLOSE_AFTER_MAX_DAYS,
    COMMENTS_MODES,
    Article,
)
from app.models.media import Media
from app.schemas.commerce import SponsorSchema
from app.schemas.media import MediaSchema
from app.schemas.people import AuthorSchema, OrganizationSchema, PersonSchema
from app.schemas.sources import MAX_SOURCES, SourceSchema, sources_validator
from app.schemas.taxonomy import CategorySchema, SeriesSchema, TagSchema, TopicSchema
from app.schemas.user import UserSchema

_STAFF_ONLY = UserSchema(only=("id", "full_name", "email"))

# Workflow/approval metadata is internal-only — never part of any public
# Article payload (list, detail, or related-article nesting). See
# app/services/articles_workflow.py for the transition rules that produce
# these fields. approved_by_user_id itself isn't listed here — like other
# FK columns backing a declared relationship (see PersonSchema's own note
# on organization_id), marshmallow-sqlalchemy's auto schema never
# generates it as a separate field once approved_by is declared below.
_WORKFLOW_FIELDS = ("scheduled_at", "approved_at", "approved_by")


class ArticleRelatedSchema(ma.Schema):
    """A minimal shape for articles nested inside another article's payload
    (related reading, "up next") — avoids re-dumping full content blocks.
    """

    id = fields.Integer()
    slug = fields.String()
    title = fields.String()
    excerpt = fields.String()
    hero_media = fields.Nested(MediaSchema, dump_only=True)
    publish_date = fields.DateTime()
    reading_time = fields.Integer()


class ArticleSchema(ma.SQLAlchemyAutoSchema):
    hero_media = fields.Nested(MediaSchema, dump_only=True)
    author = fields.Nested(AuthorSchema, dump_only=True)
    co_authors = fields.Nested(AuthorSchema, many=True, dump_only=True)
    category = fields.Nested(CategorySchema, dump_only=True)
    series = fields.Nested(SeriesSchema, dump_only=True, exclude=("article_count",))
    topics = fields.Nested(TopicSchema, many=True, dump_only=True, exclude=("article_count",))
    tags = fields.Nested(TagSchema, many=True, dump_only=True)
    related_people = fields.Nested(PersonSchema, many=True, dump_only=True)
    related_organizations = fields.Nested(OrganizationSchema, many=True, dump_only=True)
    related_articles = fields.Nested(ArticleRelatedSchema, many=True, dump_only=True)
    # marshmallow-sqlalchemy's auto schema omits FK columns that back a
    # declared relationship — declared explicitly so the CMS editor can
    # pre-select the linked Sponsor. Restricted to non-commercial fields
    # even here, since this same schema (minus ai_editorial_notes) is what
    # public readers see — see public_article_schema() below.
    sponsor_id = fields.Integer(dump_only=True)
    sponsor_record = fields.Nested(
        SponsorSchema, dump_only=True, data_key="sponsorRecord",
        only=("id", "campaign_name", "resolved_public_name", "logo", "disclosure_label", "organization"),
    )
    # Editorial workflow metadata — staff-only (excluded from
    # public_article_schema()/article_summary_schema() below), but useful
    # on the authenticated editor-detail view and the admin list/calendar.
    approved_by = fields.Nested(_STAFF_ONLY, dump_only=True)
    # `seo` is a free-form JSON column (see Article.seo's own comment:
    # {title, description, ogImageMediaId, canonical, robots}) — unlike
    # hero_media_id above, ogImageMediaId has no FK/relationship for
    # marshmallow-sqlalchemy to auto-resolve, so the auto-generated field
    # would just dump the bare stored dict (ogImageMediaId as an integer,
    # never a usable image URL). Declared explicitly to override that
    # auto field and inject the resolved image alongside it.
    seo = fields.Method("get_seo", dump_only=True)
    # Editorial provenance (app/services/article_experts.py). The editor
    # view gets the stored references; PublicArticleSchema overrides this
    # with public profiles only.
    experts = fields.Method("get_experts", dump_only=True)

    class Meta:
        model = Article
        load_instance = False

    def get_experts(self, obj):
        from app.services.article_experts import admin_experts

        return admin_experts(obj)

    def get_seo(self, obj):
        seo = dict(obj.seo or {})
        media_id = seo.get("ogImageMediaId")
        if media_id:
            media = db.session.get(Media, media_id)
            if media:
                seo["ogImage"] = media.public_url
                if media.alt_text:
                    seo["ogImageAlt"] = media.alt_text
        return seo


# ai_editorial_notes is an internal CMS-only field (an editor's private notes
# on how AI was used) — it must never reach an anonymous/public reader. The
# other AI fields (ai_involvement, human_reviewed, ai_disclosure_required,
# ai_disclosure_text) are fine either way: ai_disclosure_text is the field
# meant to be shown publicly when ai_disclosure_required is true (see
# ArticlePage's disclosure notice), and the rest are exposed as transparent
# provenance metadata, not a secret. Views pick this schema whenever the
# requester is not an editor with permission to edit the article — see
# ArticleDetailResource.get() in api/v1/articles.py.
class PublicArticleSchema(ArticleSchema):
    """ArticleSchema for anonymous/public payloads (the public Article API,
    the hard-load Article bootstrap, public lists, Saved Items): linked
    Category/Series/Topics/Tags/related People/related Organizations/
    related Articles are kept only when each is itself public (see
    app/services/public_visibility.py). The staff editor keeps using the
    plain ArticleSchema, so draft relationships stay editable.
    """

    def get_experts(self, obj):
        from app.services.article_experts import public_experts

        return public_experts(obj)

    @post_dump(pass_original=True)
    def _drop_nonpublic_relations(self, data, original, **kwargs):
        from app.services.public_visibility import filter_dumped, public_article_dump, public_sponsor_disclosure

        public_article_dump(data, original)
        # An editor's advertising choice is Studio-only (AdSense Phase 3).
        data.pop("ads_excluded", None)
        # An "Updated" date the page would not show (future, or not after
        # publication: an old/bad stored value) is never presented. Same
        # shared rule as the server first paint and ArticlePage.jsx.
        if "editorial_updated_at" in data:
            from app.services.article_experts import is_displayable_update

            if data["editorial_updated_at"] and not is_displayable_update(original.editorial_updated_at,
                                                                          original.publish_date):
                data["editorial_updated_at"] = None
        # A linked Sponsor campaign is a public relationship too: only an
        # eligible campaign, in a minimal disclosure shape, and never the
        # internal Sponsor id. The freeform `sponsor` disclosure stored on
        # the Article itself is editorial content and stays.
        data.pop("sponsor_id", None)
        if "sponsorRecord" in data:
            data["sponsorRecord"] = public_sponsor_disclosure(original.sponsor_record)
        if isinstance(data.get("related_articles"), list):
            data["related_articles"] = filter_dumped(
                data["related_articles"], original.related_articles, lambda a: a is not None and a.status == "published"
            )
        return data


def public_article_schema(many=False):
    return PublicArticleSchema(many=many, exclude=("ai_editorial_notes",) + _WORKFLOW_FIELDS)


def article_summary_schema(many=False):
    """A lighter shape for PUBLIC list endpoints — no content blocks, no
    full nested relations, just enough for an ArticleCard, and no
    workflow/approval metadata (see admin_article_summary_schema() below
    for the staff-only equivalent used by the admin list and calendar).
    Same public relation filtering as public_article_schema().
    """
    return PublicArticleSchema(
        many=many,
        exclude=(
            "content",
            "sources",
            "related_people",
            "related_organizations",
            "related_articles",
            "co_authors",
            "ai_editorial_notes",
            "experts",
        )
        + _WORKFLOW_FIELDS,
    )


def admin_article_summary_schema(many=False):
    """Same lightweight row shape as article_summary_schema(), but for the
    admin article list / editorial calendar — includes scheduled_at/
    approved_at/approved_by so those views can show real workflow state
    without an extra per-row fetch. Never used for a public response.
    """
    return ArticleSchema(
        many=many,
        exclude=(
            "content",
            "sources",
            "related_people",
            "related_organizations",
            "related_articles",
            "co_authors",
            "ai_editorial_notes",
            "experts",
        ),
    )


# The source shape/validation lives in schemas/sources.py (shared with
# Person/Author sources since GEO Phase 4A); these names are kept so every
# existing import and message stays exactly as it was.
MAX_ARTICLE_SOURCES = MAX_SOURCES
ArticleSourceSchema = SourceSchema
_validate_sources = sources_validator("An article")


class SlugField(fields.String):
    """A relation slug: a non-empty string. A stale editor sending an object
    or id gets a specific message naming the field, not a generic failure."""

    default_error_messages = {"invalid": "Each entry must be a slug (text), not an object or number."}

    def _deserialize(self, value, attr, data, **kwargs):
        if not isinstance(value, str):
            raise self.make_error("invalid")
        value = value.strip()
        if not value:
            raise ValidationError("Empty entries aren't allowed.")
        return value


def _slug_list(data_key):
    return fields.List(SlugField(), required=False, load_default=list, data_key=data_key)


class ArticleInputSchema(ma.Schema):
    """Validates the create/update payload. Relations are addressed by
    slug (matching the shape the frontend mock layer already uses in
    frontend/src/mock/articles.js) and resolved to FK ids in the view —
    keeping "does this slug exist" validation out of the schema layer.
    """

    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    title = fields.String(required=True, validate=validate.Length(min=1, max=300))
    subtitle = fields.String(required=False, allow_none=True)
    excerpt = fields.String(required=False, allow_none=True)

    hero_media_id = fields.Integer(required=False, allow_none=True, data_key="heroMediaId")
    # Same limits as the columns (app/models/article.py): over-long input is
    # a 422 field error, never a database error or a silent truncation.
    hero_image_caption = fields.String(required=False, allow_none=True, data_key="heroImageCaption",
                                       validate=validate.Length(max=500, error="Caption: at most {max} characters."))
    hero_image_credit = fields.String(required=False, allow_none=True, data_key="heroImageCredit",
                                      validate=validate.Length(max=2000, error="Image credit: at most {max} characters."))

    author_slug = fields.String(required=True, data_key="authorSlug")
    co_author_slugs = _slug_list("coAuthorSlugs")

    publish_date = fields.DateTime(required=False, allow_none=True, data_key="publishDate")
    reading_time = fields.Integer(required=False, allow_none=True, data_key="readingTime")

    category_slug = fields.String(required=False, allow_none=True, data_key="categorySlug")
    series_slug = fields.String(required=False, allow_none=True, data_key="seriesSlug")
    topic_slugs = _slug_list("topicSlugs")
    tag_slugs = _slug_list("tagSlugs")

    related_person_slugs = _slug_list("relatedPersonSlugs")
    related_organization_slugs = _slug_list("relatedOrganizationSlugs")
    related_article_slugs = _slug_list("relatedArticleSlugs")

    featured = fields.Boolean(required=False, load_default=False)
    promoted = fields.Boolean(required=False, load_default=False)
    is_sponsored = fields.Boolean(required=False, load_default=False, data_key="isSponsored")
    sponsor = fields.Dict(required=False, allow_none=True)
    # Optional link to a real Sponsor campaign record — see Sponsor.sponsor_id
    # comment. Kept separate from `sponsor` (the freeform fallback dict)
    # since an Article may have one without the other.
    sponsor_id = fields.Integer(required=False, allow_none=True, data_key="sponsorId")
    # AdSense Phase 3. No load_default: a save that omits it (older Studio
    # tabs, imports) leaves the stored choice untouched.
    ads_excluded = fields.Boolean(required=False, data_key="adsExcluded", truthy={True}, falsy={False})

    status = fields.String(required=False, load_default="draft", validate=validate.OneOf(ARTICLE_STATUSES))
    seo = fields.Dict(required=False, allow_none=True)
    content = fields.List(fields.Dict(), required=False, load_default=list)
    # No load_default: an update payload that omits `sources` leaves the
    # stored list untouched (see articles.py _apply_fields) rather than
    # silently wiping it.
    sources = fields.List(fields.Nested(ArticleSourceSchema), required=False, validate=_validate_sources)

    # Generative-AI editorial transparency (see Article.AI_INVOLVEMENT_VALUES).
    # ai_editorial_notes is internal-only; never rendered on the public site.
    ai_involvement = fields.String(
        required=False, load_default="none", data_key="aiInvolvement", validate=validate.OneOf(AI_INVOLVEMENT_VALUES)
    )
    human_reviewed = fields.Boolean(required=False, load_default=False, data_key="humanReviewed")
    ai_disclosure_required = fields.Boolean(required=False, load_default=False, data_key="aiDisclosureRequired")
    ai_disclosure_text = fields.String(required=False, allow_none=True, data_key="aiDisclosureText")
    ai_editorial_notes = fields.String(required=False, allow_none=True, data_key="aiEditorialNotes")

    # Editorial provenance. Both are optional and left untouched when an
    # update payload omits them (articles.py _apply_fields).
    experts = fields.List(fields.Dict(), required=False)
    editorial_updated_at = fields.DateTime(required=False, allow_none=True, data_key="editorialUpdatedAt")

    @post_load
    def _dedupe_relations(self, data, **kwargs):
        # The same profile toggled twice is one relationship, kept in order.
        for key in ("co_author_slugs", "topic_slugs", "tag_slugs", "related_person_slugs",
                    "related_organization_slugs", "related_article_slugs"):
            if key in data:
                data[key] = list(dict.fromkeys(data[key]))
        return data

    # Women Who Shaped History (app/services/women_history.py). Omitted ->
    # unchanged; ids are validated against the section's vocabularies.
    history_section = fields.Boolean(required=False, data_key="historySection")
    history_period_slugs = fields.List(SlugField(), required=False, data_key="historyPeriodSlugs")
    history_collection_slugs = fields.List(SlugField(), required=False, data_key="historyCollectionSlugs")
    impact_area_slugs = fields.List(SlugField(), required=False, data_key="impactAreaSlugs")

    # Comments (app/services/comments.py comment_state). Omitted -> unchanged.
    comments_mode = fields.String(required=False, data_key="commentsMode", validate=validate.OneOf(COMMENTS_MODES))
    comments_close_after_days = fields.Integer(
        required=False, allow_none=True, data_key="commentsCloseAfterDays",
        validate=validate.Range(min=1, max=COMMENTS_CLOSE_AFTER_MAX_DAYS))


# ---------------------------------------------------------------------------
# Editorial workflow actions — see app/services/articles_workflow.py and
# app/api/v1/articles.py's dedicated action resources. Kept separate from
# ArticleInputSchema since these are narrow, single-purpose payloads, not
# a general article edit.
# ---------------------------------------------------------------------------


class ArticleScheduleInputSchema(ma.Schema):
    scheduled_at = fields.DateTime(required=True, data_key="scheduledAt")


class ArticleRejectInputSchema(ma.Schema):
    """Optional short note for a "request changes" action — recorded only
    in the Audit Log entry for this transition (see app/api/v1/articles.py),
    which is this project's existing history mechanism; no new Article
    column or threaded-comments system is added for it."""

    note = fields.String(required=False, allow_none=True, validate=validate.Length(max=2000))
