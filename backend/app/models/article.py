import uuid as uuid_lib

from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db

# draft -> in_review -> changes_requested -> approved -> scheduled -> published -> archived
ARTICLE_STATUSES = (
    "draft",
    "in_review",
    "changes_requested",
    "approved",
    "scheduled",
    "published",
    "archived",
)
_STATUS_CHECK_SQL = "status IN (" + ", ".join(f"'{status}'" for status in ARTICLE_STATUSES) + ")"

# Editorial transparency/governance for generative-AI use, not an AI writing
# feature — see AdminArticleEditor's "AI / Editorial Transparency" section.
# "none": no AI involvement. "ai_assisted": AI helped (research, editing,
# suggestions) but a human wrote/owns the piece. "ai_generated_reviewed": an
# AI-generated draft substantially rewritten/reviewed by a human editor.
AI_INVOLVEMENT_VALUES = ("none", "ai_assisted", "ai_generated_reviewed")
_AI_INVOLVEMENT_CHECK_SQL = "ai_involvement IN (" + ", ".join(f"'{v}'" for v in AI_INVOLVEMENT_VALUES) + ")"

# Per-article comments (app/services/comments.py comment_state):
#   on          new comments and replies allowed (normal moderation rules)
#   off         no new comments or replies; existing published ones stay visible
#   close_after new comments allowed until publish_date + comments_close_after_days,
#               then closed (existing ones stay visible). No publish_date -> closed.
COMMENTS_MODES = ("on", "off", "close_after")
_COMMENTS_MODE_CHECK_SQL = "comments_mode IN (" + ", ".join(f"'{v}'" for v in COMMENTS_MODES) + ")"
COMMENTS_CLOSE_AFTER_MAX_DAYS = 3650

