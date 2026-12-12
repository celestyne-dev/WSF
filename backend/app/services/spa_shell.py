"""Module 12B, extended for "WSF SEO Core Readiness — Phase 1": crawler-
readable initial HTML for public pages, served through a Flask SPA-shell
fallback (see app/__init__.py's catch-all route, and deploy/nginx/*.conf.
example's `@spa_shell` named location that proxies a static-file miss
here in production).

Phase 0 (pre-existing, UNCHANGED) built this only for published ARTICLE
flat /<slug> routes (render_article_shell/_build_article_json_ld). Every
other route fell through to render_generic_shell() — the same static
frontend/dist/index.html every route always starts from, untouched.

Phase 1 generalizes the SAME proven pattern (read index.html fresh, strip
a handful of managed <head> tags, inject per-page ones, never touch
anything else) to:
  - the homepage (render_homepage_shell)
  - 8 public entity-detail route families — Topic/Series/Person/Author/
    Opportunity/Job/Resource/Event — each resolved via that entity's own
    EXISTING public-visibility rule (the same one its public API already
    uses), never a new one invented here
  - the corresponding 8 list/landing pages, plus Circle/Newsletter and
    the CMS-backed About/Contact/Privacy/Terms/Cookies/Editorial-Policy
    Page routes
  - a real 404 (with raw noindex metadata) for a genuinely unknown path,
    or a known entity-detail route whose slug doesn't resolve — see
    resolve_spa_response()'s own docstring for the full route-class
    breakdown this replaced the old blanket-200 soft-404 with

Every route not covered above (/admin/*) is deliberately left exactly as
it already behaved — generic shell, HTTP 200.

AI Search / GEO Phase 1A extends the same coverage to the last public
sections Phase 1 had left on the generic shell — Organization/
Directory/Learning/Shop/Newsletter-issue list + detail pages — plus the
public singleton pages the sitemap already listed (Advertise/
Partnerships/Community/Mentorship/Submit/Nominate/Directory-submit),
which had been falling into the single-segment Article lookup and
404ing. The newsletter unsubscribe-token route gets its own narrow,
noindex, token-free shell. Each new detail lookup reuses that entity's
own public API visibility rule; no protected Learning curriculum,
subscriber, order, or commerce-internal field is ever read here.

Every visitor — human or crawler — still receives the SAME initial HTML;
nothing here ever special-cases a request by User-Agent. Still
deliberately NOT Next.js, a Node SSR server, or a separate prerender
service — a small, stdlib-only (no HTML-parsing dependency) rewrite of a
handful of <head> tags over Vite's own static build output.

Phase 2A ("Server Structured Data + Breadcrumbs") adds, on top of
Phase 1's metadata-only coverage:
  - mirrored entity-specific JSON-LD (JobPosting/Event/Resource's
    DigitalDocument-or-VideoObject/Person twice over, for both Person
    and Author) for the 5 entity-detail types whose existing frontend
    structured-data hook this app already trusts — see each
    _build_*_json_ld() function's own docstring for exactly which
    frontend hook it mirrors and why
  - server-rendered BreadcrumbList JSON-LD for every entity-detail
    type (all 8, including the 3 — Topic/Series/Opportunity — that
    don't get their own entity schema this phase), their list/landing
    pages, the Article shell, and CMS Page routes — see
    _build_breadcrumb_json_ld()
  - no frontend changes for the 5 entity-detail types' own entity
    JSON-LD: each one's existing client-side structured-data hook
    (JobDetailPage.jsx et al.) already finds and reuses a script tag by
    attribute PRESENCE, not by content — so it naturally adopts this
    phase's server-rendered tag instead of appending a duplicate
  - a shared frontend hook, useBreadcrumbStructuredData.js, wired into
    every list/landing page and CMS page that receives a server
    BreadcrumbList (plus the detail pages, added alongside their own
    entity hook) using the SAME find-by-attribute-presence pattern, so
    every route that gets a server BreadcrumbList also owns and updates
    it client-side on SPA navigation, and a page with no breadcrumb of
    its own can never inherit a previous page's stale one
"""
import json
import re
from html import escape as _escape

from flask import Response, abort, current_app, redirect

from app.extensions import db
from app.models.article import Article, Redirect
from app.models.cms import AdvertisePage
from app.models.commerce import Product
from app.models.community import CommunityPage
from app.models.directory import DirectoryListing
from app.models.entity_redirect import EntityRedirect
from app.models.learning import LearningPath, LearningProgram
from app.models.media import Media
from app.models.newsletter import NewsletterIssue
from app.models.opportunity import Event, Job, Opportunity
from app.models.page import Page
from app.models.people import Author, Organization, Person
from app.models.resource import Resource
from app.models.taxonomy import Series, Topic
from app.schemas.article import article_summary_schema, public_article_schema
from app.schemas.cms import HomepageModuleSchema
from app.schemas.commerce import ProductSchema
from app.schemas.people import PersonDetailSchema
from app.services.appearance import DEFAULT_CORNER_STYLE, get_appearance
from app.services.event_registrations import is_event_publicly_visible
from app.services.homepage import get_enabled_homepage_modules
from app.services.prerender import (
    render_about_page_prerender,
    render_advertise_prerender,
    render_article_prerender,
    render_author_prerender,
    render_community_prerender,
    render_contact_page_prerender,
    render_footer_links,
    render_legal_page_prerender,
    render_partnerships_prerender,
    render_submission_page_prerender,
    render_directory_prerender,
    render_event_prerender,
    render_job_prerender,
    render_hub_prerender,
    render_learning_prerender,
    render_newsletter_prerender,
    render_opportunity_prerender,
    render_organization_prerender,
    render_page_prerender,
    render_person_prerender,
    render_product_prerender,
    render_resource_prerender,
    render_series_prerender,
    render_topic_prerender,
)
from app.schemas.page import PagePublicSchema
from app.services.public_visibility import is_public_author, is_public_organization, is_public_person
from app.services.job_access import is_job_application_open, is_job_publicly_visible
from app.services.listing_lifecycle import job_close_date, opportunity_is_reachable, opportunity_state
from app.services.engagement_settings import get_cookie_consent
from app.services.site_settings import get_site_identity_resolved, get_visible_social_links

_HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title\b[^>]*>.*?</title>", re.IGNORECASE | re.DOTALL)
_CANONICAL_RE = re.compile(r'<link\s+(?:[^>]*?\s)?rel=["\']canonical["\'][^>]*>', re.IGNORECASE)

# Paths the SPA shell must never handle — each either already has its
# own dedicated Flask route (api/*, sitemap.xml, robots.txt — Werkzeug
# always prefers that more specific match over this module's catch-all
# regardless of registration order) or is served directly by Nginx in
# production with no Flask route at all (assets/, media/ outside debug
# mode). This guard is what stops a request made straight against Flask
# — bypassing Nginx entirely, exactly as a test client does — from ever
# getting an HTML page back for one of these instead of a real 404.
_RESERVED_PREFIXES = ("api/", "assets/", "media/")
_RESERVED_EXACT = ("sitemap.xml", "robots.txt")


def _meta_re(attr, key):
    return re.compile(rf'<meta\s+(?:[^>]*?\s)?{attr}=["\']{re.escape(key)}["\'][^>]*>', re.IGNORECASE)


_BODY_CLOSE_RE = re.compile(r"</body>", re.IGNORECASE)


def _insert_before_body_close(html_doc, fragment):
    """Bootstraps go at the END of <body>: the visible header and prerender
    arrive (and paint) before the data, and the app's module scripts run
    only after the document is parsed, so they still find it."""
    matches = list(_BODY_CLOSE_RE.finditer(html_doc))
    if not matches:
        return html_doc + fragment
    end = matches[-1].start()
    return html_doc[:end] + fragment + html_doc[end:]


def _insert_before_head_close(html_doc, fragment):
    match = _HEAD_CLOSE_RE.search(html_doc)
    if not match:
        # Defensive only — a real Vite build always has a </head>.
        return html_doc + fragment
    return html_doc[: match.start()] + fragment + html_doc[match.start() :]


def _set_title(html_doc, title):
    # Strip EVERY existing <title> first (re.sub with no count removes
    # all matches, not just the first) so a baseline index.html that
    # already carries duplicates — or ever acquires one from a bad prior
    # build — always collapses to exactly one managed tag, never a
    # leftover extra.
    html_doc = _TITLE_RE.sub("", html_doc)
    if title:
        tag = f"<title>{_escape(title, quote=True)}</title>"
        html_doc = _insert_before_head_close(html_doc, tag + "\n")
    return html_doc


def _set_meta(html_doc, attr, key, content):
    """Removes EVERY existing <meta attr="key" ...> tag (any attribute
    order, any number of duplicates) and, when `content` is truthy,
    inserts exactly one fresh tag before </head> — so the result always
    has exactly one managed tag for this key when a value is set, and
    zero when it's absent, regardless of how many (if any) the baseline
    index.html started with. A falsy `content` leaves the key removed
    entirely, matching useSeo.js's own clear-when-absent behavior.
    """
    pattern = _meta_re(attr, key)
    html_doc = pattern.sub("", html_doc)
    if content:
        tag = f'<meta {attr}="{_escape(key, quote=True)}" content="{_escape(str(content), quote=True)}">'
        html_doc = _insert_before_head_close(html_doc, tag + "\n")
    return html_doc


def _set_canonical(html_doc, href):
    html_doc = _CANONICAL_RE.sub("", html_doc)
    if href:
        tag = f'<link rel="canonical" href="{_escape(href, quote=True)}">'
        html_doc = _insert_before_head_close(html_doc, tag + "\n")
    return html_doc


