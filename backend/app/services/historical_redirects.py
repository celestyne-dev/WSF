"""Operator-run backfill of historical Article URLs (SEO corrections, Dec 2026).

The production audit found three old article addresses that 404 because no
Redirect row exists for them (the redirects table is empty; the slugs
appear never to have been saved, so the automatic slug-change redirect in
app/services/slugs.py never had anything to record). This module creates
exactly those rows with the EXISTING Redirect model and the EXISTING flat
slug ownership rule (app/services/flat_slugs.py), nothing else:

  * dry run by default: `plan_article_redirects` only reads;
  * a destination must exist, be published, and match the expected ID;
  * an old slug must be free (not reserved, not an article, not a page) or
    already redirect to the same destination (then nothing changes);
  * loops (old == new) and conflicting rows refuse the WHOLE run;
  * `apply_article_redirects` writes in one transaction, only when every
    mapping is clean, and is safe to rerun (a second run changes nothing);
  * article content, slugs and dates are never touched.

`find_outdated_link_references` is the read-only companion: where an old
slug still appears in stored content (revision and audit history skipped
on purpose: it is preserved as it was).

Run through `flask article-redirects-backfill` (app/cli.py). Never run on
application startup.
"""
from sqlalchemy import JSON, String, Text, cast, or_

from app.extensions import db
from app.utils.slugs import slugify

# (old slug, current published slug, production article ID used only as a
# second confirmation; the slug is what resolves the destination).
HISTORICAL_ARTICLE_REDIRECTS = (
    ("i-love-my-stem-career-but-im-thinking-of-leaving-is-it-just-me", "why-women-leave-stem-careers", 11),
    ("ive-been-in-the-same-role-for-five-years-is-it-me-or-the-company", "stuck-in-the-same-job-for-years", 4),
    ("nobody-senior-knows-my-name-how-do-i-find-a-sponsor", "how-to-find-a-sponsor-at-work", 10),
)


def plan_article_redirects(mappings=HISTORICAL_ARTICLE_REDIRECTS, check_ids=True):
    """One entry per mapping: {from_slug, to_slug, article_id, action, detail}.
    action is "create", "unchanged" or "conflict". Read-only."""
    from app.models.article import Article, Redirect
    from app.services.flat_slugs import flat_public_slug_owner

    plan, seen = [], {}
    for old, new, expected_id in mappings:
        entry = {"from_slug": old, "to_slug": new, "article_id": None, "action": "conflict", "detail": "", "repoint": []}
        plan.append(entry)
        if old in seen:
            entry["detail"] = f"listed twice (also -> /{seen[old]})"
            continue
        seen[old] = new
        if slugify(old) != old or slugify(new) != new:
            entry["detail"] = "not a normalized slug"
            continue
        if old == new:
            entry["detail"] = "redirect loop: old and new slug are the same"
            continue
        article = Article.query.filter_by(slug=new).first()
        if article is None:
            entry["detail"] = f"destination /{new} does not exist"
            continue
        entry["article_id"] = article.id
        if article.status != "published":
            entry["detail"] = f"destination /{new} is {article.status}, not published"
            continue
        if check_ids and expected_id is not None and article.id != expected_id:
            entry["detail"] = f"destination /{new} is article {article.id}, expected {expected_id}"
            continue
        owner = flat_public_slug_owner(old)
        existing = Redirect.query.filter_by(from_slug=old).first()
        if owner in ("reserved", "article", "page"):
            entry["detail"] = f"/{old} is owned by {'a reserved route' if owner == 'reserved' else 'an existing ' + owner}"
            continue
        if Redirect.query.filter_by(from_slug=new).first() is not None:
            entry["detail"] = f"a redirect FROM the destination /{new} exists (possible loop); review it first"
            continue
        if existing is not None and existing.to_slug != new:
            entry["detail"] = f"/{old} already redirects to /{existing.to_slug}"
            continue
        # Existing redirects pointing AT the old slug would become two hops:
        # repoint them straight at the destination (same rule as
        # create_redirect_for_slug_change).
        entry["repoint"] = [r.from_slug for r in Redirect.query.filter_by(to_slug=old).order_by(Redirect.id).all()]
        if existing is not None:
            entry["action"] = "unchanged" if not entry["repoint"] else "create"
            entry["detail"] = "already redirects here" + (f"; repoint {len(entry['repoint'])} chained redirect(s)" if entry["repoint"] else "")
            entry["exists"] = True
        else:
            entry["action"] = "create"
            entry["detail"] = f"new redirect to article {article.id}" + (
                f"; repoint {len(entry['repoint'])} chained redirect(s)" if entry["repoint"] else "")
    return plan


def apply_article_redirects(mappings=HISTORICAL_ARTICLE_REDIRECTS, check_ids=True):
    """Re-plans inside the transaction and writes only when no mapping is a
    conflict. Returns (plan, changed: bool)."""
    from app.models.article import Redirect

    plan = plan_article_redirects(mappings, check_ids=check_ids)
    if any(e["action"] == "conflict" for e in plan):
        db.session.rollback()
        return plan, False
    changed = False
    try:
        for entry in plan:
            if entry["action"] != "create":
                continue
            for chained in entry["repoint"]:
                Redirect.query.filter_by(from_slug=chained).update({"to_slug": entry["to_slug"]})
            if not entry.get("exists"):
                db.session.add(Redirect(from_slug=entry["from_slug"], to_slug=entry["to_slug"], article_id=entry["article_id"]))
            changed = True
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return plan, changed


_SKIPPED_TABLE_WORDS = ("revision", "audit", "redirect")


def _scanned_models():
    """Editorial content only: models with a public slug or key (Articles,
    Pages, People, Authors, Resources, newsletter issues, ...) plus menu
    items (header and footer links). Never form submissions, accounts or
    other personal data, and never revision/audit history."""
    from app.models.cms import MenuItem

    for mapper in sorted(db.Model.registry.mappers, key=lambda m: m.class_.__tablename__):
        model = mapper.class_
        table = model.__tablename__
        if any(word in table for word in _SKIPPED_TABLE_WORDS):
            continue
        keys = {attr.key for attr in mapper.column_attrs}
        if model is MenuItem or "slug" in keys or "key" in keys:
            yield model, mapper


def find_outdated_link_references(old_slugs=None):
    """Read-only: every editorial row whose text/JSON fields contain one of
    the old slugs, as {table, id, label, status, field, slug}. `label` is
    the row's slug/key (a menu item's label), never personal data."""
    old_slugs = list(old_slugs or [m[0] for m in HISTORICAL_ARTICLE_REDIRECTS])
    hits = []
    for model, mapper in _scanned_models():
        fields = [(attr.key, attr.columns[0]) for attr in mapper.column_attrs
                  if attr.key not in ("slug", "key") and isinstance(attr.columns[0].type, (JSON, Text, String))]
        if not fields:
            continue
        clauses = [cast(col, Text).contains(slug) for _key, col in fields for slug in old_slugs]
        for row in model.query.filter(or_(*clauses)).order_by(mapper.primary_key[0]).all():
            label = getattr(row, "slug", None) or getattr(row, "key", None) or getattr(row, "label", None)
            for key, _col in fields:
                value = str(getattr(row, key, "") or "")
                for slug in old_slugs:
                    if slug in value:
                        hits.append({"table": model.__tablename__, "id": getattr(row, "id", None), "label": label,
                                     "status": getattr(row, "status", None), "field": key, "slug": slug})
    return hits
