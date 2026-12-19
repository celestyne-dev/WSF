"""AdSense Phase 3: the ONE server-authoritative advertising eligibility rule.

Nothing here loads an ad script, renders an ad unit or talks to Google. It
only answers "may this viewer be shown advertising on this page right now?"
for the frontend (GET /api/v1/ads/eligibility) and for later phases. The
answer is a decision {eligible, reason}; every failure or unknown answers
NO advertising.

Order of checks (the first failing one is the reason):

1. Site switches (advertising_settings.py): advertising switched on, the
   emergency switch off, a valid publisher ID saved.
2. Page kind: only kinds in PAGE_KINDS with active=True can carry ads.
   Today that is "article". Historical profiles, topic pages and career
   guides are registered but inactive. Every other page (Studio, sign-in,
   account, checkout, purchase access, books, courses, lessons, Circle,
   legal, contact, submissions, nominations, errors) has no kind at all and
   is therefore never eligible: there is no route list to keep in sync.
3. Content: the page's own record must exist, be published and publicly
   accessible, unsponsored, not excluded by an editor, indexable, and
   editorially substantial
   (article_ad_eligibility below; never word count alone).
4. Viewer: the request's own signed-in account, resolved on the server.
   An active WSF Circle membership (monthly, yearly or lifetime; the one
   rule in circle.py) means ad-free browsing. A purchased book or course is
   ad-free on its own pages for as long as the purchase is active
   (resource_access.py / course_purchases.py), with or without a
   membership; those pages are excluded outright today.
   An expired, cancelled or never-held membership, a free account and an
   anonymous visitor are treated alike.
5. Consent: decided in the browser (cookie consent, Global Privacy Control
   and, when switched on, Google's consent message). The server can only
   say consent is still required; the frontend combines the two
   (frontend/src/utils/adEligibility.js) and shows nothing while consent
   is unknown.

The decision is private to the viewer: the endpoint answers with
Cache-Control: private, no-store and never includes membership or
purchase details, only a reason code.
"""
import re
from datetime import datetime, timezone

from app.services.content_blocks import visible_text

# Reason codes (stable; the frontend and tests use them).
ELIGIBLE = "eligible"
ADVERTISING_OFF = "advertising_off"
EMERGENCY_OFF = "emergency_off"
NO_PUBLISHER = "no_publisher"
PAGE_EXCLUDED = "page_excluded"
PLACEMENT_INACTIVE = "placement_inactive"
NOT_FOUND = "not_found"
NOT_PUBLISHED = "not_published"
SPONSORED = "sponsored"
EDITOR_EXCLUDED = "editor_excluded"
NOT_INDEXED = "not_indexed"
UNREVIEWED_AI = "unreviewed_ai"
NOT_SUBSTANTIAL = "not_substantial"
AD_FREE_MEMBER = "ad_free_member"
PURCHASED_CONTENT = "purchased_content"
VIEWER_UNRESOLVED = "viewer_unresolved"
ERROR = "error"

# Editorial substance. Several signals, all required: enough reading text,
# real paragraphs carrying it (not one long list or a gallery of embeds),
# and a headline plus standfirst or excerpt. Word count is one input, never
# the whole test.
MIN_ARTICLE_WORDS = 400
MIN_SUBSTANTIAL_PARAGRAPHS = 4
MIN_PARAGRAPH_WORDS = 25
MIN_PROSE_SHARE = 0.6  # share of the reading text that sits in paragraphs

_TEXT_BLOCKS = {"paragraph", "heading", "blockquote", "pullquote", "highlight", "list"}
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*", re.UNICODE)


def _words(value):
    return len(_WORD_RE.findall(visible_text(value)))


def _block_words(block):
    """Reading words in one text block: its text plus any list items (List
    blocks, and Highlight callouts with a list)."""
    items = block.get("items") if isinstance(block.get("items"), list) else []
    return _words(block.get("text")) + sum(_words(item) for item in items if isinstance(item, str))


def editorial_substance(article):
    """{words, paragraphs, prose_share, substantial} for an Article."""
    blocks = [b for b in (article.content or []) if isinstance(b, dict) and b.get("type") in _TEXT_BLOCKS]
    total = 0
    prose = 0
    paragraphs = 0
    for block in blocks:
        count = _block_words(block)
        total += count
        if block.get("type") == "paragraph":
            prose += count
            if count >= MIN_PARAGRAPH_WORDS:
                paragraphs += 1
    share = (prose / total) if total else 0.0
    has_standfirst = bool((article.subtitle or "").strip() or (article.excerpt or "").strip())
    substantial = (
        bool((article.title or "").strip())
        and has_standfirst
        and total >= MIN_ARTICLE_WORDS
        and paragraphs >= MIN_SUBSTANTIAL_PARAGRAPHS
        and share >= MIN_PROSE_SHARE
    )
    return {"words": total, "paragraphs": paragraphs, "prose_share": round(share, 2), "substantial": substantial}