def _safe_json_ld(data):
    # Standard </script>-breakout guard: valid JSON permits an escaped
    # forward slash, and no browser's HTML tokenizer treats "<\/script"
    # as a real closing tag, so this is invisible to JSON.parse/any JSON
    # consumer while making it impossible for CMS text containing a
    # literal "</script>" (or "<!--") to terminate this <script> element
    # early or otherwise break out of it.
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def _structured_data_re(attr_name):
    return re.compile(rf"<script\b[^>]*{re.escape(attr_name)}[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)


def _set_structured_data(html_doc, attr_name, data):
    """Same dedup-then-insert shape as _set_meta/_set_canonical, but
    parametrized by the managed script's own data-*-structured-data
    attribute name so independent JSON-LD blocks (Article's own,
    site-wide WebSite+Organization, ...) can coexist on one page without
    colliding or needing their own copy of this logic. Article's own
    attribute name (data-article-structured-data) is unchanged from
    Phase 0 — existing tests depend on it.
    """
    html_doc = _structured_data_re(attr_name).sub("", html_doc)
    if data:
        tag = f'<script type="application/ld+json" {attr_name}="true">{_safe_json_ld(data)}</script>'
        html_doc = _insert_before_head_close(html_doc, tag + "\n")
    return html_doc


_IMAGE_PRELOAD_RE = re.compile(r'<link\b[^>]*data-lcp-image-preload="true"[^>]*>', re.IGNORECASE)


def _image_preload_candidates(media, preferred_variant=None):
    """Sorted-ascending, deduped-by-width (width, url) pairs built from a
    real Media's own generated MediaVariant rows — mirrors frontend/src/
    utils/media.js's resolveMediaImage() srcSet construction (same sort/
    dedupe/invalid-width-filter rules) so the preloaded candidate set
    matches what the browser will actually pick once the SPA mounts and
    renders the same image with a real srcSet. Returns (href, candidates)
    where `candidates` is `[]` when no generated variant has a valid
    width at all. `href` is picked in this order:
      1. `preferred_variant`'s own generated MediaVariant, if one exists
         with a valid public URL — this MUST be the same `variant` prop
         the matching frontend <img> for this route requests (see each
         call site's own comment), so the browser's early preload fetch
         and the SPA's later real <img> agree on which file to fetch;
      2. otherwise the widest valid generated candidate;
      3. otherwise Media.public_url, when no generated variant exists at
         all.
    Never the protected filesystem path (file_path) and never a
    protected resource-download URL — only Media/MediaVariant.public_url.
    """
    by_width = {}
    for variant in media.variants:
        if variant.public_url and variant.width and variant.width > 0:
            by_width[variant.width] = variant.public_url
    if not by_width:
        return media.public_url, []
    candidates = sorted(by_width.items())
    preferred = (preferred_variant and media.variant_url(preferred_variant)) or candidates[-1][1]
    return preferred, candidates


def _set_image_preload(html_doc, *, media, public_site_url, sizes, preferred_variant=None):
    """WSF SEO Phase 2C — the ONE managed <link rel=preload as=image> tag
    for this page's genuine LCP/hero image, same dedup-then-insert shape
    as _set_meta/_set_structured_data (strip every existing managed tag,
    then insert exactly one fresh tag when there's a real image to
    preload). Only ever called for a route whose frontend ALSO marks
    this same image `priority` — see render_article_shell and
    _render_entity_detail's _ENTITY_IMAGE_PRELOAD for exactly which
    routes that is. `sizes` should match that frontend <img>'s own
    `sizes` attribute closely, and `preferred_variant` that same <img>'s
    own `variant` prop, so the browser's preload candidate selection
    agrees with its later real image-element selection.
    """
    html_doc = _IMAGE_PRELOAD_RE.sub("", html_doc)
    if media is None:
        return html_doc
    href, candidates = _image_preload_candidates(media, preferred_variant=preferred_variant)
    href_url = _absolute_url(href, public_site_url)
    if not href_url:
        return html_doc
    attrs = [
        'rel="preload"',
        'as="image"',
        f'href="{_escape(href_url, quote=True)}"',
        'fetchpriority="high"',
        'data-lcp-image-preload="true"',
    ]
    if len(candidates) > 1:
        srcset_urls = [(w, _absolute_url(u, public_site_url)) for w, u in candidates]
        if all(u for _, u in srcset_urls):
            srcset = ", ".join(f"{_escape(u, quote=True)} {w}w" for w, u in srcset_urls)
            attrs.append(f'imagesrcset="{srcset}"')
            attrs.append(f'imagesizes="{_escape(sizes, quote=True)}"')
    tag = f"<link {' '.join(attrs)}>"
    return _insert_before_head_close(html_doc, tag + "\n")


# AI Search / GEO Phase 1B — the exact empty mount point Vite's
# index.html ships. Only this precise empty element is ever filled; if it
# isn't found exactly once (a changed template), the shell is returned
# untouched rather than risking a corrupted document.
_EMPTY_ROOT_RE = re.compile(r'<div id="root">\s*</div>')


# The public header's first paint (app/services/first_paint.py
# render_header): a mirror of Header.jsx built from the SAME public
# navigation payload, position:fixed OUTSIDE #root. The prerendered <main>
# reserves the header's height with a ::before block (rule below), so #root
# starts at y=0 both before and after React mounts; Header.jsx removes this
# element (and the rule) in a layout effect before React's first paint.
# Keep the two heights in sync with Header.jsx (h-16 / lg:h-[68px] + 1px).
_HEADER_RESERVE_STYLE = (
    "<style data-wsf-header-placeholder-style>#root>[data-wsf-prerender]::before"
    '{content:"";display:block;height:65px}'
    "@media (min-width:1024px){#root>[data-wsf-prerender]::before{height:69px}}</style>"
)


def _reserve_style():
    """The reserve rule above, carrying this request's CSP nonce so the
    policy can stay style-src 'self' + nonce (app/services/security_headers.py)."""
    from app.services.security_headers import csp_nonce

    nonce = csp_nonce()
    if not nonce:
        return _HEADER_RESERVE_STYLE
    return _HEADER_RESERVE_STYLE.replace("<style ", f'<style nonce="{nonce}" ', 1)


def _shell_payloads():
    """The public navigation/settings/footer bodies, exactly as their GET
    /public/* endpoints return them (one source of truth)."""
    from app.api.v1.public import public_navigation_payload, public_settings_payload
    from app.services.footer import build_public_footer

    return public_navigation_payload(), public_settings_payload(), build_public_footer()


def _header_placeholder_html(navigation=None):
    from flask import has_request_context, request

    from app.services.first_paint import render_header

    identity = get_site_identity_resolved()
    site_name = identity.get("site_name") or "Women Shaping Futures"
    logo = identity.get("logo")
    logo_url = (logo.variant_url("card") or logo.public_url) if logo is not None else None
    if navigation is None:
        navigation = _shell_payloads()[0]
    pathname = request.path if has_request_context() else "/"
    return _reserve_style() + render_header(navigation, logo_url=logo_url, site_name=site_name, pathname=pathname)


def _set_root_prerender(html_doc, inner_html):
    """Puts visible, semantic page content INSIDE the SPA's own #root
    (see app/services/prerender.py). main.jsx uses createRoot().render()
    — no hydration — so React simply replaces these children on its first
    commit: one copy of the content, never a second permanent one, and
    the same HTML for every visitor (no User-Agent branch).
    """
    if not inner_html or len(_EMPTY_ROOT_RE.findall(html_doc)) != 1:
        return html_doc
    from app.services.first_paint import render_noscript_nav

    navigation, _settings, footer = _shell_payloads()
    placeholder = _header_placeholder_html(navigation)
    inner_html = _with_noscript_nav(inner_html, render_noscript_nav(navigation))
    # SEO corrections (Dec 2026): the configured footer link groups, so the
    # pages only the footer links to (legal pages, About, Partnerships, ...)
    # are reachable through plain HTML anchors too. Same source as Footer.jsx.
    inner_html += render_footer_links(footer)
    return _EMPTY_ROOT_RE.sub(lambda _m: f'{placeholder}<div id="root">{inner_html}</div>', html_doc, count=1)


def _with_noscript_nav(inner_html, nav_html):
    """Puts the no-JS navigation just inside the prerendered <main> (after
    its header-height reserve), so it never shifts anything for visitors
    with JavaScript (a <noscript> body is not rendered then)."""
    if not nav_html:
        return inner_html
    match = re.match(r"(<main\b[^>]*>)", inner_html)
    return inner_html[: match.end()] + nav_html + inner_html[match.end():] if match else nav_html + inner_html


_BOOTSTRAP_RE_CACHE = {}


def _bootstrap_re(bootstrap_type):
    pattern = _BOOTSTRAP_RE_CACHE.get(bootstrap_type)
    if pattern is None:
        pattern = re.compile(
            rf'<script\b[^>]*data-wsf-bootstrap="{re.escape(bootstrap_type)}"[^>]*>.*?</script>',
            re.IGNORECASE | re.DOTALL,
        )
        _BOOTSTRAP_RE_CACHE[bootstrap_type] = pattern
    return pattern


def _redact_internal_media_fields(value):
    """WSF SEO Phase 2D — recursively strips `file_path`/`stored_filename`/
    `uploaded_by_id` from any dict that looks like a dumped Media row
    (identified structurally, by having both `public_url` and `file_path`
    keys — MediaSchema's own fixed signature — rather than by hand-listing
    every nesting path a Media reference could appear at across Article's
    nested author/co_authors/related_people/related_organizations/
    related_articles/sponsor_record). Applied only to the NEW bootstrap
    JSON this phase embeds in raw initial HTML — never changes what the
    live `public_article_schema()`-backed Article API or
    `HomepageModuleSchema`-backed `/public/homepage` API themselves
    return (those already include these columns today, via MediaSchema's
    own auto-dump; unchanged, pre-existing behavior, out of scope for this
    phase to alter). Everything else — public_url, alt_text, caption,
    credit, width, height, variants, id — is kept untouched.
    """
    if isinstance(value, dict):
        if "public_url" in value and "file_path" in value:
            value = {k: v for k, v in value.items() if k not in ("file_path", "stored_filename", "uploaded_by_id")}
        return {k: _redact_internal_media_fields(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_internal_media_fields(v) for v in value]
    return value


def _safe_public_article_payload(article):
    """The SAME dump `GET /api/v1/articles/{slug}` already returns an
    anonymous reader for this exact (published) Article — see
    `public_article_schema()`'s own docstring for exactly which fields
    that excludes (ai_editorial_notes, workflow metadata) — never a
    second, hand-built Article serializer. Only post-processing: redact
    any nested Media's internal filesystem/uploader columns before this
    reaches raw, crawlable HTML (see `_redact_internal_media_fields`).
    """
    return _redact_internal_media_fields(public_article_schema().dump(article))


def _safe_article_summary_payload(article):
    """WSF SEO Phase 2D correction — the homepage bootstrap's `leadArticle`
    only ever needs to render through HeroModule.jsx's own <ArticleCard
    variant="lead">, never the full Article detail page, so it should
    never carry the full Article body (`content`) or its detail-only
    nested relationships into raw initial HTML. `article_summary_schema()`
    (app/schemas/article.py) is the SAME lighter shape every public
    list/card endpoint already uses — excludes content/related_people/
    related_organizations/related_articles/co_authors/ai_editorial_notes/
    workflow fields, keeps everything an ArticleCard needs (id, slug,
    title, excerpt, hero_media, author, topics, publish_date,
    reading_time, ...). Never a hand-built second projection. Same Media
    redaction as `_safe_public_article_payload`. `render_article_shell`
    keeps using the FULL `_safe_public_article_payload` — ArticlePage
    needs the complete Article, this helper is ONLY for the homepage's
    lead-Article bootstrap.
    """
    return _redact_internal_media_fields(article_summary_schema().dump(article))


def _safe_homepage_modules_payload(modules, resolved=None):
    """The SAME dump `GET /api/v1/public/homepage` already returns —
    see `get_enabled_homepage_modules()`'s own docstring — with the same
    Media redaction as `_safe_public_article_payload`. `resolved` is the
    career_pathways/content_collection resolution, shared with the
    prerender so it is computed once per request.
    """
    from app.services.homepage import public_homepage_modules_payload

    return _redact_internal_media_fields(public_homepage_modules_payload(modules, resolved))


def _safe_public_person_payload(person):
    """GEO Phase 1B — the SAME PersonDetailSchema dump the public
    `GET /api/v1/people/{slug}` returns, narrowed for raw initial HTML:
    Media internals redacted; `organization_id` dropped (the nested
    `organization` preview is already null unless that Organization is
    published, but the bare FK id would still point at a draft one); and
    `series` replaced by a minimal {slug, name} list of PUBLISHED Series
    only, so an unpublished Series never reaches the page source.
    """
    payload = _redact_internal_media_fields(PersonDetailSchema().dump(person))
    payload.pop("organization_id", None)
    payload["series"] = [{"slug": s.slug, "name": s.name} for s in person.series if s.status == "published"]
    return payload


# AuthorProfilePage renders its portrait with MediaImage variant="card" and
# these `sizes`; the prerender <img> and the LCP preload use the same values
# so the browser fetches one file that React then reuses.
_AUTHOR_PORTRAIT_SIZES = "(min-width: 1024px) 300px, (min-width: 640px) 200px, 160px"


def _safe_public_author_payload(author):
    """The public Author detail page's data, embedded once for a hard load
    (frontend/src/pages/AuthorProfilePage.jsx reads it via readBootstrap):

      author    - the SAME public dump GET /api/v1/authors/{slug} returns an
                  anonymous visitor (user_id excluded; linked Person only when
                  published; published Topics only);
      authority - the same bounded public authority block that endpoint returns;
      articles/meta - page 1 of GET /api/v1/articles?author={slug} at the
                  page's own page size (published only, public taxonomy only).

    Media internals (file paths, uploader ids) are redacted like every other
    bootstrap, and nested bylines are slimmed to what the cards read (see
    _slim_bootstrap_bylines). Size trade-off: embedding the first article
    page costs roughly 1 kB per article summary but removes a second
    blocking API request on first load.
    """
    from app.schemas.people import AuthorDetailSchema
    from app.services.author_authority import author_article_first_page, author_authority
    from app.services.public_visibility import public_author_dump

    articles, meta = author_article_first_page(author)
    payload = {
        "author": public_author_dump(AuthorDetailSchema().dump(author), author),
        "authority": author_authority(author),
        "articles": articles,
        "meta": meta,
    }
    return _redact_internal_media_fields(_slim_bootstrap_bylines(payload))


_BYLINE_KEYS = ("id", "slug", "name", "role", "photo")


def _slim_byline(person):
    """A nested Author/instructor reduced to what the cards read
    (mapArticle/mapResource/mapInstructor: id, slug, name, role, photo)."""
    return {k: person.get(k) for k in _BYLINE_KEYS if k in person} if isinstance(person, dict) else person


def _slim_bootstrap_bylines(payload):
    """Every Article/Resource summary and Learning card repeats its full
    nested Author (bio, topics, SEO, ...) — about 2.5 kB each — though the
    page's cards only show a byline. Trim those nested people in the
    embedded copy only (the API responses are unchanged)."""
    for article in payload["articles"]:
        if isinstance(article, dict):
            article["author"] = _slim_byline(article.get("author"))
            if isinstance(article.get("co_authors"), list):
                article["co_authors"] = [_slim_byline(a) for a in article["co_authors"]]
    for resource in payload["authority"].get("resources") or []:
        if isinstance(resource, dict) and "author" in resource:
            resource["author"] = _slim_byline(resource["author"])
    for program in payload["authority"].get("learningPrograms") or []:
        if isinstance(program, dict):
            for key in ("primary_instructor", "primaryInstructor"):
                if key in program:
                    program[key] = _slim_byline(program[key])
            for key in ("co_instructors", "coInstructors"):
                if isinstance(program.get(key), list):
                    program[key] = [_slim_byline(a) for a in program[key]]
    return payload


def _author_portrait(author):
    media = author.photo
    if media is None:
        return None
    href, candidates = _image_preload_candidates(media, preferred_variant="card")
    if not href:
        return None
    srcset = ", ".join(f"{url} {width}w" for width, url in candidates) if len(candidates) > 1 else None
    return {"src": href, "srcset": srcset, "sizes": _AUTHOR_PORTRAIT_SIZES,
            "alt": media.alt_text or f"Portrait of {author.name}"}


def _set_bootstrap_data(html_doc, bootstrap_type, payload):
    """WSF SEO Phase 2D — embeds one small, non-executable
    `<script type="application/json" data-wsf-bootstrap="{type}">` tag
    carrying public-safe JSON the matching route's own first client-side
    fetch would otherwise have to make (see frontend/src/utils/
    bootstrap.js's readBootstrap(), which consumes this exactly once on
    a hard load and never on a later SPA navigation). Same dedup-then-
    insert shape as _set_structured_data/_set_image_preload: strips every
    existing tag for this `bootstrap_type` first, then inserts exactly
    one fresh tag when `payload` is given. Reuses `_safe_json_ld`'s own
    </script>-breakout-safe JSON encoding — it's generic byte-for-byte
    escaping, not specific to JSON-LD.
    """
    html_doc = _bootstrap_re(bootstrap_type).sub("", html_doc)
    if payload is None:
        return html_doc
    tag = f'<script type="application/json" data-wsf-bootstrap="{bootstrap_type}">{_safe_json_ld(payload)}</script>'
    return _insert_before_body_close(html_doc, tag + "\n")


def _read_index_html():
    # Read fresh on every call — never cached in a module-level variable
    # — so a newer frontend build is picked up immediately with no
    # backend restart or code change (see config.SPA_INDEX_PATH).
    path = current_app.config["SPA_INDEX_PATH"]
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _absolute_url(value, public_site_url):
    if not value:
        return None
    if re.match(r"^https?://", value, re.IGNORECASE):
        return value
    if value.startswith("/"):
        return f"{public_site_url.rstrip('/')}{value}"
    return None


_HTML_OPEN_RE = re.compile(r"<html\b[^>]*>", re.IGNORECASE)
_CORNERS_ATTR_RE = re.compile(r'\sdata-wsf-corners="[^"]*"')
_CONSENT_ATTR_RE = re.compile(r'\sdata-wsf-consent-version="[^"]*"')


def _set_appearance_attributes(html_doc):
    """Writes the saved Appearance preset onto <html> (e.g.
    data-wsf-corners="soft") so the very first paint already uses the
    right design tokens (frontend/src/index.css) and React's own update
    from /public/settings (frontend/src/utils/appearance.js) is a no-op.
    Only a value from the controlled enum ever reaches the markup."""
    try:
        corner_style = get_appearance()["corner_style"]
    except Exception:  # pragma: no cover - a settings read must never break page delivery
        db.session.rollback()
        corner_style = DEFAULT_CORNER_STYLE

    # The cookie-consent version too (validated to [A-Za-z0-9._-]), so the
    # consent boundary (frontend/src/utils/consent.js) knows it on first
    # load and a visitor's existing choice applies before settings arrive.
    try:
        consent_version = get_cookie_consent()["version"]
    except Exception:  # pragma: no cover - a settings read must never break page delivery
        db.session.rollback()
        consent_version = "1"
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,20}", consent_version or ""):
        consent_version = "1"

    def _replace(match):
        tag = _CONSENT_ATTR_RE.sub("", _CORNERS_ATTR_RE.sub("", match.group(0)))
        return f'{tag[:-1].rstrip()} data-wsf-corners="{corner_style}" data-wsf-consent-version="{consent_version}">'

    return _HTML_OPEN_RE.sub(_replace, html_doc, count=1)


def _set_shell_bootstrap(html_doc):
    """One-shot `data-wsf-bootstrap="shell"`: the public navigation,
    settings and footer, so the React store starts with them (store/
    index.js) and the header/footer/consent banner render their final
    content on React's first frame, with no startup API calls."""
    try:
        navigation, settings, footer = _shell_payloads()
    except Exception:  # pragma: no cover - a settings read must never break page delivery
        db.session.rollback()
        return html_doc
    return _set_bootstrap_data(html_doc, "shell", {"key": "shell", "data": {
        "navigation": navigation, "settings": settings, "footer": footer}})


def _html_response(html_doc, status=200):
    html_doc = _set_appearance_attributes(html_doc)
    html_doc = _set_shell_bootstrap(html_doc)
    response = Response(html_doc, status=status, mimetype="text/html")
    # Matches the Nginx template's own `location = /index.html` treatment
    # of this exact file — this is the same document, just with metadata
    # injected, so it must never be cached any more aggressively than the
    # static original already isn't.
    response.headers["Cache-Control"] = "no-cache"
    return response


def render_generic_shell():
    """The plain, unmodified built index.html — every SPA route that
    isn't one of the server-rendered routes below (including a slug/
    entity that's draft/scheduled/archived/unknown, where leaking even
    its existence would be wrong) gets exactly this, same as Nginx's own
    previous `try_files ... /index.html` fallback already did. Also what
    a legitimate, already-working route this phase deliberately didn't
    enhance (/admin/*, organizations/directory/learning/shop/newsletter-
    issue detail pages) keeps getting — never 404, never rewritten.
    """
    return _html_response(_read_index_html())


ADMIN_ROBOTS = "noindex, nofollow"


def render_admin_shell():
    """/admin and /admin/*: the same generic SPA shell (the React Studio
    still enforces sign-in and permissions; this is never access control),
    plus `noindex, nofollow` as a robots meta tag AND an X-Robots-Tag header,
    so a crawler that reaches an admin URL is told not to index it.
    robots.txt deliberately no longer blocks /admin/ (sitemap.py
    ROBOTS_DISALLOW_PATHS): a crawler must be able to fetch a URL to see
    its noindex."""
    response = _html_response(_set_meta(_read_index_html(), "name", "robots", ADMIN_ROBOTS))
    response.headers["X-Robots-Tag"] = ADMIN_ROBOTS
    return response


def _resolve_social_image(explicit_media, fallback_media, site_identity, public_site_url):
    """Three-tier social-image priority, shared by every server-rendered
    page: an explicit SEO-image override (Article and Person only — no
    other content type's frontend page distinguishes a separate "social
    share image" from its own primary image) -> the content's own primary
    image (hero/cover/logo/photo — `fallback_media`, already resolved to
    a Media row or None by the caller) -> the global Site Settings
    default image. Every other server-rendered page calls this with
    `explicit_media=None`, exactly matching what its own frontend
    useSeo() call does today (none of them reference `seo.ogImageMediaId`
    for their `image` prop — only ArticlePage/articleStructuredData.js
    and PersonProfilePage do).
    """
    if explicit_media is not None:
        return _absolute_url(explicit_media.public_url, public_site_url), explicit_media.alt_text or None
    if fallback_media is not None:
        return _absolute_url(fallback_media.public_url, public_site_url), fallback_media.alt_text or None
    default_image = site_identity.get("og_image")
    if default_image is not None:
        image_path = default_image.variant_url("large") or default_image.public_url
        return _absolute_url(image_path, public_site_url), None
    return None, None


def _explicit_seo_image_media(seo):
    media_id = (seo or {}).get("ogImageMediaId")
    return db.session.get(Media, media_id) if media_id else None


def _build_site_json_ld(site_identity, public_site_url):
    """Mirrors frontend/src/hooks/useSiteStructuredData.js's WebSite +
    Organization pair exactly (same two @types, same name/url/logo/
    sameAs fields, same "only real admin-configured values, nothing
    fabricated" rule) so the browser- and server-rendered shapes never
    drift apart. Rendered on every server-rendered page — homepage, list
    pages, the 8 entity-detail types, CMS Page routes, and (under its
    own data-site-structured-data attribute, alongside and never
    replacing the existing data-article-structured-data block) the
    Article shell too — see render_article_shell().
    """
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    data = [
        {"@context": "https://schema.org", "@type": "WebSite", "name": site_name, "url": public_site_url},
        {"@context": "https://schema.org", "@type": "Organization", "name": site_name, "url": public_site_url},
    ]
    logo = site_identity.get("logo")
    if logo is not None:
        logo_path = logo.variant_url("card") or logo.public_url
        logo_url = _absolute_url(logo_path, public_site_url)
        if logo_url:
            data[1]["logo"] = logo_url
    same_as = [link.url for link in get_visible_social_links() if link.url]
    if same_as:
        data[1]["sameAs"] = same_as
    return data


def _apply_base_seo(html_doc, *, title, description, canonical, robots, og_type, image_url, image_alt, site_name):
    """The one shared primitive every server-rendered page (Article
    included) builds its <head> from — title/description/robots/
    canonical/OG/Twitter. Structured data is applied separately by each
    caller (_set_structured_data), since which block(s) a page gets
    varies (Article's own JSON-LD; the site-wide WebSite+Organization
    block for everything else this phase covers; both possible on a
    single page without colliding).
    """
    html_doc = _set_title(html_doc, title)
    html_doc = _set_meta(html_doc, "name", "description", description)
    html_doc = _set_meta(html_doc, "name", "robots", robots)
    html_doc = _set_canonical(html_doc, canonical)
    html_doc = _set_meta(html_doc, "property", "og:title", title)
    html_doc = _set_meta(html_doc, "property", "og:description", description)
    html_doc = _set_meta(html_doc, "property", "og:url", canonical)
    html_doc = _set_meta(html_doc, "property", "og:type", og_type)
    html_doc = _set_meta(html_doc, "property", "og:site_name", site_name)
    html_doc = _set_meta(html_doc, "property", "og:image", image_url)
    html_doc = _set_meta(html_doc, "property", "og:image:alt", image_alt if image_url else None)
    html_doc = _set_meta(html_doc, "name", "twitter:card", "summary_large_image")
    html_doc = _set_meta(html_doc, "name", "twitter:title", title)
    html_doc = _set_meta(html_doc, "name", "twitter:description", description)
    html_doc = _set_meta(html_doc, "name", "twitter:image", image_url)
    html_doc = _set_meta(html_doc, "name", "twitter:image:alt", image_alt if image_url else None)
    return html_doc


def _build_article_json_ld(article, canonical_url, image_url, site_identity, public_site_url):
    """Same shape/semantics as frontend/src/utils/articleStructuredData.js's
    buildArticleStructuredData() — deliberately recomputes headline/
    description straight from the article rather than reusing the
    meta-tag description (which also falls back to the global SEO
    default): JSON-LD's description never gets that global fallback,
    exactly matching the frontend builder.
    """
    seo = article.seo or {}
    headline = seo.get("title") or article.title
    description = seo.get("description") or article.excerpt

    authors = [a for a in ([article.author] + list(article.co_authors or [])) if a is not None]
    author_base_url = f"{public_site_url.rstrip('/')}/authors"
    author_objs = [
        {"@type": "Person", "name": author.name, **({"url": f"{author_base_url}/{author.slug}"} if author.slug else {})}
        for author in authors
    ]

    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": headline,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical_url},
        "url": canonical_url,
    }
    if description:
        data["description"] = description
    if image_url:
        data["image"] = image_url
    if article.publish_date:
        data["datePublished"] = article.publish_date.isoformat()
    if article.updated_at:
        data["dateModified"] = article.updated_at.isoformat()
    if len(author_objs) == 1:
        data["author"] = author_objs[0]
    elif len(author_objs) > 1:
        data["author"] = author_objs

    publisher = {
        "@type": "Organization",
        "name": site_identity.get("site_name") or "Women Shaping Futures",
        "url": public_site_url,
    }
    logo = site_identity.get("logo")
    if logo is not None:
        # The generated `card` MediaVariant when one exists, falling back
        # to public_url when it doesn't — matches the frontend's own
        # resolveMediaImage() variant resolution for the site logo.
        logo_path = logo.variant_url("card") or logo.public_url
        logo_url = _absolute_url(logo_path, public_site_url)
        if logo_url:
            publisher["logo"] = {"@type": "ImageObject", "url": logo_url}
    data["publisher"] = publisher
    data.update(_article_entity_fields(article, public_site_url))

    return data


