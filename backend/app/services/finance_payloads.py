"""JSON shapes for Batch D financial records. Every amount leaves the
server with its currency and a server-formatted string; clients never do
money arithmetic. Customer personal data (email, name) is never included."""
from app.services.money import format_money


def _iso(value):
    return value.isoformat() if value else None


def amount(minor, currency):
    return {"minor": minor, "currency": currency, "formatted": format_money(abs(minor), currency)
            if minor >= 0 else "−" + format_money(abs(minor), currency)}


def money(balances):
    """Adds formatted companions to every *Minor key of a balances dict."""
    out = dict(balances)
    cur = balances["currency"]
    for key, value in balances.items():
        if key.endswith("Minor") and isinstance(value, int):
            out[key[:-5] + "Formatted"] = amount(value, cur)["formatted"]
    return out


def sale_payload(sale, detail=False):
    from app.services.partner_sales import refundable_minor, sale_position

    cur = sale.currency
    pos = sale_position(sale)
    payload = {
        "id": sale.id, "paymentReference": sale.payment_reference, "partnerId": sale.partner_id,
        "partnerName": sale.partner.organization.name if sale.partner else None,
        "agreementId": sale.agreement_id, "agreementReference": sale.terms_snapshot.get("reference"),
        "agreementVersion": sale.agreement_version,
        "program": {"id": sale.learning_program_id, "title": sale.learning_program.title,
                    "slug": sale.learning_program.slug},
        "currency": cur, "listPrice": amount(sale.list_price_minor, cur),
        "discount": amount(sale.discount_minor, cur), "charged": amount(sale.charged_minor, cur),
        "partnerShareAtSale": amount(sale.partner_share_minor, cur),
        "wsfShareAtSale": amount(sale.wsf_share_minor, cur),
        "affiliateCommission": amount(sale.affiliate_commission_minor or 0, cur),
        "feeStatus": sale.fee_status, "fee": amount(sale.fee_minor, cur) if sale.fee_minor is not None else None,
        "taxStatus": sale.tax_status, "tax": amount(sale.tax_minor, cur) if sale.tax_minor is not None else None,
        "disputeStatus": sale.dispute_status, "partnerEarnings": amount(pos["earned"], cur),
        "settled": amount(pos["settled"], cur), "owed": amount(pos["owed"], cur),
        "recoveryDue": pos["owed"] < 0, "holdReason": pos["hold"],
        "settlementMethod": (sale.terms_snapshot or {}).get("settlementMethod", "manual"),
        "refundable": amount(refundable_minor(sale), cur),
        "recognizedAt": _iso(sale.recognized_at), "availableAt": _iso(sale.available_at),
    }
    if detail:
        payload["terms"] = sale.terms_snapshot
        payload["adjustments"] = [{
            "id": a.id, "kind": a.kind, "amount": amount(a.amount_minor, cur),
            "externalReference": a.external_reference, "reason": a.reason,
            "recordedBy": a.recorded_by.full_name if a.recorded_by else None, "createdAt": _iso(a.created_at),
        } for a in sorted(sale.adjustments, key=lambda a: a.id)]
    return payload
