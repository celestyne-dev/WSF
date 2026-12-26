"""Whether a published Series has anything for a reader yet.

A Series page lists the Series' published Articles plus its own optional
editorial body (Series.content). A published Series with neither is an empty
archive: it stays reachable, but it is left out of the XML sitemap and its
page defaults to ``noindex, follow`` until its first story is published
(an editor's explicit ``seo.robots`` still wins). Topics are deliberately
not covered: a Topic hub also lists learning, resources and opportunities,
so its pages keep their existing indexing.
"""
from app.extensions import db
from app.models.article import Article


def series_has_public_content(series):
    if series is None:
        return False
    if series.content:
        return True
    return db.session.query(
        Article.query.filter(Article.series_id == series.id, Article.status == "published").exists()
    ).scalar()


def series_ids_with_public_articles():
    rows = db.session.query(Article.series_id).filter(
        Article.series_id.isnot(None), Article.status == "published"
    ).distinct()
    return {series_id for (series_id,) in rows}
