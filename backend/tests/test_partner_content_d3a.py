"""Batch D3a: partner-authored drafts, staff review and scoped media.

Two FICTIONAL partners ("Fictional Academy ...", example.test people) are
used to prove isolation (D3.9). Nothing here touches a real organization,
course or learner."""
import pytest

from tests.batch_d_helpers import make_org, make_program, register
from tests.test_learning_cms import _base_payload, instructor_slug  # noqa: F401  (fixture)

COM = "/api/v1/admin/commerce"
P = "/api/v1/partner/partners"
STUDIO = "/api/v1/learning/admin/programs"


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


def _partner(client, app, admin, status="approved"):
    org_id = make_org(app)
    res = client.post(f"{COM}/partners", json={"organizationId": org_id, "partnershipModel": "hosted"},
                      headers=admin["headers"])
    assert res.status_code == 201, res.get_json()
    pid = res.get_json()["data"]["id"]
    for s in ("under_review", "approved", "active")[: ("under_review", "approved", "active").index(status) + 1]:
        r = client.post(f"{COM}/partners/{pid}/status", json={"status": s}, headers=admin["headers"])
        assert r.status_code == 200, r.get_json()
    return {"org_id": org_id, "partner_id": pid}


def _member(client, app, admin, partner, role="content_editor"):
    user = register(client, app)
    r = client.post(f"{COM}/partners/{partner['partner_id']}/members", json={"email": user["email"], "role": role},
                    headers=admin["headers"])
    assert r.status_code == 201, r.get_json()
    user["member_id"] = r.get_json()["data"]["id"]
    return user


@pytest.fixture
def two(client, app, admin):
    a, b = _partner(client, app, admin), _partner(client, app, admin)
    a["editor"], b["editor"] = _member(client, app, admin, a), _member(client, app, admin, b)
    return a, b


def _draft(client, partner, **body):
    r = client.post(f"{P}/{partner['partner_id']}/programs",
                    json={"title": "Fictional Partner Draft", **body}, headers=partner["editor"]["headers"])
    assert r.status_code == 201, r.get_json()
    return r.get_json()["data"]


def _curriculum(client, partner, prog_id, text="Fictional lesson text."):
    return client.put(f"{P}/{partner['partner_id']}/programs/{prog_id}/curriculum", headers=partner["editor"]["headers"],
                      json={"modules": [{"title": "Fictional module", "lessons": [
                          {"title": "Fictional lesson", "lessonType": "text",
                           "content": [{"type": "paragraph", "text": text}]}]}]})


def _program(prog_id):
    from app.extensions import db
    from app.models.learning import LearningProgram

    db.session.expire_all()
    return db.session.get(LearningProgram, prog_id)


def _media(org_id=None, name="fict"):
    from app.extensions import db
    from app.models.media import Media

    m = Media(original_filename=f"{name}.png", stored_filename=f"{name}.webp", file_path=f"x/{name}.webp",
              public_url=f"/media/originals/{name}.webp", mime_type="image/webp", organization_id=org_id)
    db.session.add(m)
    db.session.commit()
    return m.id


def _submit(client, partner, prog_id):
    return client.post(f"{P}/{partner['partner_id']}/programs/{prog_id}/review/submit", json={},
                       headers=partner["editor"]["headers"])


# --- drafts and locked commercial settings --------------------------------------------------------

def test_partner_draft_is_scoped_and_commercially_locked(client, app, two):
    a, _ = two
    data = _draft(client, a, subtitle="Fictional subtitle")
    p = _program(data["id"])
    assert p.provider_organization_id == a["org_id"] and p.review_status == "draft" and p.status == "draft"
    assert p.access_type == "product" and p.product_id is None and not p.certificate_enabled and not p.featured


@pytest.mark.parametrize("field", ["status", "accessType", "productSlug", "certificateEnabled", "featured",
                                  "providerOrganizationSlug", "lifetimeAccess", "primaryInstructorSlug"])
def test_partner_cannot_set_commercial_or_publishing_fields(client, app, two, field):
    a, _ = two
    prog = _draft(client, a)
    r = client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={field: "published"},
                     headers=a["editor"]["headers"])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "field_not_allowed"
    r = client.post(f"{P}/{a['partner_id']}/programs", json={"title": "X", field: True},
                    headers=a["editor"]["headers"])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "field_not_allowed"