def _article_entity_fields(article, public_site_url):
    """AI Search / GEO Phase 3A — articleSection/keywords/about/mentions/
    citation, built ONLY from the article's own editorial relationships
    and editor-entered sources (never inferred from its text). Every
    related taxonomy term or entity must itself be public ("published"),
    so a draft/archived Person, Organization, Topic, Tag or Category never
    reaches JSON-LD. Mirrors frontend/src/utils/articleStructuredData.js's
    articleEntityFields() key-for-key and in the same order.
    """
    base = public_site_url.rstrip("/")
    fields = {}

    category = article.category if article.category is not None and article.category.status == "published" else None
    topics = [t for t in (article.topics or []) if t.status == "published"]
    tags = [t for t in (article.tags or []) if t.status == "published"]

    section = category.name if category is not None else (topics[0].name if topics else None)
    if section:
        fields["articleSection"] = section

    keywords, seen = [], set()
    for name in [t.name for t in topics] + [t.name for t in tags]:
        if name and name.lower() not in seen:
            seen.add(name.lower())
            keywords.append(name)
    if keywords:
        fields["keywords"] = ", ".join(keywords)

    about = [{"@type": "Thing", "name": t.name, "url": f"{base}/topics/{t.slug}"} for t in topics]
    if category is not None and category.name.lower() not in {t.name.lower() for t in topics}:
        about.append({"@type": "Thing", "name": category.name})
    if about:
        fields["about"] = about

    mentions = [
        {"@type": "Person", "name": p.name, "url": f"{base}/people/{p.slug}"}
        for p in (article.related_people or [])
        if p.status == "published"
    ] + [
        {"@type": "Organization", "name": o.name, "url": f"{base}/organizations/{o.slug}"}
        for o in (article.related_organizations or [])
        if o.status == "published"
    ]
    if mentions:
        fields["mentions"] = mentions

    citations = [_source_citation(source) for source in (article.sources or []) if isinstance(source, dict)]
    citations = [c for c in citations if c]
    if citations:
        fields["citation"] = citations
    return fields


def _source_citation(source):
    """One editor-entered source -> a schema.org CreativeWork. The source
    author's Person-vs-Organization nature is unknown, so it's a plain
    Thing; the editor-entered publisher is an Organization. `note` is
    reader context only and stays out of JSON-LD."""
    if not source.get("title") or not source.get("url"):
        return None
    citation = {"@type": "CreativeWork", "name": source["title"], "url": source["url"]}
    if source.get("author"):
        citation["author"] = {"@type": "Thing", "name": source["author"]}
    if source.get("publisher"):
        citation["publisher"] = {"@type": "Organization", "name": source["publisher"]}
    if source.get("publishedDate"):
        citation["datePublished"] = source["publishedDate"]
    return citation


def render_article_shell(article):
    """Builds the crawler-readable HTML for a published Article's flat
    /<slug> route. `article` must already be confirmed PUBLISHED by the
    caller (resolve_spa_response() below) — this function never checks
    status itself. UNCHANGED behavior from Phase 0 apart from two
    additive-only tags: the new og:site_name (_apply_base_seo), and the
    site-wide WebSite/Organization JSON-LD block every other server-
    rendered page gets too — added under its own data-site-structured-
    data attribute, alongside (never replacing) the Article's own
    data-article-structured-data block. Title/description/canonical/
    robots computation and the 3-tier image priority are unchanged.
    """
    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    seo = article.seo or {}

    title = seo.get("title") or article.title or site_identity.get("seo_default_title")
    meta_description = seo.get("description") or article.excerpt or site_identity.get("seo_default_description")
    canonical_url = seo.get("canonical") or f"{public_site_url.rstrip('/')}/{article.slug}"
    robots = seo.get("robots") or "index, follow"
    site_name = site_identity.get("site_name") or "Women Shaping Futures"

    explicit_media = _explicit_seo_image_media(seo)
    image_url, image_alt = _resolve_social_image(explicit_media, article.hero_media, site_identity, public_site_url)

    html_doc = _read_index_html()
    html_doc = _apply_base_seo(
        html_doc,
        title=title,
        description=meta_description,
        canonical=canonical_url,
        robots=robots,
        og_type="article",
        image_url=image_url,
        image_alt=image_alt,
        site_name=site_name,
    )

    structured_data = _build_article_json_ld(article, canonical_url, image_url, site_identity, public_site_url)
    html_doc = _set_structured_data(html_doc, "data-article-structured-data", structured_data)
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))

    # Fixed "Home > Stories > Article title" hierarchy regardless of
    # whether this article has a Topic — matches the visible
    # ArticlePage.jsx breadcrumb's "Stories" link target (/topics) when
    # there IS a topic; this phase doesn't add the extra per-topic
    # breadcrumb level ArticlePage.jsx's visible trail inserts in that
    # case, so it never has to fabricate/guess a topic that may not
    # exist. The Article's own JSON-LD above is unaffected either way.
    breadcrumb = _build_breadcrumb_json_ld(
        public_site_url,
        [("Stories", f"{public_site_url.rstrip('/')}/topics"), (article.title, canonical_url)],
    )
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)

    # WSF SEO Phase 2C — ArticlePage.jsx's hero is `priority` with
    # `variant="hero"` and `sizes="(min-width: 1120px) 1120px, 100vw"`
    # (see that component); mirrored here exactly so a browser can start
    # fetching the real LCP candidate before any JS/API round-trip
    # resolves it client-side. `article.hero_media` is None for an
    # article with no hero image, so this is a no-op (no preload tag) in
    # that case.
    html_doc = _set_image_preload(
        html_doc,
        media=article.hero_media,
        public_site_url=public_site_url,
        sizes="(min-width: 1120px) 1120px, 100vw",
        preferred_variant="hero",
    )

    # WSF SEO Phase 2D — ArticlePage.jsx's effect currently makes its OWN
    # fetchArticleBySlug(slug) call on a hard load, even though this same
    # Article row was already resolved right here a moment ago. Embedding
    # the exact same public_article_schema() dump this Article's own
    # public API would return (see _safe_public_article_payload) lets
    # readBootstrap('article', slug) on the client skip that first,
    # otherwise-duplicate request entirely — see utils/bootstrap.js and
    # ArticlePage.jsx's own effect. `key` is this Article's slug so a
    # mismatched/stale bootstrap (should never happen — this IS the
    # Article this exact request resolved to) is never consumed.
    article_payload = _safe_public_article_payload(article)
    # The page's recommendation blocks, chosen once here (current Article
    # reserved, first placement wins; services/article_recommendations.py).
    from app.services.article_recommendations import article_recommendations

    recommendations = _redact_internal_media_fields(article_recommendations(article)) if article.status == "published" else None
    html_doc = _set_bootstrap_data(html_doc, "article", {"key": article.slug, "data": article_payload,
                                                         "recommendations": recommendations})

    # AI Search / GEO Phase 1B — the Article's own title/byline/date and
    # editorial blocks as visible, semantic HTML inside #root, built from
    # that SAME public payload (see _set_root_prerender).
    html_doc = _set_root_prerender(html_doc, render_article_prerender(article_payload, recommendations))

    return _html_response(html_doc)


def _resolve_homepage_hero_preload(modules, lead_article):
    """WSF SEO Phase 2D — the ONE image, if any, HomePage.jsx's own Hero
    module would mark `priority` for this exact state, mirroring that
    frontend <MediaImage>'s own `variant`/`sizes` exactly so the browser's
    early preload fetch agrees with the real one:
      - a selected lead Article: HeroModule.jsx renders it through
        <ArticleCard variant="lead">, whose own hero <MediaImage> uses
        `variant="large"` / `sizes="(min-width: 1024px) 66vw, 100vw"` —
        see ArticleCard.jsx. The media is that Article's own hero_media,
        never anything from the HomepageModule row itself.
      - no lead Article, but a manual/editorial hero with its own
        `media`: HeroModule.jsx's manual branch uses `variant="hero"` /
        `sizes="(min-width: 1024px) 50vw, 100vw"` directly on
        `module.media`.
      - no "hero" module at all, a lead-Article hero whose Article has
        no hero_media, or a manual hero with no media: (None, None,
        None) — `_set_image_preload` already no-ops on `media=None`.
    Never a secondary/latest/featured-woman/series/partners image — this
    only ever looks at the homepage's one possible "hero" module.
    """
    hero = next((m for m in modules if m.type == "hero"), None)
    if hero is None:
        return None, None, None
    if lead_article is not None:
        return lead_article.hero_media, "large", "(min-width: 1024px) 66vw, 100vw"
    # Mirrors HeroModule.jsx's own guard exactly: with no lead Article,
    # it renders the manual branch (and therefore `module.media`) only
    # when `heading` is also set — `if (!module.heading) return null`
    # comes first. A `media` row with no `heading` renders nothing at
    # all client-side, so preloading it here would be preloading an
    # image the page never actually shows.
    if hero.heading and hero.media is not None:
        return hero.media, "hero", "(min-width: 1024px) 50vw, 100vw"
    return None, None, None


def render_homepage_shell():
    """The one page with its own dedicated Flask route (app/__init__.py's
    `spa_shell_root`) rather than reaching this module through
    resolve_spa_response() — there's no slug/entity to resolve, just the
    same hardcoded copy HomePage.jsx's own useSeo() call already uses,
    now also present before any JavaScript runs.

    WSF SEO Phase 2D adds two more things, both of them additive and
    both reusing the exact same query/schema HomePage.jsx's own first
    fetch (`GET /public/homepage`) already goes through — see
    get_enabled_homepage_modules()/resolve_hero_lead_article() in
    services/homepage.py:
      - a bootstrap script carrying those same enabled modules (public
        HomepageModuleSchema shape) plus, when the homepage's one
        possible "hero" module has a selected lead Article, that same
        Article's own `article_summary_schema()` dump — the lighter,
        card-oriented shape (no `content`, no detail-only nested
        relationships — see `_safe_article_summary_payload`), since all
        this ever needs to render is HeroModule.jsx's own <ArticleCard
        variant="lead">, never the full Article detail page — see
        frontend/src/store/index.js's preloadedState, which is what
        actually consumes this (not a component effect — the Redux
        store itself starts "already loaded" on a matching hard load,
        so HomePage never flashes its loading state at all);
      - a single LCP preload for whichever image the homepage's own
        frontend would otherwise mark `priority` for this exact hero
        state (a selected lead Article's hero_media, or a manual hero's
        own `media` — see _resolve_homepage_hero_preload's own
        docstring for exactly which `variant`/`sizes` each mirrors and
        why) — never any other module's image.
    """
    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    canonical = f"{public_site_url.rstrip('/')}/"
    title = "Women Shaping Futures — Stories, Opportunity & Growth for Women Worldwide"
    description = (
        "Women Shaping Futures is a global media and opportunity platform amplifying "
        "women’s stories and connecting women to jobs, mentorship, and growth."
    )
    image_url, image_alt = _resolve_social_image(None, None, site_identity, public_site_url)

    html_doc = _read_index_html()
    html_doc = _apply_base_seo(
        html_doc,
        title=title,
        description=description,
        canonical=canonical,
        robots="index, follow",
        og_type="website",
        image_url=image_url,
        image_alt=image_alt,
        site_name=site_name,
    )
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))

    modules = get_enabled_homepage_modules()
    from app.services.first_paint import render_homepage
    from app.services.homepage_editorial import public_homepage_payload

    # One ordered, de-duplicated resolution of every module (first placement
    # wins; services/editorial_selection.py). The bootstrap, the first paint
    # and React all use exactly this result.
    module_payloads, _selection = public_homepage_payload(modules)
    hero_payload = next((m for m in module_payloads if m.get("type") == "hero"), None)
    lead_card = ((hero_payload or {}).get("initial_data") or {}).get("lead")
    lead_article = db.session.get(Article, lead_card["id"]) if lead_card else None
    bootstrap_payload = {
        "modules": module_payloads,
        # The lead stays the exact public summary dump (HeroModule/store read it).
        "leadArticle": _safe_article_summary_payload(lead_article) if lead_article is not None else None,
    }
    html_doc = _set_bootstrap_data(html_doc, "homepage", bootstrap_payload)

    hero_media, preferred_variant, sizes = _resolve_homepage_hero_preload(modules, lead_article)
    html_doc = _set_image_preload(
        html_doc, media=hero_media, public_site_url=public_site_url, sizes=sizes, preferred_variant=preferred_variant
    )

    # AI Search / GEO Phase 3B3 — the configured homepage modules as
    # visible, crawlable HTML inside #root (same modules as the bootstrap).
    # The prerender is drawn from the SAME bootstrap payload React renders
    # its first frame from (services/first_paint.py mirrors the components).
    html_doc = _set_root_prerender(
        html_doc, render_homepage(module_payloads, bootstrap_payload["leadArticle"], site_name=site_name)
    )
    return _html_response(html_doc)


def _render_404_shell():
    """A genuinely unknown path, or a known entity-detail route whose
    slug doesn't resolve to anything publicly visible — see
    resolve_spa_response()'s docstring for exactly which cases reach
    here. Deliberately generic: never mentions which entity type or slug
    was requested, so a draft/private/non-public record's mere existence
    is never leaked through the 404 response either. The frontend's own
    NotFoundPage (unchanged, still reachable via React Router's `*`
    route) renders the same way regardless of this HTTP-layer change.
    """
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    html_doc = _read_index_html()
    html_doc = _apply_base_seo(
        html_doc,
        title="Page Not Found | Women Shaping Futures",
        description="The page you are looking for could not be found.",
        canonical=None,
        robots="noindex, follow",
        og_type="website",
        image_url=None,
        image_alt=None,
        site_name=site_name,
    )
    return _html_response(html_doc, status=404)


# --- Entity-detail resolution: each entity's lookup reuses that SAME
# entity's own existing public-visibility rule (the one its public API
# list/detail routes already enforce) rather than a new rule invented
# here — see each function's one-line docstring for which rule and
# where it's defined.


def _lookup_topic(slug):
    """Same filter as app/api/v1/taxonomy.py's public Topic detail route."""
    return Topic.query.filter_by(slug=slug, status="published").first()


def _lookup_series(slug):
    """Same filter as app/api/v1/taxonomy.py's public Series detail route."""
    return Series.query.filter_by(slug=slug, status="published").first()


def _lookup_person(slug):
    """Same status check as app/api/v1/people.py's public Person detail route."""
    person = Person.query.filter_by(slug=slug).first()
    return person if person is not None and person.status == "published" else None


def _lookup_author(slug):
    """Same status check as app/api/v1/authors.py's public Author detail
    route — Author uses "active" (not "published") as its live status.
    """
    author = Author.query.filter_by(slug=slug).first()
    return author if author is not None and author.status == "active" else None


def _lookup_opportunity(slug):
    """Same status check as app/api/v1/opportunities.py's public detail route."""
    opportunity = Opportunity.query.filter_by(slug=slug).first()
    # published or closed (a closed Opportunity keeps its URL, shown as closed).
    return opportunity if opportunity is not None and opportunity_is_reachable(opportunity) else None


def _lookup_job(slug):
    """app/services/job_access.py's is_job_publicly_visible() — the one
    rule the public list/detail routes and sitemap.py already share.
    """
    job = Job.query.filter_by(slug=slug).first()
    return job if job is not None and is_job_publicly_visible(job) else None


def _lookup_event(slug):
    """app/services/event_registrations.py's is_event_publicly_visible()
    — same shared rule sitemap.py already reuses.
    """
    event = Event.query.filter_by(slug=slug).first()
    return event if event is not None and is_event_publicly_visible(event) else None


def _lookup_resource(slug):
    """Resource.is_publicly_visible() — the one rule the public list/
    detail/access routes and sitemap.py already share.
    """
    resource = Resource.query.filter_by(slug=slug).first()
    return resource if resource is not None and resource.is_publicly_visible() else None


