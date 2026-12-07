"""Batch D6b: sponsored learning programmes. Paystack and email are mocked;
every sponsor, organisation, reference and amount is FICTIONAL test data
(no real sponsorship terms)."""
import datetime as dt

import pytest

from tests.batch_d_helpers import make_org, make_program, register
from tests.test_affiliates_d6a import _buy, _member, _verify
from tests.test_course_purchases import _course
from tests.test_guest_checkout import _enable, _init, _success, sent  # noqa: F401

ADM = "/api/v1/admin/sponsorships"
DISCOUNTS = "/api/v1/admin/commerce/discounts"
TODAY = dt.datetime.now(dt.timezone.utc).date()


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


@pytest.fixture
def pm(client, app):
    return register(client, app, role="partnerships_manager")


@pytest.fixture(autouse=True)
def _on(app):
    _enable(app)


def _flags(**flags):
    from app.extensions import db
    from app.services.commerce_activation import save_activation

    save_activation(flags)
    db.session.commit()


def _sponsor(app, status="active", org_id=None, with_logo=True):
    from app.extensions import db
    from app.models.commerce import Sponsor

    org_id = org_id or make_org(app, name="Fictional Sponsor Foundation")
    sponsor = Sponsor(campaign_name="Fictional Skills Campaign", organization_id=org_id, status=status,
                      sponsor_url="https://sponsor.example.invalid/")
    if with_logo:
        sponsor.logo_media_id = _media(app, org_id=None)
    db.session.add(sponsor)
    db.session.commit()
    return sponsor.id, org_id


def _media(app, org_id=None, mime="image/png"):
    from app.extensions import db
    from app.models.media import Media

    n = Media.query.count() + 1
    media = Media(original_filename=f"fictional-logo-{n}.png", stored_filename=f"fl-{n}.png",
                  file_path=f"/tmp/fl-{n}.png", public_url=f"/uploads/fl-{n}.png", mime_type=mime,
                  alt_text="Fictional logo", organization_id=org_id)
    db.session.add(media)
    db.session.commit()
    return media.id


def _body(sponsor_id, program_id, **over):
    return {"sponsorId": sponsor_id, "target": {"type": "program", "id": program_id},
            "reference": "FICTIONAL-SPONSOR-AGREEMENT-1", "sponsorshipModel": "campaign",
            "acknowledgementLabel": "Supported by", "acknowledgementText": "Fictional acknowledgement.",
            "disclosureText": "Fictional disclosure: this course is supported by a sponsor.", **over}


def _create(client, who, body):
    res = client.post(ADM, json=body, headers=who["headers"])
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


def _status(client, who, sid, status, reason=None):
    return client.post(f"{ADM}/{sid}/status", json={"status": status, "reason": reason}, headers=who["headers"])


def _detail(client, slug, headers=None):
    return client.get(f"/api/v1/learning/{slug}", headers=headers or {}).get_json()["data"]


def _card(client, slug):
    items = client.get("/api/v1/learning?per_page=100").get_json()["data"]
    return next(i for i in items if i["slug"] == slug)


def _err(res):
    return res.status_code, (res.get_json().get("error") or {}).get("code")


# --- configuration, activation and display -------------------------------------------------------------

