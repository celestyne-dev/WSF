import re

from marshmallow import ValidationError

from app.models.article import Article
from app.models.cms import HOMEPAGE_MODULE_ITEM_COUNT_BOUNDS, HOMEPAGE_SINGLETON_TYPES, HomepageModule
from app.models.people import Organization, Person
from app.models.taxonomy import Series, Topic


def get_enabled_homepage_modules():
    """The one query rule for "what does the public homepage show" —
    shared by api/v1/public.py's HomepageResource (the JSON endpoint the
    SPA calls on every normal navigation to "/") and
    services/spa_shell.py's render_homepage_shell() (WSF SEO Phase 2D's
    server-side bootstrap, embedding this SAME data into the initial
    HTML so a hard load can skip that first API round-trip) — kept here
    so neither ever drifts from the other.
    """
    return HomepageModule.query.filter_by(enabled=True).order_by(HomepageModule.sort_order).all()


def resolve_hero_lead_article(modules):
    """The first enabled "hero" module's selected lead Article, if it has
    one AND that Article is still publicly visible (published) — None
    otherwise (no hero module at all, a manual/editorial hero with no
    `leadArticleSlug`, or a lead slug that's gone back to draft/been
    removed, in which case HeroModule.jsx's own existing fallback
    behavior applies unchanged, same as a client-side fetch miss would).
    HOMEPAGE_SINGLETON_TYPES enforces at most one "hero" module, so
    "first" is only ever a defensive `next()`, never a real choice among
    several.
    """
    hero = next((m for m in modules if m.type == "hero"), None)
    if hero is None:
        return None
    lead_slug = (hero.config or {}).get("leadArticleSlug")
    if not lead_slug:
        return None
    return Article.query.filter_by(slug=lead_slug, status="published").first()


# A CTA URL is either an internal route (starts with "/", never validated
# against the exact set of live routes — that would recreate a routing
# table here — just shape-checked so it can't be blank/whitespace) or a
# safe external http(s) link. Anything else (javascript:, data:, bare
# "example.com", ...) is rejected before it ever reaches a rendered <a>.
_EXTERNAL_URL_RE = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)


def validate_cta_url(url, field_name="cta_url"):
    if url is None or url == "":
        return
    if url.startswith("/"):
        if len(url) > 1 and url[1] == "/":  # "//evil.com" is scheme-relative, not internal
            raise ValidationError("Internal links must be a real path, not \"//\".", field_name=field_name)
        return
    if _EXTERNAL_URL_RE.match(url):
        return
    raise ValidationError(
        "Links must be an internal path starting with \"/\" or a full https:// URL.", field_name=field_name
    )


def validate_item_count(module_type, item_count, field_name="config"):
    bounds = HOMEPAGE_MODULE_ITEM_COUNT_BOUNDS.get(module_type)
    if bounds is None or item_count is None:
        return
    lo, hi = bounds
    if not (lo <= item_count <= hi):
        raise ValidationError(
            f"{module_type} supports between {lo} and {hi} items.", field_name=field_name
        )


def validate_no_duplicate_singletons(modules_data):
    seen = set()
    for m in modules_data:
        if m["type"] in HOMEPAGE_SINGLETON_TYPES:
            if m["type"] in seen:
                raise ValidationError(f'Only one "{m["type"]}" module is allowed on the homepage.', field_name="type")
            seen.add(m["type"])


def _slug_list(value):
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [s for s in value if s]


