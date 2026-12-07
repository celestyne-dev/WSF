"""Batch D2: partner programmes sold through the EXISTING course checkout.
Paystack and email are mocked; every organization, term and amount is
FICTIONAL test data."""
from unittest.mock import patch

import pytest

from tests.batch_d_helpers import active_partner, make_org, make_program, register
from tests.test_guest_checkout import _enable, _init, _success, sent  # noqa: F401  (fixture)

COM = "/api/v1/admin/commerce"
FIN = "/api/v1/admin/finance"


@pytest.fixture
def admin(client, app):
    return register(client, app, role="admin")


@pytest.fixture
def fin(client, app):
    return register(client, app, role="finance_manager")


def _switch(client, fin, on=True):
    r = client.put(f"{COM}/activation", json={"partnerCheckout": on}, headers=fin["headers"])
    assert r.status_code == 200, r.get_json()


def _ready(client, app, admin, fin, **over):
    """An active, financially eligible fictional partner with an active
    agreement over a KES 2,500 programme, and partner checkout switched on."""
    _enable(app)
    ids = active_partner(client, app, admin, fin, **over)
    r = client.put(f"{COM}/partners/{ids['partner_id']}", json={"financiallyEligible": True}, headers=admin["headers"])
    assert r.status_code == 200, r.get_json()
    _switch(client, fin)
    return ids


def _slug(app, program_id):
    from app.extensions import db
    from app.models.learning import LearningProgram

    with app.app_context():
        return db.session.get(LearningProgram, program_id).slug


def _buy(client, buyer, slug):
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/courses/{slug}", headers=buyer["headers"])
    return res, init


def _verify(client, app, buyer, reference, fees=None):
    result = _success(app, reference, **({"fees": fees} if fees is not None else {}))
    with patch("app.services.resource_payments.verify_transaction", return_value=result):
        return client.get(f"/api/v1/resources/payments/{reference}", headers=buyer["headers"]).get_json()["data"]


def _sales(app, reference):
    """(sale rows, the partner's derived earnings per sale)."""
    from app.models.finance import PartnerSale
    from app.services.partner_sales import desired_partner_total

    with app.app_context():
        sales = PartnerSale.query.filter_by(payment_reference=reference).all()
        return [(s.id, s.partner_share_minor, s.agreement_version, s.charged_minor) for s in sales], \
            [("partner_earnings", desired_partner_total(s)) for s in sales]


def test_partner_checkout_is_off_by_default(client, app, admin, fin):
    _enable(app)
    ids = active_partner(client, app, admin, fin)
    client.put(f"{COM}/partners/{ids['partner_id']}", json={"financiallyEligible": True}, headers=admin["headers"])
    buyer = register(client, app)
    res, init = _buy(client, buyer, _slug(app, ids["program_id"]))
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "course_not_payable" and not init.called
    page = client.get(f"/api/v1/learning/{_slug(app, ids['program_id'])}").get_json()["data"]
    assert not page.get("coursePricing") and not page.get("pricing")


def test_verified_partner_purchase_records_sale_once(client, app, admin, fin, sent):
    from app.models.learning_enrollment import LearningEnrollment

    ids = _ready(client, app, admin, fin)
    buyer = register(client, app)
    res, init = _buy(client, buyer, _slug(app, ids["program_id"]))
    assert res.status_code == 201, res.get_json()
    assert init.call_args.kwargs["amount_subunits"] == 250000  # the server price, never the request
    reference = res.get_json()["data"]["reference"]
    status = _verify(client, app, buyer, reference)
    assert status["status"] == "consumed"
    sales, entries = _sales(app, reference)
    # Fictional 6000 bps of KES 2,500.00 = KES 1,500.00; no deduction agreed.
    assert sales == [(sales[0][0], 150000, 1, 250000)] and entries == [("partner_earnings", 150000)]
    assert LearningEnrollment.query.filter_by(user_id=buyer["id"], learning_program_id=ids["program_id"]).count() == 1
    # Replays (poll again, webhook path) never record a second sale.
    from app.services.resource_payments import consume_verified_resource_payment

    with app.app_context():
        assert consume_verified_resource_payment(reference)["outcome"] == "already_consumed"
    _verify(client, app, buyer, reference)
    assert len(_sales(app, reference)[0]) == 1 and len(_sales(app, reference)[1]) == 1