def test_draft_is_hidden_and_activation_needs_approved_wording(client, app, admin):
    sponsor_id, _ = _sponsor(app)
    slug, program_id = _course(app)
    body = _body(sponsor_id, program_id, disclosureText=None)
    s = _create(client, admin, body)
    assert s["status"] == "draft" and "Enter the approved disclosure text." in s["problems"]
    assert _detail(client, slug)["sponsorships"] == [] and _card(client, slug)["sponsorship"] is None
    assert _err(_status(client, admin, s["id"], "active")) == (422, "sponsorship_incomplete")
    # Wording must fit the arrangement: "Developed in partnership with" only for content development.
    res = client.patch(f"{ADM}/{s['id']}", json={"acknowledgementLabel": "Developed in partnership with"},
                       headers=admin["headers"])
    assert res.status_code == 422
    assert client.patch(f"{ADM}/{s['id']}", json={"disclosureText": "Fictional disclosure."},
                        headers=admin["headers"]).status_code == 200
    assert _status(client, admin, s["id"], "active").status_code == 200
    (shown,) = _detail(client, slug)["sponsorships"]
    assert shown["label"] == "Supported by" and shown["sponsorName"] == "Fictional Sponsor Foundation"
    assert shown["disclosure"] == "Fictional disclosure." and shown["logo"]["url"].startswith("/uploads/")
    assert "reference" not in shown and "termsSummary" not in shown  # internal terms never public
    assert _card(client, slug)["sponsorship"] == {"label": "Supported by", "sponsorName": "Fictional Sponsor Foundation"}


def test_scheduled_paused_sponsor_and_expired_are_not_shown(client, app, admin):
    from app.extensions import db
    from app.models.commerce import Sponsor
    from app.models.sponsorships import ProgramSponsorship

    sponsor_id, _ = _sponsor(app)
    slug, program_id = _course(app)
    later = (TODAY + dt.timedelta(days=10)).isoformat()
    s = _create(client, admin, _body(sponsor_id, program_id, startsOn=later))
    assert _status(client, admin, s["id"], "active").status_code == 200
    assert client.get(f"{ADM}/{s['id']}", headers=admin["headers"]).get_json()["data"]["state"] == "scheduled"
    assert _detail(client, slug)["sponsorships"] == []
    row = db.session.get(ProgramSponsorship, s["id"])
    row.starts_on = TODAY - dt.timedelta(days=5)
    db.session.commit()
    assert len(_detail(client, slug)["sponsorships"]) == 1
    db.session.get(Sponsor, sponsor_id).status = "paused"
    db.session.commit()
    assert _detail(client, slug)["sponsorships"] == []
    db.session.get(Sponsor, sponsor_id).status = "active"
    row.ends_on = TODAY - dt.timedelta(days=1)  # expired by date: no claim shown, record kept
    db.session.commit()
    assert _detail(client, slug)["sponsorships"] == []
    assert client.get(f"{ADM}/{s['id']}", headers=admin["headers"]).get_json()["data"]["state"] == "expired"
    # The course itself stays published and on sale.
    assert _detail(client, slug)["purchase"] is not None


def test_sponsorship_never_changes_price_access_circle_or_certificates(client, app, admin):
    sponsor_id, _ = _sponsor(app)
    slug, program_id = _course(app)
    member, _ = _member(client, "d6b-learner@example.invalid")
    before = _detail(client, slug, member)
    s = _create(client, admin, _body(sponsor_id, program_id))
    assert _status(client, admin, s["id"], "active").status_code == 200
    after = _detail(client, slug, member)
    for key in ("purchase", "viewerCanAccess", "requiresCircle", "certificateAvailable", "viewerMembershipLabel",
                "accessType", "lessonsPublic"):
        assert after.get(key) == before.get(key), key
    res, init = _buy(client, slug, member)
    assert res.status_code == 201 and init.call_args.kwargs["amount_subunits"] == before["purchase"]["amountMinor"]
    # "Full access" can't describe a paid course: it never makes one free.
    s2 = _create(client, admin, _body(sponsor_id, program_id, sponsorshipModel="full_access"))
    res = _status(client, admin, s2["id"], "active")
    assert _err(res) == (422, "sponsorship_incomplete")
    assert any("already free" in p for p in res.get_json()["error"]["details"]["problems"])
    free_id = make_program(app, access_type="free")
    s3 = _create(client, admin, _body(sponsor_id, free_id, sponsorshipModel="full_access",
                                      acknowledgementLabel="Sponsored by"))
    assert _status(client, admin, s3["id"], "active").status_code == 200