def _lookup_organization(slug):
    """Same status check as app/api/v1/organizations.py's public
    Organization detail route (and sitemap.py's _organization_entries).
    """
    organization = Organization.query.filter_by(slug=slug).first()
    return organization if organization is not None and organization.status == "published" else None


def _lookup_directory_listing(slug):
    """Same rule as app/api/v1/directory.py's DirectoryListingPublicDetail
    Resource: the URL slug is the linked Organization's slug, and both
    the listing AND its Organization must be "published" (sitemap.py's
    _directory_entries applies the identical pair of conditions).
    """
    organization = Organization.query.filter_by(slug=slug).first()
    if organization is None or organization.status != "published":
        return None
    listing = DirectoryListing.query.filter_by(organization_id=organization.id).first()
    return listing if listing is not None and listing.status == "published" else None


def _lookup_learning_program(slug):
    """Same filter as app/api/v1/learning.py's LearningProgramPublicDetail
    Resource. Only public catalog fields are ever read from the result
    (title/subtitle/short_description/seo/hero_media) — never the
    curriculum, which stays behind its own entitlement-checked endpoint.
    """
    return LearningProgram.query.filter_by(slug=slug, status="published").first()


def _lookup_product(slug):
    """Same status check as app/api/v1/products.py's ProductDetailResource
    — "unavailable" still has a real public detail page (sitemap.py's
    _product_entries lists both statuses too).
    """
    product = Product.query.filter_by(slug=slug).first()
    return product if product is not None and product.status in ("active", "unavailable") else None


def _lookup_newsletter_issue(slug):
    """Same status check as app/api/v1/newsletter.py's NewsletterIssue
    DetailResource for an anonymous reader: only a "sent" issue is part
    of the public archive.
    """
    issue = NewsletterIssue.query.filter_by(slug=slug).first()
    return issue if issue is not None and issue.status == "sent" else None


# --- Per-entity metadata builders. Each mirrors that entity's OWN
# frontend useSeo() fallback chain exactly (seo.<field> || generated),
# using the same generated-fallback wording the frontend already shows
# today — see this task's implementation notes for the exact file:line
# each one was read from. None of these pass an explicit SEO-image
# override (see _resolve_social_image's docstring): every one of these
# frontend pages already uses its own primary image (logo/cover/photo)
# directly, never a separate `seo.ogImageMediaId` — except Person, whose
# PersonProfilePage prefers seo.ogImageMediaId over the portrait.


