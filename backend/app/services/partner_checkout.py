"""Batch D2: selling partner programs through the EXISTING course checkout.

There is no second checkout. A partner program (one with a provider
Organization) goes through the same ResourcePayment -> verification ->
consume_verified_resource_payment() path as a WSF course. This module only
decides whether a partner program may be sold, captures the frozen
commercial snapshot at checkout start, and supplies the disclosures the
buyer must see.

A partner program can be sold only when ALL of these hold:
  * the `partnerCheckout` activation switch is on (off by default);
  * the provider Organization has a partner record that is `active` and
    marked financially eligible;
  * an active, in-date agreement covers the program, with a revenue model
    (hosted / co-created), a configured share, and the price currency in
    its currencies;
  * the agreement carries the buyer disclosures (purchasing arrangement,
    support contact, refund terms page).
Everything else about the course (published, Product access, active digital
Product, price) is checked by course_purchases.course_ineligibility() as
for WSF courses.

Owner decisions that are still open (merchant of record, Paystack's
authorisation to collect for third parties, tax) are why the switch stays
off; this code never turns it on.
"""
from app.services.commerce_activation import is_enabled

NOT_SOLD = "Partner programmes keep their own enrolment path."


def _partner_and_agreement(program):
    from app.services.partners import covering_agreement, partner_for_organization

    partner = partner_for_organization(program.provider_organization_id)
    return partner, (covering_agreement(program) if partner is not None else None)


def partner_ineligibility(program, currency):
    """None when the partner side allows selling `program` in `currency`,
    else a short staff-facing reason."""
    from app.services.partners import REVENUE_MODELS, partner_is_trading

    if not is_enabled("partnerCheckout"):
        return NOT_SOLD
    partner, agreement = _partner_and_agreement(program)
    if partner is None:
        return "The provider organization isn't an approved learning partner."
    if not partner_is_trading(partner):
        return "The learning partner isn't active."
    if not partner.financially_eligible:
        return "The learning partner hasn't completed financial onboarding."
    if agreement is None:
        return "No active partner agreement covers this programme."
    if agreement.partnership_model not in REVENUE_MODELS:
        return "This partnership model isn't sold through WSF checkout."
    if agreement.partner_share_bps is None:
        return "The partner agreement has no revenue share."
    if currency not in (agreement.currencies or []):
        return "The partner agreement doesn't cover this currency."
    if not (agreement.purchasing_arrangement and agreement.support_contact and agreement.refund_terms_url):
        return "The partner agreement is missing the buyer disclosures."
    return None


def commercial_snapshot(program, price):
    """Frozen terms stored on the ResourcePayment at checkout start (None
    for WSF-owned programmes). The sale is later recognised with exactly
    these terms, even if the agreement changes before verification."""
    if program.provider_organization_id is None:
        return None
    from app.services.partners import terms_snapshot

    partner, agreement = _partner_and_agreement(program)
    if agreement is None:  # ended between the eligibility check and now
        from app.utils.responses import ApiError

        raise ApiError("This course can't be bought online.", 422, code="course_not_payable")
    return {
        "kind": "partner_sale", "programId": program.id, "listPriceMinor": price.amount_minor,
        "discountMinor": 0, "terms": terms_snapshot(agreement),
        "disclosures": disclosures(program, partner, agreement),
    }


def disclosures(program, partner=None, agreement=None):
    """What the buyer is told before paying for a partner programme. Only
    values staff entered from the signed agreement; nothing is composed
    beyond naming the provider."""
    if program.provider_organization_id is None:
        return None
    if partner is None or agreement is None:
        partner, agreement = _partner_and_agreement(program)
    if agreement is None:
        return None
    from app.services.learning_certificates import program_issues_certificates

    certificate = program_issues_certificates(program)
    return {
        "providerName": partner.organization.name,
        "providerSlug": partner.organization.slug,
        "purchasingArrangement": agreement.purchasing_arrangement,
        "supportContact": agreement.support_contact,
        "refundTermsUrl": agreement.refund_terms_url,
        "certificate": ({"issuer": agreement.certificate_issuer,
                         "note": "A completion certificate, not an accreditation or a qualification."}
                        if certificate else None),
        "membershipNote": "Not included in WSF Circle or WSF Lifetime.",
    }


def partner_certificate_approved(program):
    """Partner programmes issue certificates only when the covering agreement
    explicitly approves them (off by default; never implies accreditation)."""
    from app.services.partners import covering_agreement

    agreement = covering_agreement(program)
    return bool(agreement is not None and agreement.certificate_eligible and agreement.certificate_issuer)


def certificate_issuer_for(program):
    from app.services.partners import covering_agreement

    agreement = covering_agreement(program)
    return agreement.certificate_issuer if agreement is not None else None


def record_partner_refund(sale_id, *, amount_minor, external_reference, reason, revoke_access, actor):
    """A refund of a partner sale, already made in Paystack by an authorised
    person (WSF never executes it). Records the refund (the partner's
    earnings follow the agreement's refund rule automatically) and, only when asked AND the sale is now fully
    refunded, ends the buyer's purchase. Ending the purchase never touches
    other entitlements: an enrolment's progress is kept, and any other
    active purchase of the same course still grants access."""
    from app.extensions import db
    from app.models.finance import PartnerSale
    from app.models.resource import ResourcePayment, ResourcePurchase
    from app.services.partner_sales import record_sale_adjustment, refundable_minor
    from app.services.purchase_delivery import revoke_purchase
    from app.utils.responses import ApiError

    sale = db.session.get(PartnerSale, sale_id)
    if sale is None:
        raise ApiError("Sale not found.", 404, code="not_found")
    if revoke_access is True and isinstance(amount_minor, int) and amount_minor < refundable_minor(sale):
        raise ApiError("Access can only be ended with a full refund. Record the partial refund without ending "
                       "access.", 422, code="partial_refund_keeps_access")
    adjustment, created = record_sale_adjustment(sale_id, kind="refund", amount_minor=amount_minor,
                                                 external_reference=external_reference, reason=reason, actor=actor)
    revoked = False
    if revoke_access is True:
        sale = db.session.get(PartnerSale, sale_id)
        if refundable_minor(sale) == 0:
            payment = db.session.get(ResourcePayment, sale.resource_payment_id)
            purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
            if purchase is not None:
                _, revoked = revoke_purchase(purchase, status="refunded",
                                             reason=reason or f"Refund {adjustment.external_reference}", actor=actor)
    return adjustment, created, revoked