def test_import_ignores_commercial_keys(client, app, two):
    a, b = two
    doc = {"format": "wsf-program", "version": 1,
           "program": {"title": "Fictional Imported Course", "status": "published", "accessType": "free",
                       "featured": True, "certificateEnabled": True,
                       "providerOrganizationSlug": "fictional-other-org"},
           "modules": [{"title": "M", "lessons": [{"title": "L", "lessonType": "text",
                                                    "content": [{"type": "paragraph", "text": "Fictional."}]}]}]}
    r = client.post(f"{P}/{a['partner_id']}/programs/import", json={"document": doc}, headers=a["editor"]["headers"])
    assert r.status_code == 201, r.get_json()
    p = _program(r.get_json()["data"]["program"]["id"])
    assert p.provider_organization_id == a["org_id"] and p.status == "draft" and p.access_type == "product"
    assert not p.featured and not p.certificate_enabled and p.review_status == "draft"


# --- isolation between partners ------------------------------------------------------------------

def test_partner_cannot_see_or_edit_another_partners_course(client, app, two):
    a, b = two
    prog = _draft(client, b)
    h = a["editor"]["headers"]
    assert client.get(f"{P}/{a['partner_id']}/programs/{prog['id']}", headers=h).status_code == 404
    assert client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Hijack"},
                        headers=h).status_code == 404
    assert _curriculum(client, a, prog["id"]).status_code == 404
    assert client.post(f"{P}/{a['partner_id']}/programs/{prog['id']}/review/submit", headers=h).status_code == 404
    # Naming the other partner in the URL: not a member -> 404, existence not revealed.
    assert client.get(f"{P}/{b['partner_id']}/programs", headers=h).status_code == 404
    assert client.get(f"{P}/{b['partner_id']}/programs/{prog['id']}", headers=h).status_code == 404
    listed = client.get(f"{P}/{a['partner_id']}/programs", headers=h).get_json()["data"]
    assert prog["id"] not in [row["id"] for row in listed]
    assert _program(prog["id"]).title == "Fictional Partner Draft"


def test_partner_cannot_touch_wsf_courses_or_studio(client, app, two):
    a, _ = two
    wsf_id = make_program(app, None, status="draft")
    own_wsf = make_program(app, a["org_id"], status="draft")  # WSF-made course for this org
    h = a["editor"]["headers"]
    assert client.get(f"{P}/{a['partner_id']}/programs/{wsf_id}", headers=h).status_code == 404
    # A course WSF built for this organization stays in Studio: not listed, read or edited here.
    assert client.get(f"{P}/{a['partner_id']}/programs/{own_wsf}", headers=h).status_code == 404
    assert client.patch(f"{P}/{a['partner_id']}/programs/{own_wsf}", json={"title": "X"}, headers=h).status_code == 404
    assert own_wsf not in [r["id"] for r in client.get(f"{P}/{a['partner_id']}/programs", headers=h).get_json()["data"]]
    for url in (STUDIO, f"{STUDIO}/{wsf_id}", f"{COM}/partners", f"{COM}/reviews", "/api/v1/admin/finance/sales"):
        assert client.get(url, headers=h).status_code == 403, url
    assert client.patch(f"{STUDIO}/{own_wsf}", json={"title": "X"}, headers=h).status_code == 403


def test_partner_media_is_scoped(client, app, two):
    a, b = two
    mine, theirs, wsf = _media(a["org_id"], "a1"), _media(b["org_id"], "b1"), _media(None, "w1")
    listed = client.get(f"{P}/{a['partner_id']}/media", headers=a["editor"]["headers"]).get_json()["data"]
    assert [m["id"] for m in listed] == [mine]
    prog = _draft(client, a)
    url = f"{P}/{a['partner_id']}/programs/{prog['id']}"
    for other in (theirs, wsf):
        r = client.patch(url, json={"heroMediaId": other}, headers=a["editor"]["headers"])
        assert r.status_code == 422 and r.get_json()["error"]["code"] == "media_not_owned", r.get_json()
        image = {"type": "image", "alt": "x", "media": {"id": other, "mediaPath": f"/media/originals/{'b1' if other == theirs else 'w1'}.webp"}}
        r = client.patch(url, json={"overview": [image]}, headers=a["editor"]["headers"])
        assert r.status_code == 422 and r.get_json()["error"]["code"] == "media_not_owned"
    # Citing another organization's file by path alone is caught too.
    r = client.patch(url, json={"overview": [{"type": "image", "alt": "x", "media": {"mediaPath": "/media/originals/b1.webp"}}]},
                     headers=a["editor"]["headers"])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "media_not_owned"
    r = client.patch(url, json={"heroMediaId": mine}, headers=a["editor"]["headers"])
    assert r.status_code == 200, r.get_json()
    assert _program(prog["id"]).hero_media_id == mine