article_topics = db.Table(
    "article_topics",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("topic_id", db.Integer, db.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
)

article_tags = db.Table(
    "article_tags",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

article_co_authors = db.Table(
    "article_co_authors",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("author_id", db.Integer, db.ForeignKey("authors.id", ondelete="CASCADE"), primary_key=True),
)

article_related_people = db.Table(
    "article_related_people",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("person_id", db.Integer, db.ForeignKey("people.id", ondelete="CASCADE"), primary_key=True),
)

article_related_organizations = db.Table(
    "article_related_organizations",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("organization_id", db.Integer, db.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
)

article_related_articles = db.Table(
    "article_related_articles",
    db.Column("article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
    db.Column(
        "related_article_id", db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    ),
    db.Column("position", db.Integer, nullable=False, default=0),
)


class Article(db.Model):
    __tablename__ = "articles"
    __table_args__ = (
        db.CheckConstraint(_STATUS_CHECK_SQL, name="ck_articles_status"),
        db.CheckConstraint(_AI_INVOLVEMENT_CHECK_SQL, name="ck_articles_ai_involvement"),
        db.CheckConstraint(_COMMENTS_MODE_CHECK_SQL, name="ck_articles_comments_mode"),
        db.CheckConstraint(
            "comments_mode <> 'close_after' OR (comments_close_after_days BETWEEN 1 AND "
            f"{COMMENTS_CLOSE_AFTER_MAX_DAYS})",
            name="ck_articles_comments_close_after_days",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()))
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    title = db.Column(db.String(300), nullable=False)
    subtitle = db.Column(db.Text)
    excerpt = db.Column(db.Text)

    hero_media_id = db.Column(db.Integer, db.ForeignKey("media.id"), nullable=True)
    # Same length as Media.caption, which the editor copies it from.
    hero_image_caption = db.Column(db.String(500))
    # Professional attributions (photographer, institution, licence, source
    # URL) can be long: up to 2,000 characters, validated in the schema
    # (never silently truncated).
    hero_image_credit = db.Column(db.String(2000))

    author_id = db.Column(db.Integer, db.ForeignKey("authors.id"), nullable=False)
    publish_date = db.Column(db.DateTime(timezone=True))
    reading_time = db.Column(db.Integer)

    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    series_id = db.Column(db.Integer, db.ForeignKey("series.id"), nullable=True)

    featured = db.Column(db.Boolean, nullable=False, default=False)
    promoted = db.Column(db.Boolean, nullable=False, default=False)
    # Women Who Shaped History (app/services/women_history.py). Stable ids
    # from the section's Studio-managed vocabularies; the URL never changes.
    history_section = db.Column(db.Boolean, nullable=False, default=False, server_default="false", index=True)
    history_period_slugs = db.Column(JSONB, nullable=False, default=list, server_default="[]")
    history_collection_slugs = db.Column(JSONB, nullable=False, default=list, server_default="[]")
    impact_area_slugs = db.Column(JSONB, nullable=False, default=list, server_default="[]")
    is_sponsored = db.Column(db.Boolean, nullable=False, default=False)
    sponsor = db.Column(db.JSON)  # {name, disclosure} — freeform fallback, kept for articles with no Sponsor record
    # Optional link to a real Sponsor campaign record — when set, the
    # public disclosure prefers the Sponsor's own name/logo/disclosure
    # label over the freeform `sponsor` JSON above.
    sponsor_id = db.Column(db.Integer, db.ForeignKey("sponsors.id"), nullable=True)
    # AdSense Phase 3: an editor's "No advertising on this story" (Studio).
    # Default false; the eligibility rule (services/ad_eligibility.py) never
    # allows advertising on an article where this is true.
    ads_excluded = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    status = db.Column(db.String(20), nullable=False, default="draft")
    comments_mode = db.Column(db.String(20), nullable=False, default="on", server_default="on")
    comments_close_after_days = db.Column(db.Integer, nullable=True)
    seo = db.Column(db.JSON)  # {title, description, ogImageMediaId, canonical, robots}
    content = db.Column(db.JSON, nullable=False, default=list)  # ordered block list
    # AI Search / GEO Phase 3A — the editorial evidence behind the article,
    # shown publicly ("Sources & references") and emitted as schema.org
    # `citation`. Ordered list (array order = display order) of plain-text
    # objects validated by schemas/article.py's ArticleSourceSchema:
    #   {"title": str, "url": "http(s)://...", "publisher"?: str,
    #    "author"?: str, "publishedDate"?: "YYYY-MM-DD", "note"?: str}
    # Only title/url are required; never HTML, never fetched content.
    sources = db.Column(db.JSON, nullable=False, default=list)

    # Editorial workflow / scheduled publishing (see app/services/
    # articles_workflow.py). scheduled_at is the planned UTC publication
    # timestamp, set only while status == "scheduled" and always in the
    # future at the time it's set; publish_date (above, pre-existing)
    # remains the actual/effective publication timestamp — set once, when
    # status actually becomes "published" (manually or by the
    # `flask publish-due-content` scheduler), never a future value.
    # scheduled_at is deliberately left in place after publication as a
    # historical record of what was originally planned.
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

    # Editorial approval metadata — who/when moved this article from
    # in_review to approved. Deliberately minimal: the full transition
    # history (submitted for review, returned, approved, scheduled,
    # published, archived) already lives in the Audit Log, so this only
    # keeps the one pair of facts worth showing directly on the article
    # itself without a join. Editing an approved/scheduled article does
    # NOT clear these — see the workflow service's own docstring for why.
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    approved_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    # Generative-AI editorial transparency/governance (see AI_INVOLVEMENT_VALUES
    # above). ai_editorial_notes is internal-only — excluded from the public
    # article schema (see schemas/article.py) and never dumped to anyone but
    # an editor with permission to edit this article.
    ai_involvement = db.Column(db.String(30), nullable=False, default="none")
    human_reviewed = db.Column(db.Boolean, nullable=False, default=False)
    ai_disclosure_required = db.Column(db.Boolean, nullable=False, default=False)
    ai_disclosure_text = db.Column(db.Text)
    ai_editorial_notes = db.Column(db.Text)

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )

    # Minimal Story-Submissions-CMS handoff compatibility: set only when an
    # editor deliberately converts an Approved submission into this draft
    # (see app/api/v1/submissions.py). Admin-only provenance — never
    # exposed on the public article schema. Article content stays
    # independent of the Submission after creation; this is a pointer for
    # navigation, not a live sync.
    # The date an editor marked a substantive update to the story. Never
    # derived from updated_at (any save touches that), so "Updated" is only
    # ever shown when an editor recorded it.
    editorial_updated_at = db.Column(db.DateTime(timezone=True), nullable=True)

    source_submission_id = db.Column(db.Integer, db.ForeignKey("story_submissions.id"), nullable=True)

    # Same minimal handoff compatibility for the Nominations CMS (see
    # app/api/v1/nominations.py) — independent of source_submission_id
    # since a Nomination and a StorySubmission are distinct provenance
    # sources and an Article can only originate from one or neither.
    source_nomination_id = db.Column(db.Integer, db.ForeignKey("nominations.id"), nullable=True)

    hero_media = db.relationship("Media", foreign_keys=[hero_media_id])
    resulting_from_submission = db.relationship(
        "StorySubmission", foreign_keys=[source_submission_id], backref=db.backref("resulting_article", uselist=False)
    )
    resulting_from_nomination = db.relationship(
        "Nomination", foreign_keys=[source_nomination_id], backref=db.backref("resulting_article", uselist=False)
    )
    author = db.relationship("Author", foreign_keys=[author_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_user_id])
    sponsor_record = db.relationship("Sponsor", foreign_keys=[sponsor_id])
    category = db.relationship("Category")
    # foreign_keys is a mapping hint only (GEO Phase 4C added
    # series.featured_article_id, a second articles<->series FK path).
    series = db.relationship("Series", foreign_keys=[series_id], backref="articles")
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    topics = db.relationship("Topic", secondary=article_topics, backref="articles")
    tags = db.relationship("Tag", secondary=article_tags, backref="articles")
    co_authors = db.relationship("Author", secondary=article_co_authors)
    related_people = db.relationship(
        "Person", secondary=article_related_people, backref=db.backref("related_articles", lazy="dynamic")
    )
    related_organizations = db.relationship("Organization", secondary=article_related_organizations)

    related_articles = db.relationship(
        "Article",
        secondary=article_related_articles,
        primaryjoin=id == article_related_articles.c.article_id,
        secondaryjoin=id == article_related_articles.c.related_article_id,
        order_by=article_related_articles.c.position,
    )

    def __repr__(self):
        return f"<Article {self.slug}>"


class ArticleRevision(db.Model):
    """A full JSON snapshot taken on every save, newest first. Lets an
    editor see/restore prior drafts without a separate diffing engine.
    """

    __tablename__ = "article_revisions"

    id = db.Column(db.Integer, primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), nullable=False)
    data = db.Column(db.JSON, nullable=False)
    note = db.Column(db.String(300))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    article = db.relationship(
        "Article",
        backref=db.backref(
            "revisions", order_by="ArticleRevision.created_at.desc()", cascade="all, delete-orphan"
        ),
    )
    created_by = db.relationship("User", foreign_keys=[created_by_id])


class Redirect(db.Model):
    """Created automatically whenever a published article's slug changes
    (see app/services/slugs.py:create_redirect_for_slug_change), so an old
    flat URL 301s to the new one instead of 404ing. Chains are collapsed to
    a single hop at write time — nothing here should ever need to be
    followed more than once.
    """

    __tablename__ = "redirects"

    id = db.Column(db.Integer, primary_key=True)
    from_slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    to_slug = db.Column(db.String(220), nullable=False)
    article_id = db.Column(db.Integer, db.ForeignKey("articles.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)

    article = db.relationship("Article")


# Structured editorial provenance: who reviewed, fact-checked or contributed
# expertise to an Article. Each row references an existing Author OR Person
# (never free text), so the public label always resolves to a real profile
# and its real credentials. Nothing is ever inferred: no row, no label.
ARTICLE_EXPERT_ROLES = ("reviewed_by", "fact_checked_by", "expert_contributor")
_EXPERT_ROLE_CHECK_SQL = "role IN (" + ", ".join(f"'{r}'" for r in ARTICLE_EXPERT_ROLES) + ")"


class ArticleExpert(db.Model):
    __tablename__ = "article_experts"
    __table_args__ = (
        db.CheckConstraint(_EXPERT_ROLE_CHECK_SQL, name="ck_article_experts_role"),
        db.CheckConstraint("(author_id IS NULL) <> (person_id IS NULL)", name="ck_article_experts_one_profile"),
    )

    id = db.Column(db.Integer, primary_key=True)
    article_id = db.Column(db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(30), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("authors.id", ondelete="CASCADE"), nullable=True)
    person_id = db.Column(db.Integer, db.ForeignKey("people.id", ondelete="CASCADE"), nullable=True)
    position = db.Column(db.Integer, nullable=False, default=0)

    article = db.relationship("Article", backref=db.backref(
        "experts", cascade="all, delete-orphan", order_by="ArticleExpert.position"))
    author = db.relationship("Author")
    person = db.relationship("Person")