def test_terms_are_frozen_at_checkout_start(client, app, admin, fin, sent):
    ids = _ready(client, app, admin, fin)
    buyer = register(client, app)
    reference = _buy(client, buyer, _slug(app, ids["program_id"]))[0].get_json()["data"]["reference"]
    # A new agreement version (fictional 5000 bps) is activated before the payment is verified.
    draft = client.post(f"{COM}/agreements/{ids['agreement_id']}/new-version", headers=admin["headers"]).get_json()["data"]
    assert client.put(f"{COM}/agreements/{draft['id']}", json={"partnerShareBps": 5000},
                      headers=admin["headers"]).status_code == 200
    for action in ("approve", "activate"):
        assert client.post(f"{COM}/agreements/{draft['id']}/{action}", headers=fin["headers"]).status_code == 200
    _verify(client, app, buyer, reference)
    sales, _ = _sales(app, reference)
    assert sales[0][1] == 150000 and sales[0][2] == 1  # still version 1's 6000 bps
    # A purchase started now uses version 2.
    buyer2 = register(client, app)
    ref2 = _buy(client, buyer2, _slug(app, ids["program_id"]))[0].get_json()["data"]["reference"]
    _verify(client, app, buyer2, ref2)
    assert _sales(app, ref2)[0][0][1:3] == (125000, 2)


def test_actual_paystack_fee_is_deducted_only_when_agreed(client, app, admin, fin, sent):
    ids = _ready(client, app, admin, fin, deductions=["processing_fee"])
    buyer = register(client, app)
    reference = _buy(client, buyer, _slug(app, ids["program_id"]))[0].get_json()["data"]["reference"]
    _verify(client, app, buyer, reference, fees=7250)  # fictional fee reported by the provider
    _, entries = _sales(app, reference)
    # The split at sale is of the amount charged (150000); the actual fee lowers
    # the earnings: floor((250000 - 7250) * 6000 / 10000) = 145650.
    sales, _ = _sales(app, reference)
    assert sales[0][1] == 150000 and entries == [("partner_earnings", 145650)]


@pytest.mark.parametrize("problem", ["not_eligible", "suspended", "currency", "model", "no_agreement"])
def test_every_prerequisite_is_required(client, app, admin, fin, problem):
    over = {"currencies": ["USD"]} if problem == "currency" else {}
    ids = _ready(client, app, admin, fin, **over)
    if problem == "not_eligible":
        client.put(f"{COM}/partners/{ids['partner_id']}", json={"financiallyEligible": False}, headers=admin["headers"])
    elif problem == "suspended":
        assert client.post(f"{COM}/partners/{ids['partner_id']}/status", json={"status": "suspended", "reason": "Test"},
                           headers=admin["headers"]).status_code == 200
    elif problem == "model":
        from app.extensions import db
        from app.models.partners import PartnerAgreement

        with app.app_context():  # bypass the freeze only to simulate a non-revenue model
            from sqlalchemy import text

            db.session.execute(text("ALTER TABLE partner_agreements DISABLE TRIGGER trg_partner_agreement_freeze"))
            db.session.get(PartnerAgreement, ids["agreement_id"]).partnership_model = "external_listing"
            db.session.commit()
            db.session.execute(text("ALTER TABLE partner_agreements ENABLE TRIGGER trg_partner_agreement_freeze"))
            db.session.commit()
    elif problem == "no_agreement":
        assert client.post(f"{COM}/agreements/{ids['agreement_id']}/suspend", json={"reason": "Test"},
                           headers=fin["headers"]).status_code == 200
    buyer = register(client, app)
    res, init = _buy(client, buyer, _slug(app, ids["program_id"]))
    assert res.status_code == 422 and not init.called, problem


def test_unpartnered_provider_program_is_never_sold(client, app, admin, fin):
    _enable(app)
    _switch(client, fin)
    program_id = make_program(app, make_org(app), price=2500)
    res, init = _buy(client, register(client, app), _slug(app, program_id))
    assert res.status_code == 422 and not init.called


def test_course_page_shows_partner_disclosures(client, app, admin, fin):
    ids = _ready(client, app, admin, fin)
    from app.models.learning import LearningProgram
    from app.services.course_purchases import public_course_pricing

    with app.app_context():
        pricing = public_course_pricing(LearningProgram.query.get(ids["program_id"]))
    partner = pricing["partner"]
    assert partner["providerName"].startswith("Fictional Academy")
    assert partner["supportContact"] == "help@example.test" and partner["refundTermsUrl"] == "/refund-policy"
    assert partner["membershipNote"] == "Not included in WSF Circle or WSF Lifetime."
    assert partner["certificate"] is None  # off unless explicitly approved