def _robots_noindex(seo):
    robots = (seo or {}).get("robots") if isinstance(seo, dict) else None
    return isinstance(robots, str) and "noindex" in robots.lower()


def article_ad_eligibility(article, now=None):
    """The content half of the decision for an Article: ELIGIBLE or the
    reason it cannot carry advertising."""
    if article is None:
        return NOT_FOUND
    now = now or datetime.now(timezone.utc)
    if article.status != "published":
        return NOT_PUBLISHED
    if article.publish_date and article.publish_date > now:
        return NOT_PUBLISHED
    if article.is_sponsored or article.sponsor_id is not None:
        return SPONSORED
    if getattr(article, "ads_excluded", False):
        return EDITOR_EXCLUDED  # Studio: "No advertising on this story"
    if _robots_noindex(article.seo):
        return NOT_INDEXED
    if (article.ai_involvement or "none") != "none" and not article.human_reviewed:
        return UNREVIEWED_AI
    if not editorial_substance(article)["substantial"]:
        return NOT_SUBSTANTIAL
    return ELIGIBLE


def _article_by_slug(slug):
    from app.models.article import Article

    return Article.query.filter_by(slug=slug).first()


# Page kinds that may ever carry advertising. Adding a placement later means
# writing its content rule and switching it on here, nothing else.
PAGE_KINDS = {
    "article": {"active": True, "load": _article_by_slug, "content": article_ad_eligibility},
    # Prepared for later phases; inactive until each has its own reviewed
    # substance rule.
    "person": {"active": False},
    "topic": {"active": False},
    "career_guide": {"active": False},
}

# Pages a purchase unlocks. Excluded outright (no kind above), and the
# purchaser is ad-free there whether or not they hold a membership.
PURCHASABLE_KINDS = ("resource", "course")

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,219}$")


def site_reason(settings):
    """Step 1: the site switches, from get_advertising_settings()."""
    if not settings.get("publisherId"):
        return NO_PUBLISHER
    if settings.get("emergencyOff"):
        return EMERGENCY_OFF
    if not settings.get("enabled"):
        return ADVERTISING_OFF
    return ELIGIBLE


def viewer_reason(user, kind=None, record=None):
    """Step 4: the viewer. `user` is None for an anonymous visitor."""
    if user is None:
        return ELIGIBLE
    from app.services.circle import has_circle_access

    if has_circle_access(user):
        return AD_FREE_MEMBER
    if kind == "resource" and record is not None:
        from app.services.resource_access import has_resource_purchase

        if has_resource_purchase(user, record):
            return PURCHASED_CONTENT
    if kind == "course" and record is not None:
        from app.services.course_purchases import has_course_purchase

        if has_course_purchase(user, record):
            return PURCHASED_CONTENT
    return ELIGIBLE


def decide(kind, slug, user=None, viewer_resolved=True):
    """The full decision: {"eligible": bool, "reason": str}. Never raises;
    anything unexpected answers no advertising."""
    try:
        return _decide(kind, slug, user, viewer_resolved)
    except Exception:  # noqa: BLE001 - unknown always means no advertising
        return {"eligible": False, "reason": ERROR}


def _decide(kind, slug, user, viewer_resolved):
    from app.services.advertising_settings import get_advertising_settings

    reason = site_reason(get_advertising_settings())
    if reason != ELIGIBLE:
        return {"eligible": False, "reason": reason}
    spec = PAGE_KINDS.get(kind) if isinstance(kind, str) else None
    if spec is None:
        return {"eligible": False, "reason": PAGE_EXCLUDED}
    if not spec["active"]:
        return {"eligible": False, "reason": PLACEMENT_INACTIVE}
    if not isinstance(slug, str) or not _SLUG_RE.match(slug):
        return {"eligible": False, "reason": NOT_FOUND}
    reason = spec["content"](spec["load"](slug))
    if reason != ELIGIBLE:
        return {"eligible": False, "reason": reason}
    if not viewer_resolved:
        return {"eligible": False, "reason": VIEWER_UNRESOLVED}
    reason = viewer_reason(user, kind)
    if reason != ELIGIBLE:
        return {"eligible": False, "reason": reason}
    return {"eligible": True, "reason": ELIGIBLE}