def _topic_meta(topic, public_site_url, site_identity):
    seo = topic.seo or {}
    image_url, image_alt = _resolve_social_image(None, topic.hero_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{topic.name} | Women Shaping Futures",
        "description": seo.get("description") or topic.description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/topics/{topic.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _series_meta(series, public_site_url, site_identity):
    seo = series.seo or {}
    image_url, image_alt = _resolve_social_image(None, series.cover_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{series.name} | Women Shaping Futures",
        "description": seo.get("description") or series.description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/series/{series.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _person_meta(person, public_site_url, site_identity):
    seo = person.seo or {}
    explicit_media = _explicit_seo_image_media(seo)
    image_url, image_alt = _resolve_social_image(explicit_media, person.photo, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{person.name} | Women Shaping Futures",
        "description": seo.get("description") or person.short_bio,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/people/{person.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _author_meta(author, public_site_url, site_identity):
    seo = author.seo or {}
    image_url, image_alt = _resolve_social_image(None, author.photo, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{author.name} | Women Shaping Futures",
        "description": seo.get("description") or author.short_bio,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/authors/{author.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _opportunity_meta(opportunity, public_site_url, site_identity):
    seo = opportunity.seo or {}
    image_url, image_alt = _resolve_social_image(None, opportunity.logo, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{opportunity.title} | Women Shaping Futures Opportunities",
        "description": seo.get("description") or opportunity.short_description or opportunity.eligibility,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/opportunities/{opportunity.slug}",
        # A closed Opportunity stays reachable for the record but should not
        # rank, unless an editor overrides seo.robots (same rule as Jobs).
        "robots": seo.get("robots") or ("noindex, follow" if opportunity_state(opportunity) == "closed" else "index, follow"),
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _job_meta(job, public_site_url, site_identity):
    seo = job.seo or {}
    image_url, image_alt = _resolve_social_image(None, job.logo, site_identity, public_site_url)
    # Matches JobDetailPage.jsx exactly: expired/closed listings stay
    # reachable for record but shouldn't rank, unless an editor
    # explicitly overrides seo.robots.
    is_closed = not is_job_application_open(job)
    return {
        "title": seo.get("title") or f"{job.title} at {job.company_name} | Women Shaping Futures Jobs",
        "description": seo.get("description") or job.short_description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/jobs/{job.slug}",
        "robots": seo.get("robots") or ("noindex, follow" if is_closed else "index, follow"),
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _event_meta(event, public_site_url, site_identity):
    seo = event.seo or {}
    image_url, image_alt = _resolve_social_image(None, event.cover_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{event.title} | Women Shaping Futures Events",
        "description": seo.get("description") or event.short_description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/events/{event.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _resource_meta(resource, public_site_url, site_identity):
    seo = resource.seo or {}
    image_url, image_alt = _resolve_social_image(None, resource.cover_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{resource.name} | Women Shaping Futures Resources",
        "description": seo.get("description") or resource.short_description or resource.name,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/resources/{resource.slug}",
        # Deliberately no computed robots fallback (matches
        # ResourceDetailPage.jsx exactly) — a Premium/Circle-gated
        # resource's own MARKETING page stays indexable even though its
        # download is gated; only an explicit seo.robots overrides this.
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _organization_meta(organization, public_site_url, site_identity):
    """Mirrors OrganizationDetailPage.jsx's useSeo() — logo as image."""
    seo = organization.seo or {}
    image_url, image_alt = _resolve_social_image(None, organization.logo, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{organization.name} | Women Shaping Futures",
        "description": seo.get("description") or organization.short_description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/organizations/{organization.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _directory_meta(listing, public_site_url, site_identity):
    """Mirrors DirectoryProfilePage.jsx's useSeo() — the listing's own
    seo JSON, then service_summary, then the Organization's short
    description; the Organization's logo as image.
    """
    organization = listing.organization
    seo = listing.seo or {}
    image_url, image_alt = _resolve_social_image(None, organization.logo, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{organization.name} | Business & Professional Directory | Women Shaping Futures",
        "description": seo.get("description") or listing.service_summary or organization.short_description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/directory/{organization.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _learning_program_meta(program, public_site_url, site_identity):
    """Mirrors LearningProgramDetailPage.jsx's useSeo(), which passes no
    `robots` (so seo.robots is deliberately not honored here either).
    """
    seo = program.seo or {}
    image_url, image_alt = _resolve_social_image(None, program.hero_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{program.title} | Women Shaping Futures Learning",
        "description": seo.get("description") or program.short_description or program.subtitle or program.title,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/learning/{program.slug}",
        "robots": "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _product_meta(product, public_site_url, site_identity):
    """Mirrors ProductDetailPage.jsx's useSeo() — cover image only."""
    seo = product.seo or {}
    image_url, image_alt = _resolve_social_image(None, product.cover_media, site_identity, public_site_url)
    return {
        "title": seo.get("title") or f"{product.name} | Women Shaping Futures Shop",
        "description": seo.get("description") or product.short_description,
        "canonical": seo.get("canonical") or f"{public_site_url.rstrip('/')}/shop/{product.slug}",
        "robots": seo.get("robots") or "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _newsletter_issue_meta(issue, public_site_url, site_identity):
    """Mirrors NewsletterIssuePage.jsx's useSeo(), which has no per-issue
    SEO override at all — subject-based title, preheader/summary/subject
    description, fixed canonical, cover image. Only public archive fields
    are read (never audience filters, provider IDs, or send stats).
    """
    image_url, image_alt = _resolve_social_image(None, issue.cover_media, site_identity, public_site_url)
    return {
        "title": f"{issue.subject} | WSF Weekly Archive",
        "description": issue.preheader or issue.summary or issue.subject,
        "canonical": f"{public_site_url.rstrip('/')}/newsletter/{issue.slug}",
        "robots": "index, follow",
        "image_url": image_url,
        "image_alt": image_alt,
    }


def _build_breadcrumb_json_ld(public_site_url, crumbs):
    """Server-rendered schema.org BreadcrumbList — WSF SEO Phase 2A.
    Always anchored at Home (position 1, the site root); `crumbs` is the
    ordered list of (name, absolute_url) pairs for every crumb AFTER
    Home, including the current page's own crumb (using that page's own
    canonical URL, so the trail always ends on the exact address the
    page itself canonicalizes to). Positions are always contiguous
    starting at 1. The hierarchy for each route this phase covers
    mirrors that page's own EXISTING visible <Breadcrumb items=...> —
    see each call site — never a level invented here that isn't already
    shown there.
    """
    items = [{"@type": "ListItem", "position": 1, "name": "Home", "item": f"{public_site_url.rstrip('/')}/"}]
    for position, (name, url) in enumerate(crumbs, start=2):
        items.append({"@type": "ListItem", "position": position, "name": name, "item": url})
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}


_JOB_EMPLOYMENT_TYPE_SCHEMA = {
    "Full-time": "FULL_TIME",
    "Part-time": "PART_TIME",
    "Contract": "CONTRACTOR",
    "Temporary": "TEMPORARY",
    "Internship": "INTERN",
}


def _build_job_json_ld(job, canonical_url, public_site_url, site_name):
    """The one JobPosting builder (app/services/job_structured_data.py),
    shared with the public job API so the server-rendered markup and the
    React page's markup are identical. Only called for a job _lookup_job
    already confirmed publicly visible; returns None for a closed job."""
    from app.services.job_structured_data import build_job_posting

    return build_job_posting(job, public_site_url)


_EVENT_ATTENDANCE_MODE = {
    "in-person": "https://schema.org/OfflineEventAttendanceMode",
    "virtual": "https://schema.org/OnlineEventAttendanceMode",
    "hybrid": "https://schema.org/MixedEventAttendanceMode",
}


def _build_event_json_ld(event, canonical_url, public_site_url, site_name):
    """Mirrors frontend/src/pages/EventDetailPage.jsx's
    useEventStructuredData field-for-field, including its `offers.price`
    semantics. The Event model has no separate "this event is free"
    flag — a ticket_price that was simply never entered is treated as
    free by convention, the SAME rule the public API already applies
    (EventSchema.get_is_free: `not event.ticket_price` — see
    app/schemas/opportunity.py), so free here means `price: "0"`, never
    a fabricated priceCurrency when no currency was ever configured. A
    real ticket_price only ever gets a price when a real currency is
    also on file — see the frontend hook for the identical rule; the
    two must stay in lockstep or hydration overwrites this SSR offer
    with a disagreeing one.
    """
    data = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": event.title,
        "description": event.short_description or event.title,
    }
    if event.cover_media is not None:
        image_url = _absolute_url(event.cover_media.public_url, public_site_url)
        if image_url:
            data["image"] = image_url

    data["startDate"] = f"{event.date.isoformat()}T{event.start_time.isoformat()}" if event.start_time else event.date.isoformat()
    if event.end_time:
        end_date_val = event.end_date or event.date
        data["endDate"] = f"{end_date_val.isoformat()}T{event.end_time.isoformat()}"
    elif event.end_date:
        data["endDate"] = event.end_date.isoformat()

    if event.status == "cancelled":
        data["eventStatus"] = "https://schema.org/EventCancelled"
    elif event.status == "postponed":
        data["eventStatus"] = "https://schema.org/EventPostponed"
    else:
        data["eventStatus"] = "https://schema.org/EventScheduled"

    if event.format and event.format in _EVENT_ATTENDANCE_MODE:
        data["eventAttendanceMode"] = _EVENT_ATTENDANCE_MODE[event.format]

    # Linked organizer only when published — same as the public Event
    # payload EventDetailPage builds its JSON-LD from (public_visibility).
    organizer_name = event.organizer.name if is_public_organization(event.organizer) else (event.organizer_name or site_name)
    data["organizer"] = {"@type": "Organization", "name": organizer_name}

    if event.format == "virtual":
        # Never the private virtual_link — the canonical page URL, same
        # as the frontend hook, regardless of virtual_link_public.
        data["location"] = {"@type": "VirtualLocation", "url": canonical_url}
    else:
        address = {"@type": "PostalAddress"}
        if event.address:
            address["streetAddress"] = event.address
        if event.city:
            address["addressLocality"] = event.city
        elif event.location:
            address["addressLocality"] = event.location
        if event.country:
            address["addressCountry"] = event.country.code
        place = {"@type": "Place", "address": address}
        if event.venue:
            place["name"] = event.venue
        data["location"] = place

    if event.registration_url:
        offer = {
            "@type": "Offer",
            "url": event.registration_url,
            "availability": "https://schema.org/SoldOut" if event.sold_out else "https://schema.org/InStock",
        }
        if not event.ticket_price:
            offer["price"] = "0"
            if event.currency:
                offer["priceCurrency"] = event.currency
        elif event.currency:
            offer["price"] = event.ticket_price
            offer["priceCurrency"] = event.currency
        data["offers"] = offer

    speakers = [
        {"@type": "Person", "name": (s.person.name if is_public_person(s.person) else s.name)} for s in (event.speakers or [])
    ]
    speakers = [p for p in speakers if p["name"]]
    if speakers:
        data["performer"] = speakers

    return data


def _build_resource_json_ld(resource, canonical_url, public_site_url, site_name):
    """Mirrors frontend/src/pages/ResourceDetailPage.jsx's
    useResourceStructuredData field-for-field. The @type branch checks
    `resource.type == "Video Resource"` — the Resource model's actual
    content-type field (see RESOURCE_TYPES in app/models/resource.py) —
    never `access_type` (the delivery/gating mechanism: direct_download/
    email_gate/member_only/circle_only/premium/external_link), which has
    no "video" value at all and was the wrong field checked here and on
    the frontend hook before this correction. Never references
    file_url/external_url/protected_file_path/download tokens/purchase
    IDs/member IDs — same safe fields the frontend hook already limits
    itself to.
    """
    data = {
        "@context": "https://schema.org",
        "@type": "VideoObject" if resource.type == "Video Resource" else "DigitalDocument",
        "name": resource.name,
        "description": resource.short_description or resource.name,
        "url": canonical_url,
    }
    if resource.cover_media is not None:
        image_url = _absolute_url(resource.cover_media.public_url, public_site_url)
        if image_url:
            data["image"] = image_url

    if is_public_author(resource.author) and resource.author.name:
        data["author"] = {"@type": "Person", "name": resource.author.name}
    elif resource.author_name:
        data["author"] = {"@type": "Organization", "name": resource.author_name}

    data["publisher"] = {"@type": "Organization", "name": site_name}

    # A zero-price Offer is only truthful for a resource that's openly
    # available for the taking. member_only/circle_only gate on
    # something real (an account, a paid Circle membership) rather than
    # a price, so neither gets an Offer — omitted entirely rather than
    # falsely advertised as free/InStock. premium has a real,
    # purchasable price and gets its own real Offer instead.
    if resource.access_type in ("direct_download", "email_gate", "external_link"):
        data["offers"] = {
            "@type": "Offer",
            "price": 0,
            "priceCurrency": resource.currency or "KES",
            "availability": "https://schema.org/InStock",
        }
    elif resource.access_type == "premium":
        # Checkout Phase 1: the Offer is the public default-currency price
        # option (exact decimal string from minor units — no float), the
        # same one ResourceDetailPage.jsx preselects; no Offer when the
        # Resource has no enabled price.
        from app.services.payment_providers import TRANSACTION_RESOURCE_PURCHASE
        from app.services.pricing import public_pricing_payload

        pricing = public_pricing_payload(resource, TRANSACTION_RESOURCE_PURCHASE)
        offer = next((p for p in pricing["prices"] if p["currency"] == pricing["defaultCurrency"]), None)
        if offer:
            data["offers"] = {
                "@type": "Offer",
                "price": offer["amount"],
                "priceCurrency": offer["currency"],
                "availability": "https://schema.org/InStock",
                "url": canonical_url,
            }

    return data


def _social_same_as(entity):
    """Shared by Person/Author — identical sameAs derivation as
    frontend/src/utils/profileStructuredData.js's profileSameAs(): the real
    website plus LinkedIn/Twitter/Instagram profile URLs built from the
    stored handle, only when actually present, deduplicated. Identity URLs
    only — editorial sources/references never go here (see subjectOf)."""
    social = entity.social or {}
    candidates = [
        entity.website,
        f"https://linkedin.com/in/{social['linkedin']}" if social.get("linkedin") else None,
        f"https://twitter.com/{social['twitter']}" if social.get("twitter") else None,
        f"https://instagram.com/{social['instagram']}" if social.get("instagram") else None,
    ]
    return _dedupe([url for url in candidates if url])


def _dedupe(values, key=lambda v: v):
    seen, out = set(), []
    for value in values:
        k = key(value)
        if k not in seen:
            seen.add(k)
            out.append(value)
    return out


def _clean_strings(values):
    """Non-empty trimmed strings, case-insensitively deduplicated (first
    spelling kept) — mirrors profileStructuredData.js's cleanStrings()."""
    strings = [v.strip() for v in (values or []) if isinstance(v, str) and v.strip()]
    return _dedupe(strings, key=str.lower)


def _profile_subject_of(sources):
    """GEO Phase 4A — a profile's editor-entered sources & references as
    schema.org `subjectOf` CreativeWorks (same per-source shape as an
    Article's `citation`; `note` stays out). Works ABOUT the person, never
    claimed as WSF's own and never treated as identity (not sameAs)."""
    works = [_source_citation(source) for source in (sources or []) if isinstance(source, dict)]
    return [w for w in works if w]


def _profile_credentials(credentials):
    """GEO Phase 4B — editor-entered credentials as schema.org
    EducationalOccupationalCredential (`hasCredential`). category ->
    credentialCategory, issuer -> recognizedBy Organization, url -> url;
    `note` is reader context only and stays out. Mirrors
    profileStructuredData.js's profileCredentials(). Never a verification
    claim, and never sameAs/subjectOf/alumniOf."""
    out = []
    for credential in credentials or []:
        if not isinstance(credential, dict) or not credential.get("name"):
            continue
        item = {"@type": "EducationalOccupationalCredential", "name": credential["name"]}
        if credential.get("category"):
            item["credentialCategory"] = credential["category"]
        if credential.get("issuer"):
            item["recognizedBy"] = {"@type": "Organization", "name": credential["issuer"]}
        if credential.get("url"):
            item["url"] = credential["url"]
        out.append(item)
    return out


def _build_person_json_ld(person, canonical_url, public_site_url, site_name):
    """Mirrors frontend/src/utils/profileStructuredData.js's
    buildPersonStructuredData() key-for-key. Built only from stored,
    public facts — never an inferred employer, award or credential, and
    never email or any internal account/role ID.
    """
    base = public_site_url.rstrip("/")
    data = {"@context": "https://schema.org", "@type": "Person", "name": person.name, "url": canonical_url}
    if person.title:
        data["jobTitle"] = person.title
    # Only a PUBLISHED Organization — the same rule PersonSchema.
    # get_organization applies, so a draft/archived Organization's name
    # never reaches raw HTML through this JSON-LD either.
    org = person.organization
    if org is not None and org.status == "published" and org.name:
        data["worksFor"] = {"@type": "Organization", "name": org.name, "url": f"{base}/organizations/{org.slug}"}
    if person.photo is not None:
        image_url = _absolute_url(person.photo.public_url, public_site_url)
        if image_url:
            data["image"] = image_url
    same_as = _social_same_as(person)
    if same_as:
        data["sameAs"] = same_as
    knows_about = _clean_strings(person.expertise)
    if knows_about:
        data["knowsAbout"] = knows_about
    from app.services.person_evidence import public_entries

    awards = [a["name"] for a in public_entries("awards", person.awards)]
    if awards:
        data["award"] = awards
    credentials = _profile_credentials(person.credentials)
    if credentials:
        data["hasCredential"] = credentials
    subject_of = _profile_subject_of(person.sources)
    if subject_of:
        data["subjectOf"] = subject_of
    return data


def _build_author_json_ld(author, canonical_url, public_site_url, site_name):
    """GEO Phase 4B — an Author page is a schema.org ProfilePage whose
    mainEntity is that Author's Person identity (WSF's own contributor
    profile; editorial Person subjects stay plain Person). Mirrors
    frontend/src/utils/profileStructuredData.js's
    buildAuthorProfilePageStructuredData() key-for-key. dateCreated/
    dateModified are the Author record's own real timestamps. No employer,
    award, alumniOf or affiliation is inferred; never email, user_id or
    any internal account/role data.
    """
    base = public_site_url.rstrip("/")
    person = {"@id": f"{canonical_url}#author", "@type": "Person", "name": author.name, "url": canonical_url}
    if author.short_bio and author.short_bio.strip():
        person["description"] = author.short_bio.strip()
    if author.role:
        person["jobTitle"] = author.role
    if author.photo is not None:
        image_url = _absolute_url(author.photo.public_url, public_site_url)
        if image_url:
            person["image"] = image_url
    same_as = _social_same_as(author)
    if same_as:
        person["sameAs"] = same_as
    # Published Topics (linked Things) first, then legacy freeform
    # expertise as Text — one entry per name, case-insensitively.
    topics = [t for t in (author.topics or []) if t.status == "published" and t.name]
    knows_about = [{"@type": "Thing", "name": t.name, "url": f"{base}/topics/{t.slug}"} for t in topics]
    knows_about += _clean_strings(author.expertise)
    knows_about = _dedupe(knows_about, key=lambda v: (v["name"] if isinstance(v, dict) else v).strip().lower())
    if knows_about:
        person["knowsAbout"] = knows_about
    credentials = _profile_credentials(author.credentials)
    if credentials:
        person["hasCredential"] = credentials
    subject_of = _profile_subject_of(author.sources)
    if subject_of:
        person["subjectOf"] = subject_of

    data = {"@context": "https://schema.org", "@type": "ProfilePage"}
    # Same serialization the Author API uses (marshmallow DateTime ->
    # isoformat()), so the client builder emits the identical string.
    if author.created_at is not None:
        data["dateCreated"] = author.created_at.isoformat()
    if author.updated_at is not None:
        data["dateModified"] = author.updated_at.isoformat()
    data["mainEntity"] = person
    return data


def _build_organization_json_ld(organization, canonical_url, public_site_url, site_name):
    """Mirrors OrganizationDetailPage.jsx's useOrgStructuredData
    field-for-field (name/url/website-as-sameAs/logo/foundingDate) —
    never an inferred business fact.
    """
    data = {"@context": "https://schema.org", "@type": "Organization", "name": organization.name, "url": canonical_url}
    if organization.website:
        data["sameAs"] = [organization.website]
    if organization.logo is not None:
        logo_url = _absolute_url(organization.logo.public_url, public_site_url)
        if logo_url:
            data["logo"] = logo_url
    if organization.founded_year:
        data["foundingDate"] = str(organization.founded_year)
    return data


def _build_directory_json_ld(listing, canonical_url, public_site_url, site_name):
    """Mirrors DirectoryProfilePage.jsx's useDirectoryStructuredData —
    the same Organization shape plus the listing's service_summary as
    description. Never LocalBusiness, never admin/review/verification
    fields.
    """
    data = _build_organization_json_ld(listing.organization, canonical_url, public_site_url, site_name)
    if listing.service_summary:
        data["description"] = listing.service_summary
    return data


def _build_product_json_ld(product, canonical_url, public_site_url, site_name):
    """Mirrors ProductDetailPage.jsx's useProductStructuredData. An Offer
    only when price_visible (the public API strips price fields
    otherwise, so the client never has one either); availability uses
    the same ProductSchema.get_is_available the API returns. Never
    reads orders, inventory counts, shipping notes, or download files.
    """
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": product.name,
        "description": product.short_description or product.name,
    }
    if product.cover_media is not None:
        image_url = _absolute_url(product.cover_media.public_url, public_site_url)
        if image_url:
            data["image"] = image_url
    if product.sku:
        data["sku"] = product.sku
    if product.category is not None and product.category.name:
        data["category"] = product.category.name
    data["url"] = canonical_url
    if product.price_visible:
        is_available = ProductSchema().get_is_available(product)
        data["offers"] = {
            "@type": "Offer",
            "url": product.purchase_url or canonical_url,
            "price": product.sale_price if product.sale_price is not None else product.price,
            "priceCurrency": product.currency or "KES",
            "availability": "https://schema.org/InStock" if is_available else "https://schema.org/OutOfStock",
        }
    return data


def _product_primary_media(product):
    """The image ProductDetailPage.jsx renders first (and `priority`):
    its gallery starts with cover_media, then the ordered extra images.
    """
    if product.cover_media is not None:
        return product.cover_media
    for image in product.images:
        if image.media is not None:
            return image.media
    return None


# Maps each in-scope entity-detail URL prefix (/<prefix>/<slug>) to its
# (lookup, metadata-builder, breadcrumb section label, display-name
# getter) tuple — all 13 public two-segment detail routes (the last five,
# organizations/directory/learning/shop/newsletter, added by AI Search /
# GEO Phase 1A). The breadcrumb section label doubles as that section's own path segment
# (f"/{prefix}") — see _render_entity_detail.
_ENTITY_DETAIL_PREFIXES = {
    "topics": (_lookup_topic, _topic_meta, "Topics", lambda e: e.name),
    "series": (_lookup_series, _series_meta, "Series", lambda e: e.name),
    "people": (_lookup_person, _person_meta, "People", lambda e: e.name),
    "authors": (_lookup_author, _author_meta, "Authors", lambda e: e.name),
    "opportunities": (_lookup_opportunity, _opportunity_meta, "Opportunities", lambda e: e.title),
    "jobs": (_lookup_job, _job_meta, "Jobs", lambda e: e.title),
    "resources": (_lookup_resource, _resource_meta, "Resources", lambda e: e.name),
    "events": (_lookup_event, _event_meta, "Events", lambda e: e.title),
    "organizations": (_lookup_organization, _organization_meta, "Organizations", lambda e: e.name),
    "directory": (_lookup_directory_listing, _directory_meta, "Directory", lambda e: e.organization.name),
    "learning": (_lookup_learning_program, _learning_program_meta, "Learning", lambda e: e.title),
    "shop": (_lookup_product, _product_meta, "Shop", lambda e: e.name),
    "newsletter": (_lookup_newsletter_issue, _newsletter_issue_meta, "Newsletter", lambda e: e.subject),
}

# WSF SEO Phase 2B — maps each nested entity-detail route prefix to the
# matching EntityRedirect.entity_type value (see
# app/models/entity_redirect.py's own docstring for why entity_type is
# the singular noun, not this plural URL segment). Used only by
# _render_entity_detail's redirect fallback below, once the live-entity
# lookup at that exact slug has already missed — the live route always
# wins over stale redirect history.
_ENTITY_TYPE_BY_PREFIX = {
    "topics": "topic",
    "series": "series",
    "people": "person",
    "authors": "author",
    "opportunities": "opportunity",
    "jobs": "job",
    "resources": "resource",
    "events": "event",
    # organizations/directory/learning/shop/newsletter have no slug
    # redirect history (EntityRedirect isn't written for them), so a
    # missed lookup there is simply a 404 — see _render_entity_detail.
}

# The entity-detail prefixes that additionally get their OWN
# entity-specific JSON-LD (mirroring that entity's existing frontend
# structured-data hook — see each builder's own docstring), under the
# SAME data-*-structured-data attribute name that entity's existing
# client-side hook already looks for (JobDetailPage.jsx et al.) — so the
# existing client hook finds and reuses this server-rendered tag rather
# than appending a duplicate, with no change needed to any of those 5
# hooks themselves (useBreadcrumbStructuredData, which every one of
# these detail pages also now calls, is a separate, shared hook — see
# frontend/src/hooks/useBreadcrumbStructuredData.js).
# Topic/Series/Opportunity get BreadcrumbList only (see section 9 of the
# implementation task) — deliberately absent from this second dict.
def _build_course_json_ld(program, canonical, public_site_url, site_name):
    """schema.org Course for a published WSF Learning program — accurate
    facts only: name, description, URL, provider (WSF, or the published
    partner Organization), level, skills it teaches, free access, and an
    online self-paced instance with a workload only when lesson durations
    are actually set. No ratings, prices, credentials or accreditation."""
    from app.services.learning_catalog import program_stats

    partner = program.provider_organization
    provider_name = partner.name if partner is not None and partner.status == "published" else site_name
    data = {
        "@context": "https://schema.org",
        "@type": "Course",
        "name": program.title,
        "description": program.short_description or program.subtitle or program.title,
        "url": canonical,
        "provider": {"@type": "Organization", "name": provider_name},
    }
    if program.difficulty_level and program.difficulty_level != "all_levels":
        data["educationalLevel"] = program.difficulty_level.replace("_", " ").title()
    if program.skills:
        data["teaches"] = [s for s in program.skills if s]
    if program.access_type == "free":
        data["isAccessibleForFree"] = True
    if program.delivery_mode == "self_paced":
        instance = {"@type": "CourseInstance", "courseMode": "Online"}
        minutes = program_stats(program).get("totalMinutes")
        if minutes:
            instance["courseWorkload"] = f"PT{int(minutes)}M"
        data["hasCourseInstance"] = [instance]
    return data


_ENTITY_STRUCTURED_DATA_BUILDERS = {
    "learning": ("data-course-structured-data", _build_course_json_ld),
    "jobs": ("data-job-structured-data", _build_job_json_ld),
    "events": ("data-event-structured-data", _build_event_json_ld),
    "resources": ("data-resource-structured-data", _build_resource_json_ld),
    "people": ("data-person-structured-data", _build_person_json_ld),
    "authors": ("data-author-structured-data", _build_author_json_ld),
    "organizations": ("data-org-structured-data", _build_organization_json_ld),
    "directory": ("data-directory-structured-data", _build_directory_json_ld),
    "shop": ("data-product-structured-data", _build_product_json_ld),
    # Newsletter has no entity schema — BreadcrumbList only. Learning's
    # Course data is server-rendered only (accurate catalog facts).
}

# WSF SEO Phase 2C — the 3 non-Article entity-detail prefixes whose
# OWN frontend page marks its primary image `priority` (a genuine
# above-the-fold hero/cover, not a small avatar/logo — see
# SeriesDetailPage.jsx/ResourceDetailPage.jsx/EventDetailPage.jsx).
# Topic (no page image at all), People/Authors (small portrait next to
# a lot of text — left lazy on purpose) and Opportunities/Jobs (small
# logo only) are deliberately absent: preloading their image would not
# match a real LCP candidate. Each entry's `sizes`/`preferred_variant`
# mirrors that same frontend <img>'s own `sizes`/`variant` prop exactly
# (Series/Events: `variant="hero"`; Resources: `variant="medium"` — see
# each page's own `priority` <MediaImage>). Resource's own gallery
# defaults to showing `cover_media` first (see ResourceGallery's
# `active` state in ResourceDetailPage.jsx), so that is the correct
# media to preload there too.
_ENTITY_IMAGE_PRELOAD = {
    "series": (lambda e: e.cover_media, "(min-width: 1024px) 45vw, 100vw", "hero"),
    "resources": (lambda e: e.cover_media, "(min-width: 640px) 360px, 100vw", "medium"),
    "events": (lambda e: e.cover_media, "100vw", "hero"),
    # ProductDetailPage's first gallery image is `priority`, variant
    # "large", no explicit sizes (MediaImage then uses "100vw").
    "shop": (_product_primary_media, "100vw", "large"),
    # AuthorProfilePage's portrait is `priority`, variant "card".
    "authors": (lambda e: e.photo, _AUTHOR_PORTRAIT_SIZES, "card"),
}

# The list/landing pages that get a 2-level ("Home" > Section)
# BreadcrumbList — a subset of _STATIC_ROUTES's "list"-kind entries.
# Newsletter joined in GEO Phase 1A (its issue pages now carry
# Home > Newsletter > Issue); Circle and the singleton marketing/form
# pages stay without one — none of them shows a visible breadcrumb.
_LIST_PAGE_BREADCRUMB_LABELS = {
    "topics": "Topics",
    "series": "Series",
    "people": "People",
    "authors": "Authors",
    "opportunities": "Opportunities",
    "jobs": "Jobs",
    "resources": "Resources",
    "events": "Events",
    "organizations": "Organizations",
    "directory": "Directory",
    "learning": "Learning",
    "shop": "Shop",
    "newsletter": "Newsletter",
}

# (AI Search / GEO Phase 1A removed _UNENHANCED_PREFIXES: every React
# route under organizations/directory/learning/shop/newsletter is now
# handled exactly — list pages and directory/submit via _STATIC_ROUTES,
# /<prefix>/<slug> via _ENTITY_DETAIL_PREFIXES, and
# newsletter/unsubscribe/<token> via _render_unsubscribe_shell — so any
# other path under those prefixes matches no React route and is a real
# 404, like every other unknown path.)

# The stable keys this app's CMS Page model already uses (see
# app/models/page.py's SYSTEM_PAGE_KEYS) — About/Legal pages fall back to
# page.title/page.subtitle when seo.title/description is blank
# (AboutPage.jsx/LegalPage.jsx); Contact does not (ContactPage.jsx falls
# straight through to the global Site Settings default instead). Only
# About passes its own hero image as the OG-image fallback; the rest
# pass none (so the global default image applies if they have no
# explicit seo.ogImageMediaId... which none of them check either — see
# _render_system_page_shell).
_SYSTEM_PAGE_KEYS = ("about", "contact", "privacy", "terms", "cookies", "editorial-policy")

# Exact-path registry for every other known static/landing/utility route
# this phase covers. Each value is a tuple led by a "kind" tag:
#   ("list", title, description)       — stable list/landing page copy
#   ("noindex", title, description, robots) — auth/private/utility page
#   ("passthrough",)                   — a real, working route with no
#                                         indexable content of its own —
#                                         just the untouched generic shell
#   ("cms_landing", model, title, description) — a public singleton page
#                                         whose frontend useSeo() prefers
#                                         its own CMS row's seo/hero image
#                                         when that row is published
# Canonical for "list"/"noindex" entries is always {PUBLIC_SITE_URL}/
# {subpath} — computed once in _render_static_route, not repeated here.
_STATIC_ROUTES = {
    "topics": (
        "list",
        "Stories by Topic | Women Shaping Futures",
        "Explore Women Shaping Futures stories by topic — leadership, careers, entrepreneurship, money, technology, and more.",
    ),
    "series": (
        "list",
        "Editorial Series | Women Shaping Futures",
        "Explore our ongoing editorial series, from Women Doing Incredible Things to Founder Stories.",
    ),
    "people": (
        "list",
        "People Directory | Women Shaping Futures",
        "Discover the women leading business, science, government, and culture around the world.",
    ),
    "authors": ("list", "Authors | Women Shaping Futures", "Meet the editors and writers behind Women Shaping Futures."),
    "opportunities": (
        "list",
        "Opportunities | Women Shaping Futures",
        "Scholarships, fellowships, grants, and accelerators for women worldwide.",
    ),
    "jobs": (
        "list",
        "Jobs for Women | Women Shaping Futures",
        "Curated job openings from employers committed to hiring and advancing women, worldwide and remote.",
    ),
    "events": (
        "list",
        "Events | Women Shaping Futures",
        "WSF conferences, webinars, workshops, and networking events — in person and online, worldwide.",
    ),
    "resources": (
        "list",
        "Resource Library | Women Shaping Futures",
        "Guides, workbooks, templates, and toolkits to help you plan your career, negotiate pay, and grow a business — free, WSF Circle, and premium.",
    ),
    "circle": (
        "list",
        "WSF Circle | Women Shaping Futures",
        "WSF Circle is the premium membership experience for women who want deeper access to learning, career resources, curated opportunities, events and community experiences.",
    ),
    "newsletter": (
        "list",
        "WSF Weekly Newsletter | Women Shaping Futures",
        "WSF Weekly: Your career briefing for women who want to move forward.",
    ),
    # List/landing pages added by AI Search / GEO Phase 1A — copy is each
    # page's own useSeo() call, verbatim.
    "organizations": (
        "list",
        "Organizations | Women Shaping Futures",
        "Companies, foundations, universities, and institutions in the Women Shaping Futures network.",
    ),
    "directory": (
        "list",
        "Business & Professional Directory | Women Shaping Futures",
        "Discover women-owned, women-led, and women-founded businesses and professional organizations in the Women Shaping Futures network.",
    ),
    "career-hub": (
        "list",
        "WSF Career Hub — Practical Tools for Your Next Career Move | Women Shaping Futures",
        "Playbooks, workbooks, templates, courses and challenges for finding a job, getting promoted, earning more and leading better — free, WSF Circle and premium.",
    ),
    "learning": (
        "list",
        "WSF Learning | Women Shaping Futures",
        "Self-paced, text-first courses and guided learning paths to build the skills that move your career forward.",
    ),
    "learning/paths": (
        "list",
        "Learning Paths | WSF Learning",
        "Guided career journeys: a few focused WSF courses, in order, for one career goal.",
    ),
    "lifetime": (
        "list",
        "WSF Lifetime | Women Shaping Futures",
        "One payment. Lifetime access to eligible WSF courses, learning paths, premium career resources and member benefits.",
    ),
    "shop": ("list", "Shop | Women Shaping Futures", "Digital products, guides, templates, and workbooks from Women Shaping Futures."),
    # Public singleton pages already listed in sitemap.py's
    # SINGLETON_PUBLIC_PAGE_ROUTES — before this phase the single-segment
    # ones fell into the Article lookup and 404'd. Copy from each page's
    # own useSeo() call, verbatim.
    "partnerships": (
        "list",
        "Partnerships | Women Shaping Futures",
        "Partner with Women Shaping Futures on sponsored content, events, newsletter placements, and more.",
    ),
    "mentorship": (
        "list",
        "Mentorship | Women Shaping Futures",
        "WSF Mentorship — find a mentor, become a mentor, and join a structured mentorship program.",
    ),
    "submit": (
        "list",
        "Submit Your Story | Women Shaping Futures",
        "Share your career, leadership, business, or personal story with Women Shaping Futures — submissions from women around the world are welcome.",
    ),
    "nominate": (
        "list",
        "Nominate a Woman | Women Shaping Futures",
        "Nominate a woman making meaningful impact in leadership, business, career, community, or beyond — Women Shaping Futures features nominees from around the world.",
    ),
    "directory/submit": (
        "list",
        "Submit Your Business | Business & Professional Directory | Women Shaping Futures",
        "Submit your women-owned, women-led, or women-founded business or professional organization to the WSF Business & Professional Directory.",
    ),
    "advertise": (
        "cms_landing",
        AdvertisePage,
        "Advertise | Women Shaping Futures",
        "Advertise and partner with Women Shaping Futures — a trusted editorial platform for ambitious, career-driven women.",
    ),
    "community": (
        "cms_landing",
        CommunityPage,
        "Community | Women Shaping Futures",
        "The Women Shaping Futures community — connect with members across industries, career stages, and countries.",
    ),
    "search": (
        "noindex",
        "Search | Women Shaping Futures",
        "Search stories, people, jobs, opportunities, events, resources, and more on Women Shaping Futures.",
        "noindex, follow",
    ),
    "login": ("noindex", "Login | Women Shaping Futures", "Sign in to your Women Shaping Futures account.", "noindex, follow"),
    "register": (
        "noindex",
        "Create Your WSF Account | Women Shaping Futures",
        "Create a free Women Shaping Futures account to save your profile and explore the WSF community.",
        "noindex, follow",
    ),
    "forgot-password": (
        "noindex",
        "Forgot Password | Women Shaping Futures",
        "Request a password reset link for your Women Shaping Futures account.",
        "noindex, nofollow",
    ),
    "change-password": ("noindex", "Change Password | Women Shaping Futures", None, "noindex, nofollow"),
    "reset-password": ("noindex", "Reset Password | Women Shaping Futures", None, "noindex, nofollow"),
    "account": ("noindex", "My Account | Women Shaping Futures", None, "noindex, nofollow"),
    "account/profile": ("noindex", "Profile | Women Shaping Futures", None, "noindex, nofollow"),
    "account/saved": ("noindex", "Saved for later | Women Shaping Futures", None, "noindex, nofollow"),
    "account/purchases": ("noindex", "My purchases | Women Shaping Futures", None, "noindex, nofollow"),
    "checkout/complete": ("noindex", "Your order | Women Shaping Futures", None, "noindex, nofollow"),
    "recover-purchases": ("noindex", "Recover your purchases | Women Shaping Futures", None, "noindex, follow"),
    # The emailed token is in the URL fragment, which never reaches the server.
    "purchases/access": ("noindex", "Your purchases | Women Shaping Futures", None, "noindex, nofollow"),
    "account/events": ("noindex", "My Events | Women Shaping Futures", None, "noindex, nofollow"),
    "account/learning": ("noindex", "My Learning | Women Shaping Futures", None, "noindex, nofollow"),
    "account/community": ("noindex", "My Community | Women Shaping Futures", None, "noindex, nofollow"),
    "account/membership": ("noindex", "WSF Circle | Women Shaping Futures", None, "noindex, nofollow"),
    "account/security": ("noindex", "Security | Women Shaping Futures", None, "noindex, nofollow"),
    # Real, functional payment-callback landing pages — never indexable
    # (there is nothing for a search engine to index, and the raw HTML
    # must never carry a payment/transaction reference, which only ever
    # lives in the query string: Flask's <path:subpath> converter never
    # captures it, so it can't leak into `subpath`-derived title/
    # canonical even by accident). Title only, no description, no
    # canonical-worthy content, no site-wide structured data.
    "resources/checkout/callback": ("noindex", "Resource Payment | Women Shaping Futures", None, "noindex, nofollow"),
    "circle/checkout/callback": ("noindex", "WSF Circle Payment | Women Shaping Futures", None, "noindex, nofollow"),
}
for _key in _SYSTEM_PAGE_KEYS:
    _STATIC_ROUTES[_key] = ("page", _key)
del _key


def _render_system_page_shell(page_key, public_site_url, site_identity, site_name):
    page = Page.query.filter_by(key=page_key, status="published").first()
    canonical = f"{public_site_url.rstrip('/')}/{page_key}"
    default_title = site_identity.get("seo_default_title") or "Women Shaping Futures"
    default_description = site_identity.get("seo_default_description")

    if page is None:
        # No seeded row yet (or it's draft/archived) — never leak that,
        # just fall back to the same global default every other
        # not-yet-customized page already uses. Still a real, always-
        # linked top-level route, so it stays 200, never 404.
        title, description, robots = default_title, default_description, "index, follow"
        image_url, image_alt = _resolve_social_image(None, None, site_identity, public_site_url)
    else:
        seo = page.seo or {}
        robots = seo.get("robots") or "index, follow"
        if page_key == "contact":
            # ContactPage.jsx has no page.title/subtitle fallback of its
            # own — a blank seo.title/description falls straight through
            # to the global default, exactly like this.
            title = seo.get("title") or default_title
            description = seo.get("description") or default_description
            fallback_media = None
        else:
            # AboutPage.jsx/LegalPage.jsx both fall back to page.title/
            # page.subtitle before the global default.
            title = seo.get("title") or page.title
            description = seo.get("description") or page.subtitle
            fallback_media = page.hero_media if page_key == "about" else None
        image_url, image_alt = _resolve_social_image(None, fallback_media, site_identity, public_site_url)

    html_doc = _read_index_html()
    html_doc = _apply_base_seo(
        html_doc,
        title=title,
        description=description,
        canonical=canonical,
        robots=robots,
        og_type="website",
        image_url=image_url,
        image_alt=image_alt,
        site_name=site_name,
    )
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))
    # Breadcrumb uses the real public CMS page display title (page.title
    # — the same string AboutPage.jsx/ContactPage.jsx/LegalPage.jsx show
    # as their H1), never `title` (the resolved <title>/SEO metadata
    # above, which may be an editor-set SEO title or the global default)
    # — "Home > Page title" means the page's own display title, not its
    # meta title. When no published Page row exists, there is no real
    # display title to show, so this falls back to the same safe
    # `title` (== default_title) the metadata above already uses in
    # that case, never a fabricated one.
    breadcrumb_name = page.title if page is not None else title
    breadcrumb = _build_breadcrumb_json_ld(public_site_url, [(breadcrumb_name, canonical)])
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)
    if page is not None:
        html_doc = _set_system_page_content(html_doc, page_key, page, public_site_url)
    return _html_response(html_doc)


def _set_system_page_content(html_doc, page_key, page, public_site_url):
    """SEO corrections (Dec 2026): the published system Page's visible
    content (H1, body, legal dates, links) in the first HTML, plus the
    one-shot `page` bootstrap with the exact GET /pages/public/<key>
    payload, so AboutPage/ContactPage/LegalPage render that same content on
    React's first commit (no loader, no refetch). Published rows only: a
    draft/archived page never reaches here (the caller's query)."""
    payload = json.loads(json.dumps(PagePublicSchema().dump(page), default=str))
    html_doc = _set_bootstrap_data(html_doc, "page", {"key": page_key, "data": payload})
    if page_key == "about":
        hero = _page_hero(page)
        if hero is not None:
            html_doc = _set_image_preload(html_doc, media=page.hero_media, public_site_url=public_site_url,
                                          sizes="100vw", preferred_variant="large")
        return _set_root_prerender(html_doc, render_about_page_prerender(payload, hero))
    if page_key == "contact":
        contact_email = ((_shell_payloads()[1] or {}).get("contact") or {}).get("email")
        return _set_root_prerender(html_doc, render_contact_page_prerender(payload, contact_email))
    return _set_root_prerender(html_doc, render_legal_page_prerender(payload))


def _render_general_page_shell(page):
    """A published general (Studio-created) Page at /<slug>: the same SEO
    rules as the system pages (seo.title, else the Page title; seo.
    description, else its subtitle) so Navigation/Footer links to it are a
    real 200, never the 404 shell. React (GeneralPage via ArticlePage's
    fallback) renders the body."""
    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    seo = page.seo or {}
    canonical = seo.get("canonical") or f"{public_site_url.rstrip('/')}/{page.slug}"
    # Social image: the Page's SEO image (Studio "Social / OG image"), else
    # its hero, else the site default.
    image_url, image_alt = _resolve_social_image(_explicit_seo_image_media(seo), page.hero_media, site_identity, public_site_url)
    html_doc = _apply_base_seo(
        _read_index_html(),
        title=seo.get("title") or page.title,
        description=seo.get("description") or page.subtitle or site_identity.get("seo_default_description"),
        canonical=canonical,
        robots=seo.get("robots") or "index, follow",
        og_type="website",
        image_url=image_url,
        image_alt=image_alt,
        site_name=site_name,
    )
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))
    breadcrumb = _build_breadcrumb_json_ld(public_site_url, [(page.title, canonical)])
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)
    # First paint: the hero image the React shell marks `priority`
    # (MediaImage variant="large", sizes 100vw), a one-shot bootstrap with
    # the exact public payload GET /pages/public/<slug> returns (so React
    # renders the Page on its first commit, with no Article request and
    # no Page refetch), and the visible prerender built from that payload.
    # Hardening C4: a general page with an effective date renders as a policy
    # document (GeneralPage.jsx -> LegalPageLayout), which shows no hero image,
    # so neither the preload nor the prerender carries one.
    policy_document = page.effective_date is not None
    if not policy_document:
        html_doc = _set_image_preload(html_doc, media=page.hero_media, public_site_url=public_site_url,
                                      sizes="100vw", preferred_variant="large")
    payload = json.loads(json.dumps(PagePublicSchema().dump(page), default=str))
    html_doc = _set_bootstrap_data(html_doc, "page", {"key": page.slug, "data": payload})
    prerender = render_legal_page_prerender(payload) if policy_document else render_page_prerender(payload, _page_hero(page))
    html_doc = _set_root_prerender(html_doc, prerender)
    return _html_response(html_doc)


def _page_hero(page):
    media = page.hero_media
    if media is None:
        return None
    href, candidates = _image_preload_candidates(media, preferred_variant="large")
    if not href:
        return None
    srcset = ", ".join(f"{url} {width}w" for width, url in candidates) if len(candidates) > 1 else None
    return {"src": href, "srcset": srcset, "sizes": "100vw", "alt": media.alt_text or ""}


# AI Search / GEO Phase 3B3 — hub/listing pages with a visible prerender.
# Header copy is each React page's own PageHeader (eyebrow/title/
# description), verbatim; items come from app/services/public_hubs.py.
_HUB_PAGES = {
    "jobs": ("jobs-index", "Opportunity", "Jobs",
             "Roles from employers we've vetted for pay transparency and growth potential — worldwide, remote, and hybrid. New listings added weekly.",
             "Latest jobs", "jobs", "jobs_hub", "No jobs are listed right now — check back soon."),
    "opportunities": ("opportunities-index", "Opportunity", "Opportunities",
                      "Fellowships, scholarships, grants, and accelerators — reviewed by our editorial team and sorted by deadline.",
                      "Current opportunities", "opportunities", "opportunities_hub", "No opportunities are listed right now — check back soon."),
    "events": ("events-index", "Join Us", "Events",
               "Conferences, workshops, and networking — hosted by Women Shaping Futures and our partners around the world.",
               "Upcoming events", "events", "events_hub", "No upcoming events are listed right now — check back soon."),
    "resources": ("resources-index", "Resource Library", "Guides, Workbooks & Toolkits Built for Your Next Move",
                  "Practical tools from our editors and career coaches — career planning, negotiation, leadership, and business, free, WSF Circle, and premium.",
                  "Featured resources", "resources", "resources_hub", "No resources are listed right now — check back soon."),
    "learning": ("learning-index", "WSF Learning", "Build the skills to move your career forward.",
                 "Self-paced, text-first courses and guided learning paths — practical, mobile-friendly, and easy to finish in short sessions.",
                 "All courses", "learning", "learning_hub", "New courses are on the way. Check back soon."),
    "people": ("people-index", "People", "The People Directory",
               "Founders, executives, scientists, and public servants — the women building the future, profiled by WSF, from every region.",
               "Profiles", "people", "people_hub", "No profiles are listed right now — check back soon."),
    "organizations": ("organizations-index", "Network", "Organizations",
                      "Companies, foundations, and institutions hiring, funding, and partnering with women across our network.",
                      "Organizations", "organizations", "organizations_hub", "No organizations are listed right now — check back soon."),
    "authors": ("authors-index", "Masthead", "Our Authors & Editors",
                "The reporters and editors researching, interviewing, and writing every Women Shaping Futures story.",
                "Authors & editors", "authors", "authors_hub", "No authors are listed right now — check back soon."),
    "topics": ("topics-index", "Stories", "Browse by Topic",
               "Every story we publish, organized around the themes that matter most to the women who read us.",
               "Topics", "topics", "topics_hub", "No topics are listed right now — check back soon."),
    "series": ("series-index", "Series", "Editorial Series",
               "Ongoing collections of stories built around a single theme, question, or kind of woman we can't stop covering.",
               "Series", "series", "series_hub", "No series are listed right now — check back soon."),
    "directory": ("directory-index", "Directory", "Business & Professional Directory",
                  "Discover women-owned, women-led, and women-founded businesses and aligned professional organizations from around the world.",
                  "Listings", "directory", "directory_hub", "No directory listings are published right now — check back soon."),
    "shop": ("shop-index", "Shop", "WSF Shop", "Digital guides, templates, and workbooks from Women Shaping Futures.",
             "Products", "shop", "shop_hub", "No products are listed right now — check back soon."),
    "newsletter": ("newsletter-index", "Newsletter", "WSF Weekly",
                   "Your career briefing for women who want to move forward.",
                   "Recent issues", "newsletter", "newsletter_hub", "No issues have been published to the archive yet."),
}

# CirclePage.jsx's own BENEFITS copy, verbatim.
_CIRCLE_BENEFITS = (
    ("WSF Learning", "Full access to WSF Circle learning programs and courses as the catalog grows."),
    ("WSF Circle resources", "Guides, workbooks, and tools reserved for WSF Circle members — separate from one-off premium purchases."),
    ("Opportunities & jobs", "Selected roles and opportunities reserved for WSF Circle members."),
    ("WSF Circle events", "Community gatherings and sessions held exclusively for members."),
)


def _hub_prerender(subpath):
    """Visible hub content for a static list/landing route, or None (that
    route keeps its plain empty #root)."""
    from app.services import public_hubs

    if subpath in _HUB_PAGES:
        marker, eyebrow, title, description, list_heading, kind, fetcher, empty = _HUB_PAGES[subpath]
        items = getattr(public_hubs, fetcher)()
        return render_hub_prerender(marker, eyebrow, title, description, list_heading, kind, items, empty)
    if subpath == "circle":
        return _circle_prerender(public_hubs.circle_plans_hub())
    if subpath == "career-hub":
        return _career_hub_prerender()
    if subpath == "mentorship":
        return _mentorship_prerender(public_hubs.mentorship_programs_hub())
    if subpath == "learning/paths":
        return _learning_paths_prerender()
    if subpath == "lifetime":
        return _lifetime_prerender(public_hubs.circle_plans_hub())
    return None


# Same copy as frontend/src/constants/lifetime.js (kept in sync by
# tests/test_learning_lifetime_phase.py). "Eligible" is deliberate: Lifetime
# covers WSF-owned digital learning and resources, never everything.
LIFETIME_TITLE = "Everything you need to keep growing your career — for life."
LIFETIME_LEAD = (
    "One payment. Lifetime access to eligible WSF courses, learning paths, premium career tools, "
    "resources and member benefits."
)
LIFETIME_INCLUDED = (
    "Unlimited eligible WSF Learning courses",
    "Learning Paths",
    "Certificates of Completion when you complete a certificate-enabled course",
    "Premium Resource Vault",
    "Career Hub member benefits",
    "WSF Circle membership",
    "Future eligible WSF-owned digital courses and resources",
)
LIFETIME_EXCLUDED_NOTE = (
    "Not included: physical products, 1:1 coaching, CV writing and other done-for-you services, consulting, "
    "retreats and travel, paid in-person events, partner or external courses, and third-party certifications."
)


def _lifetime_prerender(plans):
    from app.services.prerender import _paragraph, _section, _string_list, _text

    lifetime = [p for p in plans if p.get("billingInterval") == "lifetime"]
    if lifetime:
        cards = []
        for plan in lifetime:
            default = next((p for p in plan.get("prices") or [] if p.get("currency") == plan.get("defaultCurrency")), None)
            price = f"{default['formatted']} one-time" if default else ""
            availability = plan.get("availability") or {}
            offer = ""
            if plan.get("isFounding"):
                offer = "Founding Lifetime Membership · " + ("Founding offer full" if availability.get("full") else "Limited availability")
            cards.append(f"<li><h3>{_text(plan.get('name'))}</h3>{_paragraph(offer)}{_paragraph(price)}{_paragraph(plan.get('shortDescription'))}</li>")
        plans_html = _paragraph("One payment. No membership renewal.") + f"<ul>{''.join(cards)}</ul>"
    else:
        plans_html = _paragraph("WSF Lifetime is not open for new members right now. Join the WSF Weekly newsletter to hear when it opens.")
    extra = [
        _section("What's included", _string_list(LIFETIME_INCLUDED) + _paragraph(LIFETIME_EXCLUDED_NOTE)),
        _section("Join WSF Lifetime", plans_html),
    ]
    return render_hub_prerender("lifetime", "WSF Lifetime", LIFETIME_TITLE, LIFETIME_LEAD, None, None, [], None, extra_sections=extra)


def _learning_paths_prerender():
    from app.services.learning_paths import path_facts, public_paths_query, published_programs
    from app.services.prerender import _attr, _paragraph, _section, _text

    paths = [p for p in public_paths_query().order_by(LearningPath.featured.desc(), LearningPath.title).limit(48).all() if published_programs(p)]
    if paths:
        items = []
        for path in paths:
            facts = path_facts(path)
            meta = f"{facts['courseCount']} course{'s' if facts['courseCount'] != 1 else ''}"
            items.append(
                f'<li><h3><a href="/learning/paths/{_attr(path.slug)}" class="font-medium text-burgundy-600 hover:underline">{_text(path.title)}</a></h3>'
                f"{_paragraph(meta)}{_paragraph(path.short_description or path.subtitle)}</li>"
            )
        body = f"<ul>{''.join(items)}</ul>"
    else:
        body = _paragraph("Learning Paths are coming soon. Browse WSF courses in the meantime.")
    return render_hub_prerender(
        "learning-paths", "WSF Learning", "Learning Paths",
        "Guided career journeys: a few focused WSF courses, in order, for one career goal.",
        None, None, [], None, extra_sections=[_section("All paths", body)],
    )


def _circle_prerender(plans):
    """Signed-out CirclePage copy + active plans. Never membership state,
    checkout URLs/state, payments or member-only content."""
    from app.services.prerender import _paragraph, _section, _string_list, _text

    benefits = "".join(f"<li><h3>{_text(title)}</h3>{_paragraph(text)}</li>" for title, text in _CIRCLE_BENEFITS)
    if plans:
        cards = []
        for plan in plans:
            interval = {"yearly": "/ year", "lifetime": "one-time"}.get(plan.get("billingInterval"), "/ month")
            # Server-formatted multi-currency price (same default the page
            # preselects); legacy whole-unit price only as a fallback.
            default = next((p for p in plan.get("prices") or [] if p.get("currency") == plan.get("defaultCurrency")), None)
            if default:
                price = f"{default['formatted']} {interval}"
            elif isinstance(plan.get("price"), int):
                price = f"{plan.get('currency') or ''} {plan['price']:,} {interval}".strip()
            else:
                price = ""
            availability = plan.get("availability") or {}
            offer = ""
            if plan.get("isFounding"):
                offer = "Founding Lifetime Membership · " + ("Founding offer full" if availability.get("full") else "Limited availability")
            elif availability.get("limited"):
                offer = "Plan full" if availability.get("full") else "Limited availability"
            cards.append(f"<li><h3>{_text(plan.get('name'))}</h3>{_paragraph(offer)}{_paragraph(price)}{_paragraph(plan.get('shortDescription'))}{_string_list(plan.get('benefits'))}</li>")
        membership = _paragraph(_circle_plan_guidance(plans)) + f"<ul>{''.join(cards)}</ul>"
    else:
        membership = _paragraph("WSF Circle membership plans are being finalized. Please check back soon, or contact WSF with questions.")
    extra = [_section("Why WSF Circle", f"<ul>{benefits}</ul>"), _section("Membership", membership)]
    return render_hub_prerender(
        "circle", "WSF Circle", "A closer circle for women shaping their futures",
        "WSF Circle is the premium membership experience for women who want deeper access to learning, career resources, curated opportunities, events and community experiences.",
        None, None, [], None, extra_sections=extra,
    )


CAREER_HUB_EYEBROW = "Career Hub"
CAREER_HUB_TITLE = "Practical tools for your next career move."
CAREER_HUB_DESCRIPTION = (
    "Playbooks, workbooks, templates, courses and challenges from WSF — organised by the career "
    "problem you're solving, with free, WSF Circle and premium options."
)


def _career_hub_prerender():
    """CareerHubPage.jsx's signed-out header, goal shortcuts, New This Month
    and the first page of the default (newest) results. Goal links point at
    filtered views; every variant canonicalizes to /career-hub."""
    from app.services.career_hub import (
        DEFAULT_PAGE_SIZE, DEFAULT_SORT, FEATURED_GOALS, GOAL_LABELS, career_hub_meta, search_career_hub, url_value,
    )
    from app.services.prerender import _hub_link, _item_list, _section, HUB_CARD_RENDERERS

    meta = career_hub_meta()
    first_page = search_career_hub(
        {"q": "", "goal": None, "topic": None, "format": None, "access": None, "sort": DEFAULT_SORT, "page": 1,
         "page_size": DEFAULT_PAGE_SIZE}
    )["items"]
    goals = "".join(f"<li>{_hub_link('/career-hub?goal=' + url_value(g), GOAL_LABELS[g])}</li>" for g in FEATURED_GOALS)
    extra = [_section("Browse by goal", f"<ul>{goals}</ul>")]
    if meta["newThisMonth"]:
        render = HUB_CARD_RENDERERS["career_hub"]
        extra.append(_section("New this month", _item_list(render(c) for c in meta["newThisMonth"])))
    return render_hub_prerender(
        "career-hub", CAREER_HUB_EYEBROW, CAREER_HUB_TITLE, CAREER_HUB_DESCRIPTION,
        "All tools", "career_hub", first_page, "No tools are listed right now — check back soon.", extra_sections=extra,
    )


def _circle_plan_guidance(plans):
    """CirclePage.jsx's planGuidance(): one sentence per configured
    interval, in Monthly / Yearly / Lifetime order — never a plan type
    that isn't actually offered."""
    intervals = {p.get("billingInterval") for p in plans}
    parts = []
    if "monthly" in intervals:
        parts.append("Choose Monthly for flexibility.")
    if "yearly" in intervals:
        parts.append("Choose Yearly for the best annual value and exclusive annual-member bonuses.")
    if "lifetime" in intervals:
        parts.append(
            "Choose Lifetime to pay once and keep growing with WSF for life — lifetime access to eligible WSF Circle "
            "digital membership benefits, with no renewal."
        )
    return " ".join(parts)


def _mentorship_prerender(programs):
    """Signed-out MentorshipPage copy + public programs. Never applications,
    matches, notes or mentor/mentee details."""
    from app.services.prerender import _date_html, _paragraph, _section, _text, render_content_blocks

    intro = [
        _section("Find a mentor", _paragraph("Get matched with an experienced leader who can support your goals — from career transitions to leadership growth.")),
        _section("Become a mentor", _paragraph("Share what you've learned. Mentors set their own capacity and the career stages they're comfortable supporting.")),
    ]
    if programs:
        cards = []
        for program in programs:
            status = (
                "Applications open" + (f" through {_date_html(program['applicationClosesAt'])}" if program.get("applicationClosesAt") else "") + "."
                if program.get("applicationOpenNow") else "Applications are currently closed for this program."
            )
            topics = " · ".join(_text(t) for t in program.get("topics") or [])
            cards.append(
                f"<li><h3>{_text(program.get('name'))}</h3>{_paragraph(program.get('shortDescription'))}"
                f"{render_content_blocks(program.get('fullDescription') or [])}{_paragraph(program.get('eligibilitySummary'))}"
                f"{f'<p>{topics}</p>' if topics else ''}<p>{status}</p></li>"
            )
        current = f"<ul>{''.join(cards)}</ul>"
    else:
        current = _paragraph("No mentorship programs are open right now — check back soon.")
    return render_hub_prerender(
        "mentorship", "Mentorship", "WSF Mentorship",
        "Structured mentorship connecting ambitious women with experienced leaders across industries, career stages, and countries.",
        None, None, [], None, extra_sections=intro + [_section("Current programs", current)],
    )


_LANDING_PRERENDERS = {
    "partnerships": render_partnerships_prerender,
    "nominate": lambda: render_submission_page_prerender("nominate"),
    "submit": lambda: render_submission_page_prerender("submit"),
    "directory/submit": lambda: render_submission_page_prerender("directory/submit"),
}


def _cms_landing_prerender(subpath, page):
    """/advertise and /community: their PUBLISHED CMS singleton, built with
    the same public payload builders their GET /<x>/public endpoints use.
    Unpublished: no prerender (React shows its "unavailable" state)."""
    if page is None:
        return None
    if subpath == "advertise":
        from app.api.v1.advertise import build_public_advertise_page, build_public_metric_payload, build_public_offering_payload
        from app.models.cms import AdvertiseMetric, AdvertiseOffering

        metrics = AdvertiseMetric.query.filter_by(public_visible=True).order_by(AdvertiseMetric.display_order).all()
        offerings = AdvertiseOffering.query.filter_by(status="active").order_by(AdvertiseOffering.display_order).all()
        payload = json.loads(json.dumps(build_public_advertise_page(page), default=str))
        return render_advertise_prerender(payload, [build_public_metric_payload(m) for m in metrics],
                                          [build_public_offering_payload(o) for o in offerings])
    from app.api.v1.community import build_public_community_page

    return render_community_prerender(json.loads(json.dumps(build_public_community_page(page), default=str)))


def _render_static_route(subpath, entry):
    kind = entry[0]
    if kind == "passthrough":
        return render_generic_shell()

    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"

    if kind == "page":
        return _render_system_page_shell(entry[1], public_site_url, site_identity, site_name)

    canonical = f"{public_site_url.rstrip('/')}/{subpath}"
    html_doc = _read_index_html()

    if kind in ("list", "cms_landing"):
        robots, image_url, image_alt, page = "index, follow", None, None, None
        if kind == "list":
            _, title, description = entry
        else:
            # AdvertisePage.jsx/CommunityPage.jsx: their public API only
            # returns the singleton CMS row (id 1) when it's "published"
            # — then seo.title/description/robots and the hero image
            # win; otherwise the page falls back to its fixed copy and no
            # page image. The canonical is always the fixed route URL
            # (neither page reads seo.canonical).
            _, model, title, description = entry
            page = db.session.get(model, 1)
            if page is not None and page.status == "published":
                seo = page.seo or {}
                title = seo.get("title") or title
                description = seo.get("description") or description
                robots = seo.get("robots") or robots
                fallback_media = page.hero_media
            else:
                fallback_media = None
            image_url, image_alt = _resolve_social_image(None, fallback_media, site_identity, public_site_url)
        html_doc = _apply_base_seo(
            html_doc,
            title=title,
            description=description,
            canonical=canonical,
            robots=robots,
            og_type="website",
            image_url=image_url,
            image_alt=image_alt,
            site_name=site_name,
        )
        html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))
        breadcrumb_label = _LIST_PAGE_BREADCRUMB_LABELS.get(subpath)
        if breadcrumb_label is not None:
            breadcrumb = _build_breadcrumb_json_ld(public_site_url, [(breadcrumb_label, canonical)])
            html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)
        if kind == "cms_landing":
            landing = _cms_landing_prerender(subpath, page if page is not None and page.status == "published" else None)
        else:
            landing = _LANDING_PRERENDERS[subpath]() if subpath in _LANDING_PRERENDERS else _hub_prerender(subpath)
        html_doc = _set_root_prerender(html_doc, landing)
        return _html_response(html_doc)

    # kind == "noindex" — a private/auth/utility page. No site-wide
    # structured data: it isn't meant to be indexed anyway.
    _, title, description, robots = entry
    html_doc = _apply_base_seo(
        html_doc,
        title=title,
        description=description,
        canonical=canonical,
        robots=robots,
        og_type="website",
        image_url=None,
        image_alt=None,
        site_name=site_name,
    )
    return _html_response(html_doc)


def _render_entity_detail(prefix, slug):
    lookup, build_meta, section_label, display_name = _ENTITY_DETAIL_PREFIXES[prefix]
    entity = lookup(slug)
    if entity is None:
        # WSF SEO Phase 2B: the live entity always wins over redirect
        # history — this fallback only runs once the lookup above has
        # already missed. Scoped by entity_type so a Job redirect can
        # never answer for an Event (or anything else) whose old slug
        # happens to be the same text — see
        # app/services/entity_redirects.py. The redirect always points
        # at the entity's current slug, which independently re-enforces
        # its own normal visibility on the next request (this fallback
        # never bypasses that), so only a redirect actually created by
        # a publicly-visible-before-and-after slug change is ever
        # followed here.
        entity_type = _ENTITY_TYPE_BY_PREFIX.get(prefix)
        redirect_row = (
            EntityRedirect.query.filter_by(entity_type=entity_type, from_slug=slug).first() if entity_type else None
        )
        if redirect_row is not None:
            return redirect(f"/{prefix}/{redirect_row.to_slug}", code=301)
        return _render_404_shell()

    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    meta = build_meta(entity, public_site_url, site_identity)

    html_doc = _read_index_html()
    html_doc = _apply_base_seo(
        html_doc,
        title=meta["title"],
        description=meta["description"],
        canonical=meta["canonical"],
        robots=meta["robots"],
        og_type="website",
        image_url=meta["image_url"],
        image_alt=meta["image_alt"],
        site_name=site_name,
    )
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))

    breadcrumb = _build_breadcrumb_json_ld(
        public_site_url,
        [(section_label, f"{public_site_url.rstrip('/')}/{prefix}"), (display_name(entity), meta["canonical"])],
    )
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)

    entity_builder = _ENTITY_STRUCTURED_DATA_BUILDERS.get(prefix)
    if entity_builder is not None:
        attr_name, build_entity_data = entity_builder
        entity_data = build_entity_data(entity, meta["canonical"], public_site_url, site_name)
        html_doc = _set_structured_data(html_doc, attr_name, entity_data)

    image_preload = _ENTITY_IMAGE_PRELOAD.get(prefix)
    if image_preload is not None:
        get_media, sizes, preferred_variant = image_preload
        html_doc = _set_image_preload(
            html_doc, media=get_media(entity), public_site_url=public_site_url, sizes=sizes, preferred_variant=preferred_variant
        )

    if prefix == "authors":
        # One-shot bootstrap so AuthorProfilePage's first client frame is the
        # final page (no Author/articles refetch), plus a prerender that
        # mirrors that page's layout so React's replacement is near-invisible.
        from app.services.author_authority import author_latest_articles

        bootstrap = _safe_public_author_payload(entity)
        html_doc = _set_bootstrap_data(html_doc, "author", {"key": entity.slug, "data": bootstrap})
        html_doc = _set_root_prerender(html_doc, render_author_prerender(
            bootstrap["author"],
            authority={**bootstrap["authority"], "latestArticles": author_latest_articles(entity)},
            portrait=_author_portrait(entity),
        ))
        return _html_response(html_doc)

    if prefix == "topics":
        # Topic hub: one de-duplicated selection (services/topic_hub.py) is
        # the bootstrap TopicDetailPage renders from AND the prerender.
        from app.schemas.taxonomy import TopicDetailSchema
        from app.services.first_paint import render_topic_hub
        from app.services.topic_hub import topic_hub

        data = _redact_internal_media_fields({"topic": TopicDetailSchema().dump(entity), "hub": topic_hub(entity)})
        html_doc = _set_bootstrap_data(html_doc, "topic", {"key": entity.slug, "data": data})
        html_doc = _set_root_prerender(html_doc, render_topic_hub(data["topic"], data["hub"]))
        return _html_response(html_doc)

    if prefix == "people":
        # AI Search / GEO Phase 1B — visible profile content inside #root,
        # plus a one-shot bootstrap so PersonProfilePage renders the
        # profile immediately instead of refetching it (see
        # frontend/src/pages/PersonProfilePage.jsx).
        html_doc = _set_bootstrap_data(html_doc, "person", {"key": entity.slug, "data": _safe_public_person_payload(entity)})
        html_doc = _set_root_prerender(html_doc, render_person_prerender(entity))
    else:
        html_doc = _set_root_prerender(html_doc, _public_detail_prerender(prefix, entity))

    return _html_response(html_doc)


def _public_detail_prerender(prefix, entity):
    """AI Search / GEO Phase 3B1 — visible page content for six more
    detail families. `entity` already passed that family's own public
    lookup above. Each renderer reads the SAME anonymous payload the
    family's public detail API returns to a signed-out visitor (its own
    builder, viewer=None), so the prerender can never show more than that
    API already does; Learning reads catalog columns only (its public
    payload can carry the curriculum, which never enters this HTML).
    GEO Phase 3B2 adds authors/topics/series/directory/shop/newsletter
    the same way (each family's own public schema/dump); any other
    family keeps the plain empty #root.
    """
    if prefix == "jobs":
        from app.api.v1.jobs import build_public_job_payload

        return render_job_prerender(build_public_job_payload(entity, None, detail=True))
    if prefix == "opportunities":
        from app.api.v1.opportunities import build_public_opportunity_payload

        return render_opportunity_prerender(build_public_opportunity_payload(entity, None, detail=True))
    if prefix == "events":
        from app.services.event_registrations import serialize_event_for_viewer

        return render_event_prerender(serialize_event_for_viewer(entity, None))
    if prefix == "resources":
        from app.api.v1.resources import build_public_resource_payload

        return render_resource_prerender(build_public_resource_payload(entity, None))
    if prefix == "learning":
        return render_learning_prerender(entity)
    if prefix == "organizations":
        from app.schemas.people import OrganizationSchema

        return render_organization_prerender(OrganizationSchema().dump(entity))
    if prefix == "topics":
        from app.schemas.taxonomy import TopicDetailSchema

        return render_topic_prerender(TopicDetailSchema().dump(entity))
    if prefix == "series":
        from app.schemas.taxonomy import SeriesDetailSchema

        return render_series_prerender(SeriesDetailSchema().dump(entity))
    if prefix == "directory":
        from app.schemas.directory import DirectoryListingPublicSchema

        return render_directory_prerender(DirectoryListingPublicSchema().dump(entity))
    if prefix == "shop":
        from app.api.v1.products import _dump_product

        return render_product_prerender(_dump_product(entity, False))
    if prefix == "newsletter":
        from app.schemas.newsletter import NewsletterIssuePublicSchema

        payload = NewsletterIssuePublicSchema().dump(entity)
        # An archived issue's article cards are snapshots; only link the
        # ones whose Article is still published.
        card_slugs = {b.get("articleSlug") for b in (entity.content or []) if isinstance(b, dict) and b.get("type") == "articleCard"}
        card_slugs.discard(None)
        published = {
            row.slug for row in Article.query.filter(Article.slug.in_(card_slugs), Article.status == "published").all()
        } if card_slugs else set()
        return render_newsletter_prerender(payload, frozenset(published))
    return None


def _render_unsubscribe_shell(title="Unsubscribe | Women Shaping Futures"):
    """/newsletter/unsubscribe/<token> (and, with its own title, the comment
    reply-email link /comments/unsubscribe/<token>) — a real, working React route
    (NewsletterUnsubscribePage.jsx: title "Unsubscribe | Women Shaping
    Futures", robots "noindex, nofollow"). The token is a private,
    per-subscriber secret: it is never looked up here (so a valid and an
    invalid token are indistinguishable at this layer) and never written
    into the title, description, canonical, og:url, or any structured
    data — this shell has none of the last three at all.
    """
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    html_doc = _apply_base_seo(
        _read_index_html(),
        title=title,
        description=None,
        canonical=None,
        robots="noindex, nofollow",
        og_type="website",
        image_url=None,
        image_alt=None,
        site_name=site_name,
    )
    return _html_response(html_doc)


def _render_women_history_shell():
    """/women-who-shaped-history (WomenHistoryPage.jsx): the normal 404 while
    the section is hidden; otherwise CMS-managed title/description,
    canonical, Open Graph image (the hero, with its alt text), breadcrumbs
    and a CollectionPage + ItemList of the section's published stories."""
    from app.models.media import Media
    from app.services import women_history as history

    config = history.get_config()
    if not config["visible"]:
        return _render_404_shell()
    public_site_url = current_app.config["PUBLIC_SITE_URL"].rstrip("/")
    site_name = get_site_identity_resolved().get("site_name") or "Women Shaping Futures"
    canonical = f"{public_site_url}{history.PATH}"
    title = config["seo"].get("title") or f"{config['title']} | {site_name}"
    description = config["seo"].get("description") or config["description"] or None
    hero = db.session.get(Media, config["heroMediaId"]) if config.get("heroMediaId") else None
    image_url = _absolute_url(hero.public_url, public_site_url) if hero is not None else None
    html_doc = _apply_base_seo(
        _read_index_html(), title=title, description=description, canonical=canonical, robots="index, follow",
        og_type="website", image_url=image_url, image_alt=(config.get("heroAlt") or None) if image_url else None,
        site_name=site_name)
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data",
                                    _build_breadcrumb_json_ld(public_site_url, [(config["title"], canonical)]))
    stories = history.homepage_query().limit(20).all()
    collection = {
        "@context": "https://schema.org", "@type": "CollectionPage", "name": config["title"], "url": canonical,
        **({"description": description} if description else {}),
        "mainEntity": {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i, "url": f"{public_site_url}/{a.slug}", "name": a.title}
            for i, a in enumerate(stories, start=1)]},
    }
    html_doc = _set_structured_data(html_doc, "data-collection-structured-data", collection)
    return _html_response(html_doc)


def _render_certificate_verification_shell(public_id):
    """/certificates/verify/<public_id> — a real React route
    (CertificateVerifyPage.jsx). Deliberately noindex and never in the
    sitemap: a certificate is a personal record that is shareable by
    link, not public content to be discovered by search.

    The HTML is identical either way (generic title, no recipient name in
    the head), so React renders its own valid / revoked / not-found state.
    Only the HTTP status differs: 404 when no certificate has this public
    id (one indexed lookup on the unique column), 200 otherwise, revoked
    included. That reveals nothing beyond what the public verification
    API already answers for the same link.
    """
    from app.models.learning_certificate import LearningCertificate

    exists = db.session.query(
        LearningCertificate.query.filter_by(public_id=public_id).exists()
    ).scalar()
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    html_doc = _apply_base_seo(
        _read_index_html(),
        title="Verify a Certificate | Women Shaping Futures",
        description="Verify a Women Shaping Futures Certificate of Completion.",
        canonical=None,
        robots="noindex, nofollow",
        og_type="website",
        image_url=None,
        image_alt=None,
        site_name=site_name,
    )
    return _html_response(html_doc, status=200 if exists else 404)


def is_reserved_path(subpath):
    return subpath in _RESERVED_EXACT or any(subpath.startswith(p) for p in _RESERVED_PREFIXES)


def _render_learning_lesson_shell(program_slug):
    """/learning/<slug>/lessons/<id>: a real SPA route for a published
    course, but never indexable (lesson pages are the learner's working
    space; the course page is the canonical public page). Unknown or
    unpublished course -> the normal 404. No lesson content, title or
    access state is ever written into this HTML."""
    program = _lookup_learning_program(program_slug)
    if program is None:
        return _render_404_shell()
    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_name = get_site_identity_resolved().get("site_name") or "Women Shaping Futures"
    html_doc = _apply_base_seo(
        _read_index_html(),
        title=f"{program.title} | WSF Learning",
        description=None,
        canonical=f"{public_site_url.rstrip('/')}/learning/{program.slug}",
        robots="noindex, follow",
        og_type="website",
        image_url=None,
        image_alt=None,
        site_name=site_name,
    )
    return _html_response(html_doc)


def _build_learning_path_json_ld(path, programs, canonical, public_site_url):
    """CollectionPage + ItemList of the path's published courses, in order
    — nothing else is claimed (no ratings, credentials, prices)."""
    base = public_site_url.rstrip("/")
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": path.title,
        "description": path.short_description or path.subtitle or None,
        "url": canonical,
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(programs),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "url": f"{base}/learning/{p.slug}", "name": p.title}
                for i, p in enumerate(programs)
            ],
        },
    }