def test_active_details_are_frozen_and_ended_records_are_kept(client, app, admin):
    from app.models.sponsorships import ProgramSponsorship

    sponsor_id, _ = _sponsor(app)
    slug, program_id = _course(app)
    s = _create(client, admin, _body(sponsor_id, program_id))
    assert _status(client, admin, s["id"], "active").status_code == 200
    res = client.patch(f"{ADM}/{s['id']}", json={"disclosureText": "Changed."}, headers=admin["headers"])
    assert _err(res) == (409, "sponsorship_frozen")
    assert client.patch(f"{ADM}/{s['id']}", json={"reportingPermitted": True},
                        headers=admin["headers"]).status_code == 200
    assert _err(client.delete(f"{ADM}/{s['id']}", headers=admin["headers"])) == (409, "delete_restricted")
    assert _status(client, admin, s["id"], "ended").status_code == 422  # a reason is required
    assert _status(client, admin, s["id"], "ended", "Fictional campaign finished.").status_code == 200
    assert _detail(client, slug)["sponsorships"] == []
    assert _err(client.patch(f"{ADM}/{s['id']}", json={"reportingPermitted": False},
                             headers=admin["headers"])) == (409, "sponsorship_closed")
    assert _err(_status(client, admin, s["id"], "active")) == (409, "invalid_transition")
    assert ProgramSponsorship.query.get(s["id"]).disclosure_text == "Fictional disclosure: this course is supported by a sponsor."
    # The sponsor and the path can't be deleted from under the record.
    from app.models.commerce import Sponsor
    from app.extensions import db

    sponsor = db.session.get(Sponsor, sponsor_id)
    sponsor.status = "draft"
    db.session.commit()
    assert _err(client.delete(f"/api/v1/sponsors/{sponsor_id}", headers=admin["headers"])) == (409, "delete_restricted")
    # A draft sponsorship can be deleted.
    d = _create(client, admin, _body(sponsor_id, program_id))
    assert client.delete(f"{ADM}/{d['id']}", headers=admin["headers"]).status_code == 200


def test_path_sponsorship_is_shown_on_the_path_and_blocks_path_deletion(client, app, admin):
    from app.extensions import db
    from app.models.learning import LearningPath, LearningPathProgram

    sponsor_id, _ = _sponsor(app)
    _, program_id = _course(app)
    path = LearningPath(slug="fictional-sponsored-path", title="Fictional Sponsored Path", status="published",
                        description=[])
    db.session.add(path)
    db.session.flush()
    db.session.add(LearningPathProgram(learning_path_id=path.id, learning_program_id=program_id, position=0))
    db.session.commit()
    s = _create(client, admin, {**_body(sponsor_id, None), "target": {"type": "path", "id": path.id}})
    assert _status(client, admin, s["id"], "active").status_code == 200
    data = client.get(f"/api/v1/learning-paths/{path.slug}").get_json()["data"]
    assert [x["label"] for x in data["sponsorships"]] == ["Supported by"]
    res = client.delete(f"/api/v1/learning-paths/admin/{path.id}", headers=admin["headers"])
    assert _err(res) == (409, "delete_restricted")


# --- logo and media -------------------------------------------------------------------------------

def test_logo_must_be_an_image_from_wsf_or_the_sponsor(client, app, admin):
    sponsor_id, sponsor_org = _sponsor(app, with_logo=False)
    _, program_id = _course(app)
    other_org = make_org(app, name="Fictional Other Academy")
    foreign = _media(app, org_id=other_org)
    pdf = _media(app, mime="application/pdf")
    own = _media(app, org_id=sponsor_org)
    for bad in (foreign, pdf):
        res = client.post(ADM, json=_body(sponsor_id, program_id, logoMediaId=bad), headers=admin["headers"])
        assert res.status_code == 422, res.get_json()
    s = _create(client, admin, _body(sponsor_id, program_id, logoMediaId=own))
    assert s["logoMediaId"] == own


