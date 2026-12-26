"""Prepare the "Dear Sis," series in the existing CMS, as drafts only.

`flask dear-sis-drafts --author-slug <slug>` (dry run) reports what it would
do; `--apply` writes it. It never publishes, never overwrites and never
renames anything:

* Topics: every proposed topic (app/data/dear_sis_drafts.py) is matched to an
  existing topic by slug, alias slug or name. A match is reused as it is
  (whatever its status); only a topic with no match is created, as a draft.
* Series: "dear-sis" is reused if it exists, otherwise created as a draft.
* Articles: each draft is created only if its flat slug is free (not an
  article, page, reserved route or redirect). An existing article is left
  untouched. New articles are drafts marked "AI-generated, human review
  required", so the existing publish check refuses them until an editor
  confirms the review. Their posters are placeholders until uploaded.

Safe to run repeatedly; a second run reports everything as existing.
"""
import re

from app.data import dear_sis_drafts as data
from app.extensions import db
from app.models.article import Article
from app.models.people import Author
from app.models.taxonomy import Series, Topic
from app.services.content_blocks import sanitize_content_blocks, visible_text

AI_NOTE = (
    "Drafted with generative AI from the Dear Sis, series brief. Needs a full human edit, a check that every "
    "statement is accurate and unsupported claims are removed, the original poster uploaded in place of the "
    "placeholder, related WSF articles added, and editor approval before publication."
)


def _name_key(name):
    text = (name or "").lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def match_topic(spec, topics=None):
    """The existing Topic that already covers `spec`, or None."""
    topics = topics if topics is not None else Topic.query.all()
    slugs = [spec["slug"], *spec.get("aliases", [])]
    by_slug = {t.slug: t for t in topics}
    for slug in slugs:
        if slug in by_slug:
            return by_slug[slug]
    wanted = _name_key(spec["name"])
    return next((t for t in topics if _name_key(t.name) == wanted), None)


def _reading_time(blocks):
    words = 0
    for block in blocks:
        for value in [block.get("text"), block.get("title"), *(block.get("items") or [])]:
            words += len(visible_text(value).split()) if isinstance(value, str) else 0
    return max(1, round(words / 225))


def _slug_owner(slug):
    from app.services.flat_slugs import flat_public_slug_owner

    return flat_public_slug_owner(slug)


def prepare_dear_sis(author_slug, apply=False):
    """Returns a report {topics, series, articles, author} of actions.
    Raises ValueError when the author does not exist."""
    author = Author.query.filter_by(slug=author_slug).first() if author_slug else None
    if author is None:
        raise ValueError(f'No author with slug "{author_slug}". Pass an existing author with --author-slug.')

    report = {"author": author.slug, "topics": [], "series": None, "articles": []}
    existing_topics = Topic.query.all()
    resolved = {}
    for spec in data.TOPICS:
        match = match_topic(spec, existing_topics)
        if match is not None:
            resolved[spec["slug"]] = match
            report["topics"].append({"proposed": spec["slug"], "action": "reuse", "slug": match.slug,
                                     "name": match.name, "status": match.status})
            continue
        topic = Topic(slug=spec["slug"], name=spec["name"], description=spec["description"], status="draft",
                      disclaimer=spec.get("disclaimer"))
        resolved[spec["slug"]] = topic
        report["topics"].append({"proposed": spec["slug"], "action": "create (draft)", "slug": spec["slug"],
                                 "name": spec["name"], "status": "draft"})
        if apply:
            db.session.add(topic)

    series = Series.query.filter_by(slug=data.SERIES["slug"]).first()
    if series is not None:
        report["series"] = {"action": "reuse", "slug": series.slug, "status": series.status}
    else:
        series = Series(slug=data.SERIES["slug"], name=data.SERIES["name"], subtitle=data.SERIES["subtitle"],
                        description=data.SERIES["description"], seo=dict(data.SERIES["seo"]), status="draft")
        report["series"] = {"action": "create (draft)", "slug": series.slug, "status": "draft"}
        if apply:
            db.session.add(series)

    if apply:
        db.session.flush()

    created = []
    for spec in data.ARTICLES:
        owner = _slug_owner(spec["slug"])
        if owner is not None:
            report["articles"].append({"slug": spec["slug"], "action": f"skip (slug used by {owner})"})
            continue
        report["articles"].append({"slug": spec["slug"], "action": "create (draft)", "title": spec["title"]})
        if not apply:
            continue
        content = sanitize_content_blocks([dict(b) for b in spec["content"]])
        article = Article(
            slug=spec["slug"], title=spec["title"], subtitle=spec["subtitle"], excerpt=spec["excerpt"],
            author_id=author.id, series_id=series.id, status="draft", seo=dict(spec["seo"]), content=content,
            reading_time=_reading_time(content), ai_involvement="ai_generated_reviewed", human_reviewed=False,
            ai_editorial_notes=AI_NOTE,
        )
        article.topics = [resolved[s] for s in spec["topics"]]
        db.session.add(article)
        created.append(article)

    if apply:
        db.session.flush()
        from app.services.articles_workflow import snapshot

        for article in created:
            snapshot(article, None, note="Draft created by flask dear-sis-drafts")
        db.session.commit()
        from app.services.audit import log_action

        for article in created:
            log_action(None, "article.create_draft_cli", "Article", article.id,
                       {"slug": article.slug, "series": series.slug, "status": "draft"})
    return report