def test_full_refund_can_end_access_partial_cannot(client, app, admin, fin, sent):
    from app.models.finance import PartnerSale
    from app.models.resource import ResourcePurchase

    ids = _ready(client, app, admin, fin)
    buyer = register(client, app)
    reference = _buy(client, buyer, _slug(app, ids["program_id"]))[0].get_json()["data"]["reference"]
    _verify(client, app, buyer, reference)
    with app.app_context():
        sale_id = PartnerSale.query.filter_by(payment_reference=reference).one().id
    # The Digital orders refund path refuses partner sales (the sale's refund record would be skipped).
    orders = register(client, app, role="super_admin")
    r = client.post(f"{COM}/purchases/{reference}/revoke", json={"status": "refunded", "reason": "x"},
                    headers=orders["headers"])
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "partner_refund_via_finance"
    partial = client.post(f"{FIN}/sales/{sale_id}/adjustments", json={
        "kind": "refund", "amountMinor": 100000, "externalReference": "RF-FICT-1", "reason": "Fictional",
        "revokeAccess": True}, headers=fin["headers"])
    assert partial.status_code == 422 and partial.get_json()["error"]["code"] == "partial_refund_keeps_access"
    full = client.post(f"{FIN}/sales/{sale_id}/adjustments", json={
        "kind": "refund", "amountMinor": 250000, "externalReference": "RF-FICT-2", "reason": "Fictional",
        "revokeAccess": True}, headers=fin["headers"])
    assert full.status_code == 200, full.get_json()
    data = full.get_json()["data"]
    assert data["partnerEarnings"]["minor"] == 0 and data["refundable"]["minor"] == 0
    with app.app_context():
        assert ResourcePurchase.query.filter_by(user_id=buyer["id"], learning_program_id=ids["program_id"]) \
            .one().status == "refunded"


def test_partner_program_cannot_newly_become_circle_only(client, app, admin, fin):
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.models.people import Organization

    org_id = make_org(app)
    program_id = make_program(app, org_id, access_type="free", status="draft")
    with app.app_context():
        slug = db.session.get(Organization, org_id).slug
    super_admin = register(client, app, role="super_admin")
    body = {"title": "Fictional partner course", "accessType": "circle_only", "providerOrganizationSlug": slug,
            "status": "draft"}
    r = client.patch(f"/api/v1/learning/admin/programs/{program_id}", json=body, headers=super_admin["headers"])
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "partner_circle_not_allowed", r.get_json()
    # An existing partner Circle-only programme keeps its access and can still be saved.
    program = db.session.get(LearningProgram, program_id)  # the test's own (shared) session
    program.access_type = "circle_only"
    db.session.commit()
    r = client.patch(f"/api/v1/learning/admin/programs/{program_id}", json=body, headers=super_admin["headers"])
    assert r.status_code == 200, r.get_json()
    rows = client.get(f"{COM}/reconciliation/programs", headers=admin["headers"]).get_json()["data"]
    row = next(x for x in rows if x["programId"] == program_id)
    assert any("Circle-only" in i for i in row["issues"]) and any("no partner record" in i for i in row["issues"])


def test_partner_certificates_need_explicit_approval(client, app, admin, fin):
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.services.learning_certificates import _issuer_name, program_issues_certificates

    ids = active_partner(client, app, admin, fin)
    approved = active_partner(client, app, admin, fin, certificateEligible=True, certificateIssuer="Fictional Academy")
    with app.app_context():
        for pid in (ids["program_id"], approved["program_id"]):
            db.session.get(LearningProgram, pid).certificate_enabled = True
        db.session.commit()
        assert program_issues_certificates(db.session.get(LearningProgram, ids["program_id"])) is False
        program = db.session.get(LearningProgram, approved["program_id"])
        assert program_issues_certificates(program) is True
        assert _issuer_name(program) == "Fictional Academy"


def test_certificate_approval_needs_a_named_issuer(client, app, admin, fin):
    org_id = make_org(app)
    program_id = make_program(app, org_id, price=2500)
    partner = client.post(f"{COM}/partners", json={"organizationId": org_id, "partnershipModel": "hosted"},
                          headers=admin["headers"]).get_json()["data"]
    from tests.batch_d_helpers import full_agreement_body

    body = full_agreement_body([program_id], certificateEligible=True, certificateIssuer=None)
    agreement = client.post(f"{COM}/partners/{partner['id']}/agreements", json=body,
                            headers=admin["headers"]).get_json()["data"]
    r = client.post(f"{COM}/agreements/{agreement['id']}/approve", headers=fin["headers"])
    assert r.status_code == 422 and any("certificate issuer" in p for p in r.get_json()["error"]["details"]["problems"])


@pytest.mark.parametrize("url", ["//evil.example", "/\\evil.example", "javascript:alert(1)", "http://x.example"])
def test_refund_terms_link_must_be_https_or_a_site_path(client, app, admin, url):
    org_id = make_org(app)
    partner = client.post(f"{COM}/partners", json={"organizationId": org_id, "partnershipModel": "hosted"},
                          headers=admin["headers"]).get_json()["data"]
    r = client.post(f"{COM}/partners/{partner['id']}/agreements", json={"reference": "FICT-URL", "refundTermsUrl": url},
                    headers=admin["headers"])
    assert r.status_code == 422, url