def _render_learning_path_shell(slug):
    from app.services.learning_paths import public_paths_query, published_programs
    from app.services.prerender import render_learning_path_prerender

    path = public_paths_query().filter(LearningPath.slug == slug).first()
    programs = published_programs(path) if path is not None else []
    if not programs:
        return _render_404_shell()
    public_site_url = current_app.config["PUBLIC_SITE_URL"]
    site_identity = get_site_identity_resolved()
    site_name = site_identity.get("site_name") or "Women Shaping Futures"
    seo = path.seo or {}
    canonical = f"{public_site_url.rstrip('/')}/learning/paths/{path.slug}"
    image_url, image_alt = _resolve_social_image(None, path.hero_media, site_identity, public_site_url)
    html_doc = _apply_base_seo(
        _read_index_html(),
        title=seo.get("title") or f"{path.title} | WSF Learning Paths",
        description=seo.get("description") or path.short_description or path.subtitle or path.title,
        canonical=canonical,
        robots="index, follow",
        og_type="website",
        image_url=image_url,
        image_alt=image_alt,
        site_name=site_name,
    )
    html_doc = _set_structured_data(html_doc, "data-site-structured-data", _build_site_json_ld(site_identity, public_site_url))
    base = public_site_url.rstrip("/")
    breadcrumb = _build_breadcrumb_json_ld(
        public_site_url,
        [("Learning", f"{base}/learning"), ("Learning Paths", f"{base}/learning/paths"), (path.title, canonical)],
    )
    html_doc = _set_structured_data(html_doc, "data-breadcrumb-structured-data", breadcrumb)
    html_doc = _set_structured_data(html_doc, "data-learning-path-structured-data", _build_learning_path_json_ld(path, programs, canonical, public_site_url))
    html_doc = _set_root_prerender(html_doc, render_learning_path_prerender(path, programs))
    return _html_response(html_doc)