# --- roles, membership, partner status ----------------------------------------------------------

def test_roles_limit_content_actions(client, app, admin, two):
    a, _ = two
    viewer = _member(client, app, admin, a, role="reporting_viewer")
    finance = _member(client, app, admin, a, role="finance_viewer")
    prog = _draft(client, a)
    assert client.get(f"{P}/{a['partner_id']}/programs/{prog['id']}", headers=viewer["headers"]).status_code == 200
    assert client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Y"},
                        headers=viewer["headers"]).status_code == 403
    assert client.get(f"{P}/{a['partner_id']}/programs", headers=finance["headers"]).status_code == 403
    assert client.post(f"{P}/{a['partner_id']}/programs", json={"title": "Z"},
                       headers=finance["headers"]).status_code == 403
    # A content editor cannot manage members, agreements, status or finance.
    h = a["editor"]["headers"]
    assert client.post(f"{COM}/partners/{a['partner_id']}/members", json={"email": "x@example.test", "role": "owner"},
                       headers=h).status_code == 403
    assert client.post(f"{COM}/partners/{a['partner_id']}/status", json={"status": "active"},
                       headers=h).status_code == 403
    assert client.get(f"{P}/{a['partner_id']}/balances", headers=h).status_code == 403


def test_removed_member_loses_access_and_history_stays(client, app, admin, two):
    a, _ = two
    prog = _draft(client, a)
    assert _submit(client, a, prog["id"]).status_code == 200
    r = client.delete(f"{COM}/partners/{a['partner_id']}/members/{a['editor']['member_id']}", headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    assert client.get(f"{P}/{a['partner_id']}/programs/{prog['id']}", headers=a["editor"]["headers"]).status_code == 404
    from app.models.partners import LearningProgramReview

    actions = [r.action for r in LearningProgramReview.query.filter_by(learning_program_id=prog["id"])]
    assert actions == ["created", "submitted"]
    assert _program(prog["id"]).provider_organization_id == a["org_id"]  # the course stays with the organization


def test_suspended_partner_can_read_but_not_edit(client, app, admin, two):
    a, _ = two
    prog = _draft(client, a)
    for s in ("active", "suspended"):
        assert client.post(f"{COM}/partners/{a['partner_id']}/status", json={"status": s, "reason": "Fictional test"},
                           headers=admin["headers"]).status_code == 200
    h = a["editor"]["headers"]
    assert client.get(f"{P}/{a['partner_id']}/programs/{prog['id']}", headers=h).status_code == 200
    r = client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Y"}, headers=h)
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "partner_not_editing"
    assert client.post(f"{P}/{a['partner_id']}/programs", json={"title": "Y"}, headers=h).status_code == 403


# --- review workflow and the publish gate --------------------------------------------------------

def test_review_workflow_and_publish_gate(client, app, admin, two, instructor_slug):  # noqa: F811
    a, _ = two
    prog = _draft(client, a)
    pid = prog["id"]
    assert _curriculum(client, a, pid).status_code == 200
    from app.extensions import db
    from app.models.people import Organization

    org = db.session.get(Organization, a["org_id"])
    publish = _base_payload(instructor_slug, title="Fictional Partner Draft", status="published",
                            providerOrganizationSlug=org.slug, overview=[], learningOutcomes=[], audience=[])
    publish.pop("programType")

    # Not approved: Studio can't publish, whatever its permissions.
    r = client.patch(f"{STUDIO}/{pid}", json=publish, headers=admin["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "partner_review_required"
    assert _program(pid).status == "draft"

    assert _submit(client, a, pid).status_code == 200
    # Locked while under review.
    r = client.patch(f"{P}/{a['partner_id']}/programs/{pid}", json={"title": "Y"}, headers=a["editor"]["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "locked_for_review"
    queue = client.get(f"{COM}/reviews", headers=admin["headers"]).get_json()["data"]
    assert pid in [row["id"] for row in queue if row["reviewStatus"] == "submitted"]
    # A partner member can't approve their own course.
    assert client.post(f"{COM}/reviews/{pid}/approve", headers=a["editor"]["headers"]).status_code == 403

    # Changes requested -> partner edits -> resubmit -> approve.
    assert client.post(f"{COM}/reviews/{pid}/request-changes", json={}, headers=admin["headers"]).status_code == 422
    r = client.post(f"{COM}/reviews/{pid}/request-changes", json={"notes": "Fictional: add outcomes."},
                    headers=admin["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["reviewStatus"] == "changes_requested"
    assert client.patch(f"{P}/{a['partner_id']}/programs/{pid}", json={"learningOutcomes": ["Fictional outcome"]},
                        headers=a["editor"]["headers"]).status_code == 200
    assert _submit(client, a, pid).status_code == 200
    r = client.post(f"{COM}/reviews/{pid}/approve", json={"notes": "Fictional approval"}, headers=admin["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["approvedVersionIsCurrent"] is True
    detail = client.get(f"{COM}/reviews/{pid}", headers=admin["headers"]).get_json()["data"]
    assert [h["action"] for h in detail["history"]] == ["created", "submitted", "changes_requested", "submitted",
                                                       "approved"]
    assert any(c["item"] == "Curriculum" for c in detail["checklist"])

    # Approved content changes behind the approval (e.g. a DB-level edit): publish is refused.
    p = _program(pid)
    p.modules[0].lessons[0].content = [{"type": "paragraph", "text": "Unreviewed fictional text."}]
    db.session.commit()
    r = client.patch(f"{STUDIO}/{pid}", json=publish, headers=admin["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "partner_review_required"
    p = _program(pid)
    p.modules[0].lessons[0].content = [{"type": "paragraph", "text": "Fictional lesson text."}]
    db.session.commit()

    # Exact approved content: the gate passes (publishing then needs WSF's own set-up: a product).
    r = client.patch(f"{STUDIO}/{pid}", json={**publish, "accessType": "free"}, headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    p = _program(pid)
    assert p.status == "published" and p.review_status == "published"
    # Published: the partner can no longer edit or resubmit, and staff can't reopen it for edits.
    r = client.patch(f"{P}/{a['partner_id']}/programs/{pid}", json={"title": "Y"}, headers=a["editor"]["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "published_locked"
    assert _curriculum(client, a, pid).status_code == 409
    r = client.post(f"{COM}/reviews/{pid}/request-changes", json={"notes": "x"}, headers=admin["headers"])
    assert r.status_code == 409


def test_review_history_is_append_only(client, app, two):
    a, _ = two
    prog = _draft(client, a)
    from sqlalchemy.exc import DBAPIError

    from app.extensions import db
    from app.models.partners import LearningProgramReview

    row = LearningProgramReview.query.filter_by(learning_program_id=prog["id"]).first()
    row.notes = "tampered"
    with pytest.raises(DBAPIError):
        db.session.commit()
    db.session.rollback()


def test_withdraw_unlocks_editing(client, app, two):
    a, _ = two
    prog = _draft(client, a)
    assert _submit(client, a, prog["id"]).status_code == 200
    r = client.post(f"{P}/{a['partner_id']}/programs/{prog['id']}/review/withdraw", headers=a["editor"]["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["reviewStatus"] == "draft"
    assert client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Fictional renamed"},
                        headers=a["editor"]["headers"]).status_code == 200


def test_wsf_courses_publish_unchanged(client, app, admin, instructor_slug):  # noqa: F811
    r = client.post(STUDIO, json=_base_payload(instructor_slug), headers=admin["headers"])
    assert r.status_code == 201
    pid = r.get_json()["data"]["id"]
    r = client.patch(f"{STUDIO}/{pid}", json=_base_payload(instructor_slug, status="published"), headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    assert _program(pid).review_status is None


def test_partner_cannot_reach_other_finance_contracts_or_certificates(client, app, admin, two):
    a, b = two
    owner = _member(client, app, admin, a, role="owner")
    h = owner["headers"]
    for path in ("balances", "payouts", "statements"):
        assert client.get(f"{P}/{a['partner_id']}/{path}", headers=h).status_code == 200
        assert client.get(f"{P}/{b['partner_id']}/{path}", headers=h).status_code == 404
    # Draft agreement for A: its own owner can neither approve nor activate it, nor change roles.
    prog_id = make_program(app, a["org_id"], price=2500)
    from tests.batch_d_helpers import full_agreement_body

    r = client.post(f"{COM}/partners/{a['partner_id']}/agreements", json=full_agreement_body([prog_id]),
                    headers=admin["headers"])
    assert r.status_code == 201, r.get_json()
    agreement_id = r.get_json()["data"]["id"]
    for action in ("approve", "activate"):
        assert client.post(f"{COM}/agreements/{agreement_id}/{action}", headers=h).status_code == 403
    assert client.put(f"{COM}/partners/{a['partner_id']}/members/{owner['member_id']}", json={"role": "owner"},
                      headers=a["editor"]["headers"]).status_code == 403
    # Certificates: never settable by a partner; a partner draft is created with them off.
    prog = _draft(client, a)
    r = client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"certificateEnabled": True}, headers=h)
    assert r.status_code == 422
    from app.services.learning_certificates import program_issues_certificates

    assert program_issues_certificates(_program(prog["id"])) is False


def test_unpublished_partner_course_can_be_reopened_for_revision(client, app, admin, two):
    from app.extensions import db

    a, _ = two
    prog = _draft(client, a)
    p = _program(prog["id"])
    p.review_status, p.status = "published", "draft"  # published earlier, since unpublished by WSF
    db.session.commit()
    r = client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Y"}, headers=a["editor"]["headers"])
    assert r.status_code == 409
    r = client.post(f"{COM}/reviews/{prog['id']}/request-changes", json={"notes": "Fictional revision"},
                    headers=admin["headers"])
    assert r.status_code == 200 and r.get_json()["data"]["reviewStatus"] == "changes_requested"
    assert client.patch(f"{P}/{a['partner_id']}/programs/{prog['id']}", json={"title": "Fictional revised"},
                        headers=a["editor"]["headers"]).status_code == 200


def test_deleting_an_actor_account_keeps_append_only_records(client, app, two):
    """The database-level account deletion (SET NULL of actor links) works on
    every append-only table, including a finalized statement, and keeps the
    records themselves."""
    import datetime as dt

    from sqlalchemy import text

    from app.extensions import db
    from app.models.finance import FinancialStatement
    from app.models.partners import LearningProgramReview

    a, _ = two
    staff = register(client, app)
    prog = _draft(client, a)
    utc = dt.timezone.utc
    stmt = FinancialStatement(party_type="partner", party_id=a["partner_id"], currency="KES", period="2026-10",
                              timezone="UTC", period_start_utc=dt.datetime(2026, 10, 1, tzinfo=utc),
                              period_end_utc=dt.datetime(2026, 11, 1, tzinfo=utc), snapshot={"fictional": True},
                              finalized_by_id=staff["id"])
    review = LearningProgramReview(learning_program_id=prog["id"], action="approved", created_by_id=staff["id"])
    db.session.add_all([stmt, review])
    db.session.commit()
    stmt_id, review_id = stmt.id, review.id
    db.session.execute(text("DELETE FROM users WHERE id = :id"), {"id": staff["id"]})
    db.session.commit()
    db.session.expire_all()
    assert db.session.get(FinancialStatement, stmt_id).finalized_by_id is None
    assert db.session.get(FinancialStatement, stmt_id).snapshot == {"fictional": True}
    assert db.session.get(LearningProgramReview, review_id).created_by_id is None
    # Anything else is still refused.
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError, match="append-only"):
        db.session.execute(text("UPDATE financial_statements SET snapshot = '{}' WHERE id = :id"), {"id": stmt_id})
    db.session.rollback()