# --- sponsored discount interaction ------------------------------------------------------------

def test_linked_code_works_only_while_the_sponsorship_is_live(client, app, admin, fin, sent):
    _flags(discountCodes=True)
    sponsor_id, _ = _sponsor(app)
    slug, program_id = _course(app)
    _, other_id = _course(app)
    member, _ = _member(client, "d6b-buyer@example.invalid")
    wide = client.post(DISCOUNTS, json={"code": "FICTWIDE", "label": "Fictional wide", "kind": "percentage",
                                        "percentBps": 2000, "status": "enabled", "scope": "all"},
                       headers=fin["headers"]).get_json()["data"]
    code = client.post(DISCOUNTS, json={"code": "FICTSPONSOR", "label": "Fictional sponsored", "kind": "percentage",
                                        "percentBps": 2000, "status": "enabled", "scope": "selected",
                                        "targets": [{"type": "course", "id": program_id}]},
                       headers=fin["headers"]).get_json()["data"]
    s = _create(client, admin, _body(sponsor_id, program_id, sponsorshipModel="subsidised_access"))
    # Linking a code changes what customers pay, so it needs finance.manage.
    res = client.patch(f"{ADM}/{s['id']}", json={"discountCodeId": code["id"]}, headers=admin["headers"])
    assert _err(res) == (403, "forbidden")  # partnerships.manage alone can't
    assert client.patch(f"{ADM}/{s['id']}", json={"discountCodeId": code["id"]},
                        headers=fin["headers"]).status_code == 403  # finance alone can't manage sponsorships
    fin_pm = register(client, app, role="finance_manager")
    from app.extensions import db
    from app.models.user import Role, User

    user = db.session.get(User, fin_pm["id"])
    user.roles.append(Role.query.filter_by(name="partnerships_manager").first())
    db.session.commit()
    res = client.patch(f"{ADM}/{s['id']}", json={"discountCodeId": wide["id"]}, headers=fin_pm["headers"])
    assert res.status_code == 422  # a sponsored code must be limited to the sponsored courses
    res = client.patch(f"{ADM}/{s['id']}", json={"discountCodeId": code["id"]}, headers=fin_pm["headers"])
    assert res.status_code == 200, res.get_json()
    # Draft sponsorship: the code is not usable yet.
    res, _ = _buy(client, slug, member, discountCode="FICTSPONSOR")
    assert _err(res) == (422, "sponsored_discounts_disabled")
    _flags(discountCodes=True, sponsoredDiscounts=True)
    res, _ = _buy(client, slug, member, discountCode="FICTSPONSOR")
    assert _err(res) == (422, "sponsorship_inactive")
    assert _status(client, admin, s["id"], "active").status_code == 200
    res, init = _buy(client, slug, member, discountCode="FICTSPONSOR")
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    paid = init.call_args.kwargs["amount_subunits"]
    _verify(client, app, reference, member)
    # The code still can't be used on other courses.
    from app.models.learning import LearningProgram

    other_slug = db.session.get(LearningProgram, other_id).slug
    res, _ = _buy(client, other_slug, member, discountCode="FICTSPONSOR")
    assert _err(res) == (422, "discount_not_eligible")
    # After the sponsorship ends, no new subsidised checkout; the purchase stands.
    assert _status(client, admin, s["id"], "ended", "Fictional budget used.").status_code == 200
    second, _ = _member(client, "d6b-buyer2@example.invalid")
    res, _ = _buy(client, slug, second, discountCode="FICTSPONSOR")
    assert _err(res) == (422, "sponsorship_inactive")
    from app.models.resource import ResourcePayment

    payment = ResourcePayment.query.filter_by(reference=reference).one()
    assert payment.amount_subunits == paid == 490000 * 8 // 10
    assert _detail(client, slug, member)["viewerCanAccess"] is True
    report = client.get(f"{ADM}/{s['id']}/report", headers=admin["headers"]).get_json()["data"]
    assert report["sponsoredCode"] == {"redemptions": None}  # 1 use: withheld as a small group