def known_internal_route(url):
    """Whether an internal URL (path, optional ?query/#fragment) resolves
    to a real public page of this site — the SAME route registry
    resolve_spa_response() below dispatches on, so Navigation/Footer route
    validation never drifts from what the server actually serves:
      * "/" and every _STATIC_ROUTES entry (/learning, /learning/paths,
        /lifetime, /submit, /career-hub, legal pages, account pages, ...);
      * /<entity prefix>/<slug> (people, authors, learning, events, ...);
      * /learning/paths/<slug>, /learning/<slug>/lessons/<id>;
      * a single segment that is a Page slug, a published Article, or an
        Article redirect.
    Shape-only for multi-segment entity URLs (a staged link to a course
    that is published later is allowed); everything else is unknown."""
    if not isinstance(url, str) or not url.startswith("/"):
        return False
    path = url.split("#", 1)[0].split("?", 1)[0].strip("/")
    if not path:
        return True
    if path in _STATIC_ROUTES:
        return True
    segments = path.split("/")
    if any(not seg for seg in segments):
        return False
    if len(segments) == 2 and segments[0] in _ENTITY_DETAIL_PREFIXES:
        return True
    if len(segments) == 3 and segments[:2] == ["learning", "paths"]:
        return True
    if len(segments) == 4 and segments[0] == "learning" and segments[2] == "lessons" and segments[3].isdigit():
        return True
    if len(segments) == 1:
        slug = segments[0]
        if db.session.query(Page.query.filter_by(slug=slug).exists()).scalar():
            return True
        if Article.query.filter_by(slug=slug, status="published").first() is not None:
            return True
        return Redirect.query.filter_by(from_slug=slug).first() is not None
    return False


