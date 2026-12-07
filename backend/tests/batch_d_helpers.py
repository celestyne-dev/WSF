"""Shared fixtures for Batch D tests. Every organization, partner, person
and amount here is FICTIONAL test data ("Fictional ..." names,
example.test emails) and never a real commercial term."""
import itertools

from tests.conftest import auth_headers

_counter = itertools.count(1)


def register(client, app, role=None, email=None, password="supersecret1"):
    from app.extensions import db
    from app.models.user import Role, User

    email = email or f"d-user-{next(_counter)}@example.test"
    client.post("/api/v1/auth/register", json={"email": email, "password": password, "first_name": "Fictional",
                                               "last_name": "Tester", "country_code": "US"})
    with app.app_context():
        user = User.query.filter_by(email=email).first()
        if role:
            user.roles.append(Role.query.filter_by(name=role).first())
        db.session.commit()
        user_id = user.id
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).get_json()["data"]
    return {"id": user_id, "email": email, "headers": auth_headers(token["access_token"])}


def make_org(app, name=None):
    from app.extensions import db
    from app.models.people import Organization

    n = next(_counter)
    with app.app_context():
        org = Organization(slug=f"fictional-org-{n}", name=name or f"Fictional Academy {n}", status="published",
                           description=[])
        db.session.add(org)
        db.session.commit()
        return org.id


def make_program(app, org_id=None, *, access_type="product", price=None, currency="KES", status="published"):
    from app.extensions import db
    from app.models.commerce import Product
    from app.models.learning import LearningModule, LearningLesson, LearningProgram

    n = next(_counter)
    with app.app_context():
        product_id = None
        if price is not None:
            product = Product(slug=f"fictional-product-{n}", name=f"Fictional Course Product {n}", type="digital",
                              price=price, currency=currency, status="active", is_active=True, description=[],
                              purchase_destination="course")
            db.session.add(product)
            db.session.flush()
            product_id = product.id
        program = LearningProgram(slug=f"fictional-course-{n}", title=f"Fictional Course {n}", status=status,
                                  access_type=access_type, overview=[], provider_organization_id=org_id,
                                  product_id=product_id)
        db.session.add(program)
        db.session.flush()
        module = LearningModule(learning_program_id=program.id, title="Module 1", sort_order=0)
        db.session.add(module)
        db.session.flush()
        db.session.add(LearningLesson(module_id=module.id, title="Lesson 1", sort_order=0,
                                      content=[]))
        db.session.commit()
        return program.id


def full_agreement_body(program_ids, **over):
    body = {
        "reference": f"FICT-{next(_counter):04d}", "partnershipModel": "hosted", "effectiveFrom": "2026-01-01",
        "currencies": ["KES", "USD"], "programIds": program_ids, "partnerShareBps": 6000,
        "deductions": [], "refundResponsibility": "pro_rata", "chargebackResponsibility": "pro_rata",
        "payoutTerms": "Fictional test terms only.", "minimumPayout": {"KES": "1000.00"}, "holdingDays": 0,
        "purchasingArrangement": "Fictional arrangement text for tests.", "supportContact": "help@example.test",
        "refundTermsUrl": "/refund-policy", "certificateIssuer": "Fictional Academy",
    }
    body.update(over)
    return body


def active_partner(client, app, admin, approver, org_id=None, **agreement_over):
    """A fictional partner, made active, with one ACTIVE agreement over a new
    priced program. Returns ids."""
    org_id = org_id or make_org(app)
    program_id = make_program(app, org_id, price=agreement_over.pop("price", 2500),
                              currency=agreement_over.pop("currency", "KES"))
    res = client.post("/api/v1/admin/commerce/partners", json={"organizationId": org_id, "partnershipModel": "hosted"},
                      headers=admin["headers"])
    assert res.status_code == 201, res.get_json()
    partner_id = res.get_json()["data"]["id"]
    for status in ("under_review", "approved", "active"):
        r = client.post(f"/api/v1/admin/commerce/partners/{partner_id}/status", json={"status": status},
                        headers=admin["headers"])
        assert r.status_code == 200, r.get_json()
    r = client.post(f"/api/v1/admin/commerce/partners/{partner_id}/agreements",
                    json=full_agreement_body([program_id], **agreement_over), headers=admin["headers"])
    assert r.status_code == 201, r.get_json()
    agreement_id = r.get_json()["data"]["id"]
    for action in ("approve", "activate"):
        r = client.post(f"/api/v1/admin/commerce/agreements/{agreement_id}/{action}", headers=approver["headers"])
        assert r.status_code == 200, r.get_json()
    return {"org_id": org_id, "partner_id": partner_id, "agreement_id": agreement_id, "program_id": program_id}


def make_partner_payment(app, ids, *, amount_minor, currency="KES", fees=None, list_price=None, discount=0,
                         reference=None, paid_at=None, user_id=None):
    """A verified payment for a partner program carrying the server-built
    commercial snapshot (as D2 checkout creates it). Fictional amounts."""
    import datetime as dt

    from app.extensions import db
    from app.models.partners import PartnerAgreement
    from app.models.resource import ResourcePayment
    from app.services.partners import terms_snapshot

    with app.app_context():
        agreement = db.session.get(PartnerAgreement, ids["agreement_id"])
        payment = ResourcePayment(
            reference=reference or f"wsfcourse-fict-{next(_counter)}", user_id=user_id,
            learning_program_id=ids["program_id"], amount_subunits=amount_minor, currency=currency,
            customer_email="buyer@example.test", status="verified", checkout_mode="account",
            paid_at=paid_at or dt.datetime(2026, 11, 15, 10, 0, tzinfo=dt.timezone.utc),
            verified_at=dt.datetime(2026, 11, 15, 10, 1, tzinfo=dt.timezone.utc),
            provider_snapshot={"status": "success", "amount": amount_minor, "currency": currency, "fees": fees},
            commercial_snapshot={"kind": "partner_sale", "programId": ids["program_id"],
                                 "listPriceMinor": list_price if list_price is not None else amount_minor + discount,
                                 "discountMinor": discount, "terms": terms_snapshot(agreement)},
        )
        db.session.add(payment)
        db.session.commit()
        return payment.id


def recognize(app, payment_id):
    from app.extensions import db
    from app.models.resource import ResourcePayment
    from app.services.partner_sales import recognize_partner_sale

    with app.app_context():
        payment = db.session.get(ResourcePayment, payment_id)
        sale = recognize_partner_sale(payment)
        db.session.commit()
        return sale.id if sale else None