def compute_module_warnings(module):
    """Non-blocking configuration warnings shown in the admin builder —
    never raised as errors, since content naturally drifts (an Article
    that was Published when selected can later go back to Draft) and a
    stale reference shouldn't block unrelated homepage edits from saving.
    """
    warnings = []
    config = module.config or {}
    mtype = module.type

    def _article_missing(slug):
        return Article.query.filter_by(slug=slug, status="published").first() is None

    if mtype == "hero":
        lead = config.get("leadArticleSlug")
        if lead and _article_missing(lead):
            warnings.append(f'Lead article "{lead}" is no longer published.')
        for slug in _slug_list(config.get("secondaryArticleSlugs")):
            if _article_missing(slug):
                warnings.append(f'Secondary article "{slug}" is no longer published.')
        if not lead and not module.cta_label and not module.heading:
            warnings.append("Hero has no lead article and no manual headline — it will render empty.")

    elif mtype == "featured_stories":
        slugs = _slug_list(config.get("articleSlugs"))
        if not slugs:
            warnings.append("No articles selected yet.")
        for slug in slugs:
            if _article_missing(slug):
                warnings.append(f'Article "{slug}" is no longer published.')

    elif mtype == "featured_woman":
        slug = config.get("personSlug")
        if not slug:
            warnings.append("No person selected yet.")
        elif Person.query.filter_by(slug=slug, status="published").first() is None:
            warnings.append(f'Person "{slug}" is no longer published.')

    elif mtype == "series_feature":
        slug = config.get("seriesSlug")
        if not slug:
            warnings.append("No series selected yet.")
        elif (series := Series.query.filter_by(slug=slug, status="published").first()) is None:
            warnings.append(f'Series "{slug}" is no longer published.')
        else:
            for pick in _slug_list(config.get("articleSlugs")):
                article = Article.query.filter_by(slug=pick).first()
                if article is None or article.status != "published":
                    warnings.append(f'Featured story "{pick}" is not published; the newest story is shown instead.')
                elif article.series_id != series.id:
                    warnings.append(f'Featured story "{pick}" is not in this series; it will not be shown here.')

    elif mtype == "topic_collection":
        slug = config.get("topicSlug")
        if not slug:
            warnings.append("No topic selected yet.")
        elif Topic.query.filter_by(slug=slug, status="published").first() is None:
            warnings.append(f'Topic "{slug}" is no longer published.')

    elif mtype == "partners":
        slugs = _slug_list(config.get("partnerSlugs"))
        if not slugs:
            warnings.append("No partner organizations selected yet.")
        for slug in slugs:
            if Organization.query.filter_by(slug=slug, status="published").first() is None:
                warnings.append(f'Organization "{slug}" is no longer published.')

    elif mtype in ("community_cta", "mentorship_cta", "editorial_callout"):
        if not module.heading:
            warnings.append("No heading set yet.")
        if not module.cta_url:
            warnings.append("No call-to-action link set yet.")

    elif mtype in ("career_pathways", "content_collection"):
        from app.services.homepage_collections import extra_module_warnings

        warnings.extend(extra_module_warnings(module))

    elif mtype == "women_history":
        from app.services.women_history import get_config, section_articles

        if not get_config()["visible"]:
            warnings.append("Women Who Shaped History isn't public yet, so this section is hidden.")
        elif section_articles().count() == 0:
            warnings.append("No published Women Who Shaped History stories yet, so this section is hidden.")
        for slug in _slug_list(config.get("articleSlugs")) if config.get("source") == "manual" else []:
            if section_articles().filter(Article.slug == slug).first() is None:
                warnings.append(f'"{slug}" isn\'t a published Women Who Shaped History story.')

    elif mtype in ("career_moves", "right_now", "community_stories", "expert_guidance", "handpicked"):
        if config.get("source") in ("manual",) and not _slug_list(config.get("articleSlugs")):
            warnings.append("No articles selected yet.")
        for slug in _slug_list(config.get("articleSlugs")):
            if _article_missing(slug):
                warnings.append(f'Article "{slug}" is no longer published.')
        if mtype == "expert_guidance" and config.get("source") == "manual":
            from app.services.article_experts import has_public_expert

            for slug in _slug_list(config.get("articleSlugs")):
                article = Article.query.filter_by(slug=slug, status="published").first()
                if article is not None and not has_public_expert(article):
                    warnings.append(
                        f'"{slug}" has no public reviewer, fact checker or expert contributor and will not '
                        "appear in Expert-Backed Guidance.")
        if config.get("source") == "topic":
            live = Topic.query.filter(Topic.slug.in_(_slug_list(config.get("topicSlugs"))), Topic.status == "published").count()
            if not live:
                warnings.append("None of the selected topics is published — the section is hidden.")

    elif mtype == "mission":
        if not module.heading:
            warnings.append("No mission statement (heading) set yet — the section is hidden.")

    return warnings


def public_homepage_modules_payload(modules, resolved=None):
    """The public homepage modules dump (GET /public/homepage and the SPA
    bootstrap share it): HomepageModuleSchema for every module, plus the
    server-resolved `resolved` block for career_pathways/content_collection
    (resolved ONCE here so the browser makes no extra request per section).
    Pass `resolved` when the caller already has it (the SPA shell reuses it
    for the prerender)."""
    from app.services.homepage_editorial import public_homepage_payload

    return public_homepage_payload(modules)[0]


def modules_with_warnings(modules):
    """Per-module configuration warnings plus the cross-module one: an
    Article explicitly picked in more than one module (it will be skipped
    after its first placement on the public page)."""
    from app.services.homepage_editorial import duplicate_selection_warnings

    duplicates = duplicate_selection_warnings(modules)
    return {m.id: compute_module_warnings(m) + duplicates.get(m.id, []) for m in modules}