# --- permissions and editorial independence ------------------------------------------------------

def test_only_partnership_staff_manage_sponsorships_and_sponsors_get_no_rights(client, app, admin, fin, pm):
    sponsor_id, _ = _sponsor(app)
    _, program_id = _course(app)
    member, uid = _member(client, "d6b-member@example.invalid")
    assert client.get(ADM, headers=member).status_code == 403
    assert client.post(ADM, json=_body(sponsor_id, program_id), headers=member).status_code == 403
    assert client.get(ADM, headers=fin["headers"]).status_code == 403
    s = _create(client, pm, _body(sponsor_id, program_id))
    assert _status(client, pm, s["id"], "active").status_code == 200
    # The sponsorship granted nobody a role or a permission.
    from app.models.user import User

    roles_after = sorted(r.name for r in User.query.get(uid).roles)
    assert roles_after in ([], ["member"])
    assert client.get("/api/v1/admin/learning/programs", headers=member).status_code in (401, 403, 404)


# --- reporting ---------------------------------------------------------------------------------------

def _learners(app, program_id, n, completed=0, at=None):
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.user import User

    at = at or dt.datetime.now(dt.timezone.utc)
    start = User.query.count()
    for i in range(n):
        user = User(email=f"d6b-report-{start + i}@example.invalid", first_name="Fictional", last_name="Learner")
        user.set_password("supersecret1")
        db.session.add(user)
        db.session.flush()
        db.session.add(LearningEnrollment(user_id=user.id, learning_program_id=program_id, status="active",
                                          enrolled_at=at, completed_at=at if i < completed else None))
    db.session.commit()


def test_report_is_aggregate_withholds_small_groups_and_survives_the_end(client, app, admin):
    sponsor_id, _ = _sponsor(app)
    _, program_id = _course(app)
    s = _create(client, admin, _body(sponsor_id, program_id, startsOn=(TODAY - dt.timedelta(days=30)).isoformat()))
    assert _err(client.get(f"{ADM}/{s['id']}/report", headers=admin["headers"])) == (409, "sponsorship_draft")
    assert _status(client, admin, s["id"], "active").status_code == 200
    _learners(app, program_id, 7, completed=3)
    _learners(app, program_id, 4, at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=90))  # before the window
    res = client.get(f"{ADM}/{s['id']}/report", headers=admin["headers"])
    report = res.get_json()["data"]
    total = report["total"]
    assert total["enrolled"] == 7 and total["completed"] is None and total["inProgress"] is None
    assert total["completionRate"] == 42 and total["suppressed"] is True
    assert "@" not in res.get_data(as_text=True)  # no learner emails anywhere
    assert report["reportingPermitted"] is False
    assert _status(client, admin, s["id"], "ended", "Fictional campaign finished.").status_code == 200
    _learners(app, program_id, 6)  # after the end: outside the sponsorship window? same day, so included
    after = client.get(f"{ADM}/{s['id']}/report", headers=admin["headers"]).get_json()["data"]
    assert after["total"]["enrolled"] == 13
    assert after["period"]["to"] == TODAY.isoformat()


def test_report_hides_tiny_cohorts_entirely(client, app, admin):
    sponsor_id, _ = _sponsor(app)
    _, program_id = _course(app)
    s = _create(client, admin, _body(sponsor_id, program_id))
    assert _status(client, admin, s["id"], "active").status_code == 200
    _learners(app, program_id, 2, completed=1)
    total = client.get(f"{ADM}/{s['id']}/report", headers=admin["headers"]).get_json()["data"]["total"]
    assert total == {"enrolled": None, "completed": None, "inProgress": None, "engaged": 0,
                     "completionRate": None, "suppressed": True}
