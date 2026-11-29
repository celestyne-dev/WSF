import pytest

from tests.conftest import auth_headers

ADMIN_PAYLOAD = {
    "email": "commadmin@example.com",
    "password": "supersecret1",
    "first_name": "Comm",
    "last_name": "Admin",
}


@pytest.fixture()
def admin_token(client, app):
    from app.extensions import db
    from app.models.user import Role, User

    client.post("/api/v1/auth/register", json=ADMIN_PAYLOAD)
    with app.app_context():
        user = User.query.filter_by(email=ADMIN_PAYLOAD["email"]).first()
        role = Role.query.filter_by(name="admin").first()
        user.roles.append(role)
        db.session.commit()

    login = client.post(
        "/api/v1/auth/login", json={"email": ADMIN_PAYLOAD["email"], "password": ADMIN_PAYLOAD["password"]}
    )
    return login.get_json()["data"]["access_token"]


def test_newsletter_subscribe_unsubscribe_and_resubscribe(client, admin_token):
    from tests.conftest import newsletter_signup

    subscribe = newsletter_signup(client, {
        "email": "reader@example.com",
        "firstName": "Reader",
        "countryCode": "US",
        "placement": "footer",
        "acquisition": {"source": "linkedin", "isFromLinkedIn": True},
    })
    assert subscribe.status_code == 201
    assert subscribe.get_json()["data"]["status"] == "confirmation_required"

    # Subscribing again with the same email updates rather than duplicates.
    again = newsletter_signup(client, {"email": "reader@example.com", "firstName": "Reader Updated"})
    assert again.status_code == 201
    assert set(again.get_json()["data"].keys()) == {"email", "status"}

    admin_view = client.get("/api/v1/newsletter/subscribers?q=reader@example.com", headers=auth_headers(admin_token))
    rows = admin_view.get_json()["data"]
    assert len(rows) == 1
    # An active subscriber's details are never changed by an unconfirmed
    # signup (anyone can type an address); the reply stays uniform.
    assert rows[0]["first_name"] == "Reader" and rows[0]["status"] == "active"

    unsub = client.post("/api/v1/newsletter/unsubscribe", json={"email": "reader@example.com"})
    assert unsub.status_code == 200

    resub = newsletter_signup(client, {"email": "reader@example.com"}, confirm=False)
    assert resub.status_code == 201
    assert resub.get_json()["data"]["status"] == "confirmation_required"


def test_newsletter_subscribe_ignores_unknown_frontend_fields(client):
    # The payload NewsletterForm.jsx sends (email, placement, consent,
    # consentTimestamp, acquisition): undeclared fields are ignored.
    subscribe = client.post(
        "/api/v1/newsletter/subscribe",
        json={
            "email": "consent@example.com",
            "placement": "footer",
            "consent": True,
            "consentTimestamp": "2026-09-21T00:00:00.000Z",
            "acquisition": {"source": "direct"},
        },
    )
    assert subscribe.status_code == 201
    assert subscribe.get_json()["data"]["status"] == "confirmation_required"


def test_newsletter_subscribe_without_consent_tick_is_refused(client, app):
    resp = client.post("/api/v1/newsletter/subscribe", json={"email": "no-tick@example.com"})
    assert resp.status_code == 422 and resp.get_json()["error"]["code"] == "newsletter_consent_required"
    from app.models.newsletter import NewsletterSubscriber

    with app.app_context():
        assert NewsletterSubscriber.query.filter_by(email="no-tick@example.com").first() is None


def test_newsletter_subscribers_list_requires_permission(client, admin_token):
    client.post("/api/v1/newsletter/subscribe", json={"email": "a@example.com", "consent": True})

    denied = client.post(
        "/api/v1/auth/register",
        json={"email": "notallowed@example.com", "password": "supersecret1", "first_name": "N", "last_name": "A"},
    )
    login = client.post(
        "/api/v1/auth/login", json={"email": "notallowed@example.com", "password": "supersecret1"}
    )
    token = login.get_json()["data"]["access_token"]
    resp = client.get("/api/v1/newsletter/subscribers", headers=auth_headers(token))
    assert resp.status_code == 403

    allowed = client.get("/api/v1/newsletter/subscribers", headers=auth_headers(admin_token))
    assert allowed.status_code == 200
    assert allowed.get_json()["meta"]["total"] == 1


def test_partnership_inquiry_sponsor_and_audience_stats(client, admin_token):
    inquiry = client.post(
        "/api/v1/partnerships/inquiries",
        json={
            "company": "Equity Bank",
            "contactName": "James Muriuki",
            "email": "james@example.com",
            "subject": "Newsletter sponsorship",
            "consentGiven": True,
        },
    )
    assert inquiry.status_code == 201

    listed = client.get("/api/v1/partnerships/inquiries", headers=auth_headers(admin_token))
    assert listed.status_code == 200
    assert listed.get_json()["meta"]["total"] == 1

    # There's no public Organizations-create endpoint yet (out of scope for
    # this phase), so seed one directly to exercise the Sponsor endpoint.
    with client.application.app_context():
        from app.extensions import db
        from app.models.people import Organization

        db.session.add(Organization(slug="kaziwave", name="Kaziwave"))
        db.session.commit()

    sponsor = client.post(
        "/api/v1/sponsors/",
        json={"campaignName": "Kaziwave Sponsorship", "organizationSlug": "kaziwave", "tier": "Gold"},
        headers=auth_headers(admin_token),
    )
    assert sponsor.status_code == 201
    assert sponsor.get_json()["data"]["organization"]["name"] == "Kaziwave"

    sponsors = client.get("/api/v1/sponsors/", headers=auth_headers(admin_token))
    assert sponsors.status_code == 200
    assert len(sponsors.get_json()["data"]) == 1

    empty_stats = client.get("/api/v1/partnerships/audience")
    assert empty_stats.status_code == 200
    assert empty_stats.get_json()["data"] == {}

    saved = client.put(
        "/api/v1/admin/settings",
        json={"settings": {"audience_stats": {"linkedinFollowers": 132000, "newsletterSubscribers": 34210}}},
        headers=auth_headers(admin_token),
    )
    assert saved.status_code == 200

    stats = client.get("/api/v1/partnerships/audience")
    assert stats.status_code == 200
    assert stats.get_json()["data"]["linkedinFollowers"] == 132000
