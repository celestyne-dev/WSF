"""AdSense Phase 3: server-authoritative advertising eligibility
(app/services/ad_eligibility.py, GET /api/v1/ads/eligibility).

FICTIONAL data only. No ad script, ad unit or Google request exists; these
tests check the decision alone.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.services import ad_eligibility as ae
from tests.conftest import auth_headers
from tests.test_circle import _make_plan, _make_subscription
from tests.test_purchase_first_resources import _legacy_resource, protected_root  # noqa: F401 (fixture)
from tests.test_usd_only_pricing import _register

PUB = "ca-pub-1234567890123456"  # fictional
ADS_TXT = "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n"
PARAGRAPH = (
    "Wanjiru Kamau founded a fictional cooperative that trained hundreds of women in solar repair, and her "
    "story shows how patient community organising, careful bookkeeping and shared childcare turned a small "
    "workshop into a regional employer whose apprentices now run workshops of their own across the valley."
)  # 50 words


def _user(n):
    return {"email": f"ads-{n}-{uuid.uuid4().hex[:6]}@example.invalid", "password": "supersecret1",
            "first_name": "Fictional", "last_name": "Reader", "country_code": "KE"}


def _save_ads(app, **values):
    from app.services.advertising_settings import save_advertising_settings

    with app.app_context():
        save_advertising_settings({"publisherId": PUB, "enabled": True, "emergencyOff": False, **values})
        db.session.commit()


def _author(app):
    from app.models.people import Author

    with app.app_context():
        author = Author(slug=f"ads-author-{uuid.uuid4().hex[:6]}", name="Fictional Writer", status="active")
        db.session.add(author)
        db.session.commit()
        return author.id


def _content(paragraphs=10):
    return [{"type": "heading", "text": "A fictional beginning"}] + [
        {"type": "paragraph", "text": PARAGRAPH} for _ in range(paragraphs)
    ]


def _article(app, slug=None, **overrides):
    from app.models.article import Article

    author_id = overrides.pop("author_id", None) or _author(app)
    slug = slug or f"ads-story-{uuid.uuid4().hex[:8]}"
    fields = dict(slug=slug, title="A fictional cooperative", excerpt="How a workshop became an employer.",
                  author_id=author_id, status="published",
                  publish_date=datetime.now(timezone.utc) - timedelta(days=1), content=_content())
    fields.update(overrides)
    with app.app_context():
        db.session.add(Article(**fields))
        db.session.commit()
    return slug


def _check(client, slug, token=None, kind="article", headers=None):
    hdrs = dict(headers or {})
    if token:
        hdrs.update(auth_headers(token))
    res = client.get("/api/v1/ads/eligibility", query_string={"kind": kind, "slug": slug}, headers=hdrs)
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == "private, no-store"
    assert "Authorization" in res.headers.get("Vary", "")
    return res.get_json()["data"]


def _reason(client, slug, token=None, **kw):
    return _check(client, slug, token, **kw)["reason"]


def _member(client, app, interval="monthly", **sub):
    payload = _user(interval)
    token = _register(client, app, payload)
    plan_id, _ = _make_plan(app, billing_interval=interval)
    sub_id = _make_subscription(app, payload["email"], plan_id, **sub)
    return token, payload, sub_id


# --- Site switches ----------------------------------------------------------------------------

def test_off_by_default_nothing_published(client, app):
    slug = _article(app)
    data = _check(client, slug)
    assert data == {"eligible": False, "reason": "no_publisher", "consentRequired": True, "testMode": True}
    assert "advertising" not in client.get("/api/v1/public/settings").get_json()["data"]


def test_publisher_only_switched_off_and_emergency(client, app):
    slug = _article(app)
    _save_ads(app, enabled=False)
    assert _reason(client, slug) == "advertising_off"
    assert "advertising" not in client.get("/api/v1/public/settings").get_json()["data"]
    assert client.get("/ads.txt").get_data(as_text=True) == ADS_TXT
    _save_ads(app, emergencyOff=True)
    assert _reason(client, slug) == "emergency_off"
    assert "advertising" not in client.get("/api/v1/public/settings").get_json()["data"]


def test_switched_on_publishes_only_a_flag(client, app):
    slug = _article(app)
    _save_ads(app)
    public = client.get("/api/v1/public/settings").get_json()["data"]
    assert public["advertising"] == {"active": True, "testMode": True}
    assert client.get("/ads.txt").get_data(as_text=True) == ADS_TXT
    assert _check(client, slug) == {"eligible": True, "reason": "eligible", "consentRequired": True, "testMode": True}


# --- Viewers ----------------------------------------------------------------------------------

def test_anonymous_and_free_registered_see_ads(client, app):
    slug = _article(app)
    _save_ads(app)
    assert _reason(client, slug) == "eligible"
    assert _reason(client, slug, _register(client, app, _user("free"))) == "eligible"


@pytest.mark.parametrize("interval", ["monthly", "yearly", "lifetime"])
def test_active_circle_members_are_ad_free(client, app, interval):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app, interval)
    assert _check(client, slug, token) == {"eligible": False, "reason": "ad_free_member",
                                           "consentRequired": True, "testMode": True}


def test_cancelled_at_period_end_stays_ad_free_until_the_end(client, app):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app, "monthly", cancel_at_period_end=True,
                          current_period_end=datetime.now(timezone.utc) + timedelta(days=3))
    assert _reason(client, slug, token) == "ad_free_member"


@pytest.mark.parametrize("sub", [
    {"status": "expired"},
    {"status": "cancelled"},
    {"status": "revoked"},
    {"status": "past_due"},
    {"status": "pending"},
    {"status": "active", "current_period_end": datetime.now(timezone.utc) - timedelta(minutes=1)},
    {"status": "active", "starts_at": datetime.now(timezone.utc) + timedelta(days=1)},
])
def test_lapsed_or_inactive_memberships_see_ads(client, app, sub):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app, "yearly", **sub)
    assert _reason(client, slug, token) == "eligible"


def test_membership_changes_apply_on_the_next_request(client, app):
    from app.models.circle import CircleSubscription

    slug = _article(app)
    _save_ads(app)
    payload = _user("change")
    token = _register(client, app, payload)
    assert _reason(client, slug, token) == "eligible"
    monthly, _ = _make_plan(app, billing_interval="monthly")
    yearly, _ = _make_plan(app, billing_interval="yearly")
    sub_id = _make_subscription(app, payload["email"], monthly)
    assert _reason(client, slug, token) == "ad_free_member"  # activation
    with app.app_context():
        db.session.get(CircleSubscription, sub_id).plan_id = yearly  # upgrade
        db.session.commit()
    assert _reason(client, slug, token) == "ad_free_member"
    with app.app_context():
        db.session.get(CircleSubscription, sub_id).status = "expired"  # expiry
        db.session.commit()
    assert _reason(client, slug, token) == "eligible"


def _unresolved(client, slug, headers):
    res = client.get("/api/v1/ads/eligibility", query_string={"kind": "article", "slug": slug}, headers=headers)
    assert res.status_code == 401
    assert res.headers["Cache-Control"] == "private, no-store"
    assert res.get_json()["error"]["code"] == "viewer_unresolved"
    return True


def test_unverifiable_token_is_never_treated_as_anonymous(client, app):
    slug = _article(app)
    _save_ads(app)
    assert _unresolved(client, slug, {"Authorization": "Bearer not-a-token"})
    token, _, _ = _member(client, app)
    assert _reason(client, slug, token) == "ad_free_member"
    assert client.post("/api/v1/auth/logout", headers=auth_headers(token)).status_code == 200
    assert _unresolved(client, slug, auth_headers(token))  # signed out: token blocked


def test_expired_token_is_unresolved(client, app):
    from datetime import timedelta as td

    from flask_jwt_extended import create_access_token

    from app.models.user import User

    slug = _article(app)
    _save_ads(app)
    _, payload, _ = _member(client, app)
    with app.app_context():
        user = User.query.filter_by(email=payload["email"]).one()
        expired = create_access_token(identity=str(user.id), expires_delta=td(seconds=-5))
    assert _unresolved(client, slug, auth_headers(expired))


def test_sign_out_then_anonymous(client, app):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app)
    assert _reason(client, slug, token) == "ad_free_member"
    assert _reason(client, slug) == "eligible"  # same browser, no token: anonymous


# --- Purchases --------------------------------------------------------------------------------

def test_book_purchaser_ad_free_and_keeps_access_after_membership_ends(client, app, protected_root):  # noqa: F811
    from app.models.resource import Resource, ResourcePurchase
    from app.models.user import User

    _save_ads(app)
    token, payload, _ = _member(client, app, "monthly", status="expired")
    slug = _legacy_resource(app, protected_root)
    with app.app_context():
        user = User.query.filter_by(email=payload["email"]).one()
        resource = Resource.query.filter_by(slug=slug).one()
        db.session.add(ResourcePurchase(user_id=user.id, resource_id=resource.id, status="active"))
        db.session.commit()
        assert ae.viewer_reason(user, "resource", resource) == "purchased_content"
        other = User(email="ads-nobuy@example.invalid", first_name="N", last_name="B")
        assert ae.viewer_reason(None, "resource", resource) == "eligible"
        assert ae.viewer_reason(other, "resource", resource) == "eligible"
    # The book page itself is excluded outright; the purchase still opens it.
    assert _reason(client, slug, token, kind="resource") == "page_excluded"
    assert client.post(f"/api/v1/resources/{slug}/access", headers=auth_headers(token)).status_code == 200


def test_course_purchaser_ad_free_on_their_course(app, monkeypatch):
    from app.models.user import User

    monkeypatch.setattr("app.services.course_purchases.has_course_purchase", lambda user, program: True)
    with app.app_context():
        user = User(email="ads-course@example.invalid", first_name="C", last_name="P", is_active=True)
        assert ae.viewer_reason(user, "course", object()) == "purchased_content"


def test_individual_purchase_never_needs_membership(client, app, protected_root):  # noqa: F811
    from app.models.resource import Resource
    from app.services.resource_access import viewer_can_access

    slug = _legacy_resource(app, protected_root)
    with app.app_context():
        resource = Resource.query.filter_by(slug=slug).one()
        # Eligibility reads purchases; it never changes access rules.
        assert viewer_can_access(resource, None) is False
    _save_ads(app)
    assert _reason(client, slug, kind="resource") == "page_excluded"


# --- Content ----------------------------------------------------------------------------------

@pytest.mark.parametrize("status", ["draft", "in_review", "changes_requested", "approved", "scheduled", "archived"])
def test_unpublished_articles_never_eligible(client, app, status):
    _save_ads(app)
    assert _reason(client, _article(app, status=status)) == "not_published"


def test_content_exclusions(client, app):
    _save_ads(app)
    future = datetime.now(timezone.utc) + timedelta(days=2)
    assert _reason(client, _article(app, publish_date=future)) == "not_published"
    assert _reason(client, _article(app, is_sponsored=True)) == "sponsored"
    assert _reason(client, _article(app, seo={"robots": "noindex, follow"})) == "not_indexed"
    assert _reason(client, _article(app, ai_involvement="ai_assisted", human_reviewed=False)) == "unreviewed_ai"
    assert _reason(client, _article(app, ai_involvement="ai_assisted", human_reviewed=True)) == "eligible"
    assert _reason(client, "no-such-story") == "not_found"
    assert _reason(client, "../admin") == "not_found"
    assert _reason(client, "") == "not_found"


def test_sponsor_record_alone_excludes():
    """An Article linked to a Sponsor record is sponsored even without the
    is_sponsored flag (unit level: a Sponsor needs an organisation and a
    campaign, irrelevant here)."""
    from types import SimpleNamespace

    article = SimpleNamespace(status="published", publish_date=None, is_sponsored=False, sponsor_id=7, seo=None,
                              ai_involvement="none", human_reviewed=False, title="T", subtitle="S", excerpt="",
                              content=_content())
    assert ae.article_ad_eligibility(article) == "sponsored"
    article.sponsor_id = None
    assert ae.article_ad_eligibility(article) == "eligible"


def test_substance_is_not_word_count_alone(client, app):
    _save_ads(app)
    long_list = [{"type": "list", "items": [PARAGRAPH] * 12}, {"type": "paragraph", "text": PARAGRAPH}]
    one_block = [{"type": "paragraph", "text": " ".join([PARAGRAPH] * 12)}]
    assert _reason(client, _article(app, content=_content(3))) == "not_substantial"  # too short
    assert _reason(client, _article(app, content=long_list)) == "not_substantial"  # 650 words, a list
    assert _reason(client, _article(app, content=one_block)) == "not_substantial"  # one wall of text
    assert _reason(client, _article(app, excerpt=None, subtitle=None)) == "not_substantial"  # no standfirst
    assert _reason(client, _article(app, content=[{"type": "embed", "url": "x"}] * 40)) == "not_substantial"
    assert _reason(client, _article(app)) == "eligible"


def test_general_pages_have_no_article(client, app):
    from app.models.page import Page

    _save_ads(app)
    with app.app_context():
        columns = {c.name for c in Page.__table__.columns}
        values = {"key": "fictional-about-us", "slug": "fictional-about-us", "title": "About", "status": "published", "page_type": "general",
                  "content": _content()}
        db.session.add(Page(**{k: v for k, v in values.items() if k in columns}))
        db.session.commit()
    assert _reason(client, "fictional-about-us") == "not_found"


# --- Page kinds -------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", [
    "resource", "course", "lesson", "assessment", "circle", "checkout", "purchase", "account", "admin", "login",
    "register", "reset-password", "legal", "contact", "submission", "nomination", "page", "error", "", "ARTICLE",
])
def test_excluded_page_kinds(client, app, kind):
    _save_ads(app)
    slug = _article(app)
    assert _reason(client, slug, kind=kind) == "page_excluded"


@pytest.mark.parametrize("kind", ["person", "topic", "career_guide"])
def test_future_placements_are_prepared_but_inactive(client, app, kind):
    _save_ads(app)
    assert _reason(client, _article(app), kind=kind) == "placement_inactive"


def test_missing_parameters(client, app):
    _save_ads(app)
    res = client.get("/api/v1/ads/eligibility")
    assert res.get_json()["data"]["eligible"] is False
    assert res.get_json()["data"]["reason"] == "page_excluded"


# --- Failures ---------------------------------------------------------------------------------

def test_failures_default_to_no_ads(client, app, monkeypatch):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app)

    def boom(*_a, **_k):
        raise RuntimeError("fictional outage")

    monkeypatch.setattr("app.services.circle.has_circle_access", boom)
    assert _check(client, slug, token)["reason"] == "error"
    monkeypatch.setattr("app.services.advertising_settings.get_advertising_settings", boom)
    data = _check(client, slug)
    assert data["eligible"] is False and data["reason"] == "error" and data["testMode"] is True


# --- Privacy and isolation --------------------------------------------------------------------

def test_public_responses_never_vary_by_viewer(client, app):
    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app)
    for path in ("/api/v1/public/settings", f"/api/v1/articles/{slug}"):
        anon = client.get(path).get_json()
        member = client.get(path, headers=auth_headers(token)).get_json()
        assert anon == member, path
    body = str(_check(client, slug, token))
    for private in ("plan", "subscription", "monthly", "purchase", "email", "tier"):
        assert private not in body


def test_eligibility_writes_nothing_and_switches_stay_off(client, app):
    from app.models.audit import AuditLog
    from app.services.commerce_activation import FLAGS, is_enabled

    slug = _article(app)
    _save_ads(app)
    token, _, _ = _member(client, app)
    with app.app_context():
        before = AuditLog.query.count()
    for _ in range(3):
        _check(client, slug)
        _check(client, slug, token)
    with app.app_context():
        assert AuditLog.query.count() == before
        assert not any(is_enabled(flag) for flag in FLAGS)
        from app.services.ad_consent_settings import active_ad_consent
        assert active_ad_consent() is None


def test_no_ad_origin_in_csp_when_switched_on(client, app):
    _save_ads(app)
    res = client.get("/")
    csp = res.headers.get("Content-Security-Policy-Report-Only") or res.headers.get("Content-Security-Policy") or ""
    for host in ("googlesyndication", "doubleclick", "adservice", "fundingchoicesmessages"):
        assert host not in csp