def _legacy_article_target(slug):
    """The flat slug /articles/<slug> should 301 to: a live article at
    `slug` keeps it; else a Redirect from `slug` to a published article
    that is not itself `slug` (no loop) gives that article's slug; else
    `slug` unchanged."""
    if Article.query.filter_by(slug=slug, status="published").first() is not None:
        return slug
    row = Redirect.query.filter_by(from_slug=slug).first()
    if row is not None and row.to_slug != slug:
        if Article.query.filter_by(slug=row.to_slug, status="published").first() is not None:
            return row.to_slug
    return slug


def resolve_spa_response(subpath):
    """The one entry point app/__init__.py's catch-all route calls for
    any path Nginx's own static-file try_files would have missed in
    production. Route classes, checked in this order:

      1. reserved (api/, assets/, media/, sitemap.xml, robots.txt) -> 404
         (unchanged from Phase 0 — these already have their own routes)
      2. legacy /articles/<slug> -> 301 to the flat URL (unchanged)
      3. /admin and /admin/* -> untouched generic shell, 200 (unchanged
         behavior, now made explicit rather than merely "whatever's left
         over" — these are legitimate, auth-gated SPA routes)
      4. an exact match in _STATIC_ROUTES (every other known static/
         list/landing/utility route this phase covers) -> that route's
         own server-rendered metadata, 200
      5. /newsletter/unsubscribe/<token> -> a noindex, token-free
         shell, 200 (GEO Phase 1A — see _render_unsubscribe_shell)
      6. a known entity-detail pattern (/<prefix>/<slug> where prefix is
         one of the 13 in-scope types) -> that entity's real metadata if
         it resolves and is publicly visible, else a real 404 (Phase
         1's fix for the soft-404 the audit found — "nonexistent public
         entity-detail route" no longer returns the generic shell)
      7. a single remaining segment -> the EXISTING, unchanged Article
         flow: a published Article at that slug -> its full server SEO;
         a Redirect row for that slug -> 301; otherwise a real 404 (this
         is the one behavior change to the Article-adjacent path: an
         unknown single-segment slug used to fall through to the same
         200 generic shell every other unmatched path got — it's now a
         real 404 with raw noindex metadata, matching every other
         "doesn't exist" case this phase fixes. A DRAFT or ARCHIVED
         article's slug reaches this same 404 branch too — from a public
         visitor's perspective it is indistinguishable from "doesn't
         exist", and its title/excerpt must never be leaked either way)
      8. anything else (a multi-segment path matching none of the
         above) -> genuinely unknown -> the same real 404

    Reserved-path and legacy-article-redirect behavior, and every single
    already-working SPA route's status code, are unchanged. The ONLY new
    404s this introduces are: (a) a known entity-detail slug that
    doesn't resolve, and (b) a path that was never a real route to begin
    with (including an unknown/draft/archived single-segment slug).
    """
    if is_reserved_path(subpath):
        abort(404)

    segments = subpath.split("/")

    if len(segments) == 2 and segments[0] == "articles" and segments[1]:
        # Legacy shape. SEO corrections (Dec 2026): when the old slug is an
        # Article Redirect whose destination is a PUBLISHED article, go
        # straight to that canonical URL (one hop instead of two). Anything
        # else keeps the unconditional rewrite to the flat URL, which then
        # resolves (or 404s) exactly as before, matching AppRoutes.jsx's
        # ArticleLegacyRedirect.
        return redirect(f"/{_legacy_article_target(segments[1])}", code=301)

    if subpath == "admin" or subpath.startswith("admin/"):
        return render_admin_shell()

    static_entry = _STATIC_ROUTES.get(subpath)
    if static_entry is not None:
        return _render_static_route(subpath, static_entry)

    if len(segments) == 3 and segments[0] == "newsletter" and segments[1] == "unsubscribe" and segments[2]:
        return _render_unsubscribe_shell()

    if len(segments) == 4 and segments[:3] == ["account", "deletion", "cancel"] and segments[3]:
        # AccountDeletionCancelPage.jsx: noindex, token-free.
        return _render_unsubscribe_shell("Cancel account deletion | Women Shaping Futures")

    if subpath == "women-who-shaped-history":
        return _render_women_history_shell()

    if len(segments) == 3 and segments[:2] == ["checkout", "resources"] and segments[2]:
        # GuestCheckoutPage.jsx: a form, never indexed.
        return _render_unsubscribe_shell("Checkout | Women Shaping Futures")


    if segments and segments[0] == "verify-email" and len(segments) <= 2:
        # VerifyEmailPage.jsx (Batch 4 corrections): noindex, token-free.
        return _render_unsubscribe_shell("Confirm your email | Women Shaping Futures")

    if len(segments) == 3 and segments[0] == "newsletter" and segments[1] == "confirm" and segments[2]:
        # NewsletterConfirmPage.jsx: same noindex, token-free treatment.
        return _render_unsubscribe_shell("Confirm your subscription | Women Shaping Futures")

    if len(segments) == 3 and segments[0] == "comments" and segments[1] == "unsubscribe" and segments[2]:
        # CommentUnsubscribePage.jsx: same noindex, token-free treatment.
        return _render_unsubscribe_shell("Reply emails | Women Shaping Futures")

    if len(segments) == 3 and segments[0] == "certificates" and segments[1] == "verify" and segments[2]:
        return _render_certificate_verification_shell(segments[2])

    if len(segments) == 3 and segments[0] == "learning" and segments[1] == "paths" and segments[2]:
        return _render_learning_path_shell(segments[2])

    if len(segments) == 4 and segments[0] == "learning" and segments[2] == "lessons" and segments[3].isdigit():
        return _render_learning_lesson_shell(segments[1])

    if len(segments) == 2 and segments[0] in _ENTITY_DETAIL_PREFIXES and segments[1]:
        return _render_entity_detail(segments[0], segments[1])

    if len(segments) == 1 and segments[0]:
        slug = segments[0]
        article = Article.query.filter_by(slug=slug, status="published").first()
        if article is not None:
            return render_article_shell(article)

        redirect_row = Redirect.query.filter_by(from_slug=slug).first()
        if redirect_row is not None:
            return redirect(f"/{redirect_row.to_slug}", code=301)

        general_page = Page.query.filter_by(slug=slug, page_type="general", status="published").first()
        if general_page is not None:
            return _render_general_page_shell(general_page)

        return _render_404_shell()

    return _render_404_shell()
