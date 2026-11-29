from app.extensions import db

# Shared status/visibility convention for all four taxonomy types — same
# values as Organization/Author/Article-adjacent content types elsewhere
# in the CMS. "draft" is never returned by any public endpoint; "archived"
# stops appearing in new public navigation/selectors but existing content
# relationships (an Article that already carries an archived Topic, say)
# remain intact — see TAXONOMY_STATUSES usage in api/v1/taxonomy.py and
# api/v1/admin_taxonomy.py.
TAXONOMY_STATUSES = ("draft", "published", "archived")
_TAXONOMY_STATUS_CHECK_SQL = "status IN (" + ", ".join(f"'{s}'" for s in TAXONOMY_STATUSES) + ")"

# WSF Career Hub — the career problem a Topic is about. Resources and
# Learning programs are never tagged with goals directly: they inherit
# them from the published Topics they already carry, so the existing
# Topic taxonomy stays the one place content is classified (no second
# taxonomy). Nullable: most editorial Topics have no career goal.
CAREER_GOALS = (
    "find_a_job",
    "get_promoted",
    "earn_more",
    "build_visibility",
    "leadership",
    "career_change",
    "return_to_work",
    "networking",
    "workplace_challenges",
    "productivity",
    "confidence",
    "ai_at_work",
    "entrepreneurship",
)
_CAREER_GOAL_CHECK_SQL = "career_goal IS NULL OR career_goal IN (" + ", ".join(f"'{g}'" for g in CAREER_GOALS) + ")"


# Explicit "Browse related topics" links for a Topic hub, in editor order.
# Never inferred from names: a relationship exists only when an editor adds
# it (one direction; the related Topic's own hub is configured separately).
topic_related_topics = db.Table(
    "topic_related_topics",
    db.Column("topic_id", db.Integer, db.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    db.Column("related_topic_id", db.Integer, db.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    db.Column("position", db.Integer, nullable=False, server_default="0"),
    db.CheckConstraint("topic_id <> related_topic_id", name="ck_topic_related_topics_not_self"),
)


class Category(db.Model):
    __tablename__ = "categories"
    __table_args__ = (db.CheckConstraint(_TAXONOMY_STATUS_CHECK_SQL, name="ck_categories_status"),)

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(140), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text)
    # Categories have no public detail page (Article's sole classification
    # value, admin/filtering use only) — no SEO or hero-image fields, per
    # CATEGORY HIERARCHY / section 40's "appropriately simpler" editor.
    status = db.Column(db.String(20), nullable=False, default="published")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )


class Tag(db.Model):
    __tablename__ = "tags"
    __table_args__ = (db.CheckConstraint(_TAXONOMY_STATUS_CHECK_SQL, name="ck_tags_status"),)

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(140), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    # Lightweight secondary metadata — no SEO/media/hierarchy (section 17).
    status = db.Column(db.String(20), nullable=False, default="published")
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )


class Topic(db.Model):
    """Editorial topic taxonomy (Leadership, Career, Business, ...). The
    CMS can add/rename/retire topics without a frontend code change — this
    table is what frontend/src/mock/topics.js stands in for pre-Phase-8.
    """

    __tablename__ = "topics"
    __table_args__ = (
        db.CheckConstraint(_TAXONOMY_STATUS_CHECK_SQL, name="ck_topics_status"),
        db.CheckConstraint(_CAREER_GOAL_CHECK_SQL, name="ck_topics_career_goal"),
    )

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(140), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text)
    hero_media_id = db.Column(db.Integer, db.ForeignKey("media.id"), nullable=True)
    seo = db.Column(db.JSON)  # {title, description, ogImageMediaId, canonical, robots} — same shape as Article.seo
    status = db.Column(db.String(20), nullable=False, default="published")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    # See CAREER_GOALS — the WSF Career Hub goal this Topic maps to, if any.
    career_goal = db.Column(db.String(30), nullable=True, index=True)
    # Phase 5.5: optional editor-written notice shown on the topic page and on
    # every article tagged with this topic (e.g. "general information, not
    # financial or legal advice"). Never generated; empty = none shown.
    disclaimer = db.Column(db.Text, nullable=True)
    # AI Search / GEO Phase 4C — editorial depth. `description` stays the
    # short hero/index summary; `content` is the long-form editorial body
    # (same block list/sanitizer as Article.content); `sources` the same
    # Sources & references shape as Article/Person/Author (schemas/
    # sources.py); `featured_article_id` the editor's "Start here"
    # cornerstone story — a curation pointer only, shown publicly only
    # while that Article is published.
    content = db.Column(db.JSON, nullable=False, default=list)
    sources = db.Column(db.JSON, nullable=False, default=list)
    featured_article_id = db.Column(
        db.Integer,
        db.ForeignKey("articles.id", ondelete="SET NULL", name="fk_topics_featured_article_id"),
        nullable=True,
    )
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )

    # Topic hub curation (app/services/topic_hub.py): {"startHereSlugs": [...],
    # "editorsPicksSlugs": [...]}. Article slugs, in editor order.
    hub = db.Column(db.JSON, nullable=False, default=dict, server_default="{}")

    hero_media = db.relationship("Media", foreign_keys=[hero_media_id])
    featured_article = db.relationship("Article", foreign_keys=[featured_article_id])
    related_topics = db.relationship(
        "Topic", secondary=topic_related_topics,
        primaryjoin=lambda: Topic.id == topic_related_topics.c.topic_id,
        secondaryjoin=lambda: Topic.id == topic_related_topics.c.related_topic_id,
        order_by=lambda: topic_related_topics.c.position,
    )


class Series(db.Model):
    __tablename__ = "series"
    __table_args__ = (db.CheckConstraint(_TAXONOMY_STATUS_CHECK_SQL, name="ck_series_status"),)

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(140), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    subtitle = db.Column(db.String(300))
    description = db.Column(db.Text)
    cover_media_id = db.Column(db.Integer, db.ForeignKey("media.id"), nullable=True)
    sponsor_organization_id = db.Column(db.Integer, db.ForeignKey("organizations.id"), nullable=True)
    seo = db.Column(db.JSON)  # {title, description, ogImageMediaId, canonical, robots} — same shape as Article.seo
    featured = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(20), nullable=False, default="published")
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    # AI Search / GEO Phase 4C — same three fields/semantics as Topic.
    # use_alter: articles.series_id already points here, so this FK closes
    # a series<->articles cycle that create_all/drop_all must order.
    content = db.Column(db.JSON, nullable=False, default=list)
    sources = db.Column(db.JSON, nullable=False, default=list)
    featured_article_id = db.Column(
        db.Integer,
        db.ForeignKey("articles.id", ondelete="SET NULL", name="fk_series_featured_article_id", use_alter=True),
        nullable=True,
    )
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )

    cover_media = db.relationship("Media", foreign_keys=[cover_media_id])
    sponsor_organization = db.relationship("Organization", foreign_keys=[sponsor_organization_id])
    # An editorial pointer only — never the Series' own article collection
    # (that stays Article.series_id / the `articles` backref).
    featured_article = db.relationship("Article", foreign_keys=[featured_article_id])
