"""Where is a Media Library asset used?

The Media Library refuses to delete an image that something still shows.
Two kinds of reference exist:

1. Foreign keys to ``media.id`` (article heroes, course covers, learning
   path images, lesson thumbnails, event covers, logos, gallery images,
   ...). These are discovered from the SQLAlchemy metadata, so a new
   column that references Media is protected without editing a list here.
2. Media ids stored inside JSON: image blocks in structured content
   (``{"type": "image", "media": {"id": 12, ...}}`` in articles, lessons,
   course overviews, path descriptions, pages, bios, ...), SEO sharing
   images (``seo.ogImageMediaId``), homepage cards (``mediaId``) and site
   settings (``logo_media_id``, ``heroMediaId``, ...). Every JSON/JSONB
   column outside the history/log tables below is searched with a
   PostgreSQL jsonpath query (PostgreSQL 12+).

``find_media_usages()`` returns human-readable descriptions for the error
shown to editors. ``media_is_referenced()`` is the boolean form.
"""
import re

from sqlalchemy import JSON, cast, func, literal_column, select
from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db

# Snapshots and logs: an old revision or an audit entry mentioning an image
# must not keep it alive forever (restoring a revision is an editor action
# that shows the image picker again).
EXCLUDED_TABLES = {
    "media", "media_variants", "analytics_events", "audit_logs", "csp_violations", "comment_events",
    "consent_records", "newsletter_subscriber_events", "newsletter_send_records", "rate_limit_counters",
    "article_revisions", "page_revisions", "refresh_sessions", "token_blocklist", "orders", "order_items",
}

# JSON keys that hold a Media id, anywhere in a document. `media.id` covers
# image blocks (and any other block carrying a normalized media reference).
_JSON_ID_KEYS = (
    "ogImageMediaId", "heroMediaId", "mediaId", "logoMediaId", "coverMediaId", "photoMediaId",
    "logo_media_id", "og_image_media_id", "hero_media_id", "media_id", "cover_media_id",
)
_JSONPATH = "$.** ? (" + " || ".join(["@.media.id == $id"] + [f'@."{key}" == $id' for key in _JSON_ID_KEYS]) + ")"

TABLE_LABELS = {
    "articles": "Article", "pages": "Page", "learning_programs": "Course", "learning_paths": "Learning path",
    "learning_lessons": "Lesson", "learning_modules": "Course module", "events": "Event", "event_speakers": "Event speaker",
    "event_sponsors": "Event sponsor", "jobs": "Job", "opportunities": "Opportunity", "resources": "Resource",
    "resource_images": "Resource gallery", "products": "Product", "product_images": "Product gallery",
    "people": "Person", "authors": "Author", "organizations": "Organization", "topics": "Topic", "series": "Series",
    "categories": "Category", "homepage_modules": "Homepage module", "site_settings": "Site setting",
    "sponsors": "Sponsor", "sponsor_placements": "Sponsor placement", "newsletter_issues": "Newsletter issue",
    "users": "Member account", "story_submissions": "Story submission", "submission_media": "Story submission",
    "mentorship_programs": "Mentorship programme", "community_page": "Community page", "members": "Community member",
    "advertise_page": "Advertise page", "directory_listings": "Directory listing", "circle_plans": "Circle plan",
}
_COLUMN_LABELS = {
    "hero_media_id": "cover/hero image", "cover_media_id": "cover image", "thumbnail_media_id": "video thumbnail",
    "logo_media_id": "logo", "avatar_media_id": "profile photo", "photo_media_id": "photo", "headshot_media_id": "headshot",
    "profile_image_media_id": "profile image", "creative_media_id": "creative", "media_id": "image",
    "content": "an image in the content", "overview": "an image in the overview", "description": "an image in the description",
    "bio": "an image in the biography", "intro_content": "an image in the introduction", "why_content": "an image in the content",
    "full_description": "an image in the description", "seo": "the social sharing image", "value": "settings",
    "config": "settings", "data": "settings", "hub": "the hub settings",
}
# Personal data stays out of the message: these rows are described by type only.
_ANONYMOUS_TABLES = {"users", "members", "story_submissions", "submission_media"}
_NAME_COLUMNS = ("title", "name", "public_name", "display_name", "headline", "label", "key", "slug")
MAX_LISTED = 5


def _label_for_row(table, row):
    kind = TABLE_LABELS.get(table.name) or table.name.replace("_", " ").capitalize()
    if table.name in _ANONYMOUS_TABLES or row is None:
        return kind
    for name in _NAME_COLUMNS:
        if name in row._mapping and row._mapping[name]:
            return f"{kind} “{row._mapping[name]}”"
    return f"{kind} #{row._mapping.get('id')}" if "id" in row._mapping else kind


def _describe(table, column_name, rows):
    where = _COLUMN_LABELS.get(column_name) or column_name.replace("_", " ")
    return [f"{_label_for_row(table, row)} ({where})" for row in rows]


def _name_columns(table):
    cols = [table.c[name] for name in ("id",) + _NAME_COLUMNS if name in table.c]
    return cols or list(table.primary_key.columns)


def _fk_references():
    media = db.Model.metadata.tables["media"]
    for table in db.Model.metadata.sorted_tables:
        if table.name in EXCLUDED_TABLES:
            continue
        for column in table.columns:
            if any(fk.column.table is media for fk in column.foreign_keys):
                yield table, column


def _json_columns():
    for table in db.Model.metadata.sorted_tables:
        if table.name in EXCLUDED_TABLES:
            continue
        for column in table.columns:
            if isinstance(column.type, (JSON, JSONB)):
                yield table, column


def find_media_usages(media_id, limit=MAX_LISTED + 1):
    """Descriptions of where `media_id` is used, at most `limit`: direct
    image fields first, then images inside structured content."""
    usages = []
    for table, column in _fk_references():
        rows = db.session.execute(select(*_name_columns(table)).where(column == media_id).limit(limit)).all()
        usages.extend(_describe(table, column.name, rows))
        if len(usages) >= limit:
            return usages[:limit]
    vars_json = func.jsonb_build_object("id", media_id)
    for table, column in _json_columns():
        doc = cast(column, JSONB) if isinstance(column.type, JSON) and not isinstance(column.type, JSONB) else column
        condition = func.jsonb_path_exists(doc, literal_column(f"'{_JSONPATH}'::jsonpath"), vars_json)
        rows = db.session.execute(select(*_name_columns(table)).where(column.isnot(None), condition).limit(limit)).all()
        usages.extend(_describe(table, column.name, rows))
        if len(usages) >= limit:
            return usages[:limit]
    return usages


def media_is_referenced(media_id):
    return bool(find_media_usages(media_id, limit=1))


def usage_message(usages):
    shown = usages[:MAX_LISTED]
    more = " and elsewhere" if len(usages) > MAX_LISTED else ""
    return ("This image is still in use, so it can't be deleted: " + "; ".join(shown) + more
            + ". Remove or replace it there first.")


_SAFE_KEY = re.compile(r"^[A-Za-z_]+$")
assert all(_SAFE_KEY.match(key) for key in _JSON_ID_KEYS)  # the jsonpath literal above is built from these
