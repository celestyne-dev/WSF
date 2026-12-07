"""Studio Finance (Batch D, simplified): partner sales, settlements,
the commerce report and reconciliation.

finance.view reads; finance.manage records (fee/tax reconciliation,
refunds, chargebacks, settlements and recoveries). Nothing here moves
money: every refund and payment is made outside WSF (Paystack Dashboard,
bank, M-Pesa) and only RECORDED here.
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.finance import PartnerSale, Settlement
from app.models.partners import PartnerProfile
from app.services import partner_sales
from app.services import settlements as settlement_svc
from app.services.finance_payloads import money, sale_payload
from app.services.partners import SUPPORTED_CURRENCIES
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

admin_finance_bp = Blueprint("admin_finance", __name__)
api = Api(admin_finance_bp)


def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object.", 422, code="validation_error")
    return data


def _currency(value):
    code = (value or "").strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise ApiError("Choose KES or USD.", 422, code="validation_error")
    return code


def _check_party_type(party_type):
    from app.models.finance import PARTY_TYPES

    if party_type not in PARTY_TYPES:
        raise ApiError("partyType must be partner or affiliate.", 422, code="validation_error")
    return party_type


def _int_arg(name):
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError:
        raise ApiError(f"{name} must be a number.", 422, code="validation_error")


class SaleListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = PartnerSale.query
        partner_id = _int_arg("partner_id")
        if partner_id:
            query = query.filter_by(partner_id=partner_id)
        if request.args.get("currency"):
            query = query.filter_by(currency=_currency(request.args["currency"]))
        if request.args.get("dispute") in ("open", "won", "lost"):
            query = query.filter_by(dispute_status=request.args["dispute"])
        page = paginate(query.order_by(PartnerSale.recognized_at.desc(), PartnerSale.id.desc()))
        return success_response([sale_payload(s) for s in page["items"]], meta=page["meta"])


class SaleDetailResource(Resource):
    @permission_required("finance.view")
    def get(self, sale_id):
        sale = db.session.get(PartnerSale, sale_id)
        if sale is None:
            raise ApiError("Sale not found.", 404, code="not_found")
        return success_response(sale_payload(sale, detail=True))


class SaleActionResource(Resource):
    @permission_required("finance.manage")
    def post(self, sale_id, action):
        data = _json()
        if action in ("fee", "tax"):
            partner_sales.reconcile_deduction(sale_id, action, data.get("amountMinor"), current_user,
                                       reference=(data.get("reference") or "")[:120] or None)
        elif action == "adjustments" and data.get("kind") == "refund" and "revokeAccess" in data:
            from app.services.partner_checkout import record_partner_refund

            record_partner_refund(sale_id, amount_minor=data.get("amountMinor"),
                                  external_reference=data.get("externalReference"), reason=data.get("reason"),
                                  revoke_access=data.get("revokeAccess") is True, actor=current_user)
        elif action == "adjustments":
            partner_sales.record_sale_adjustment(
                sale_id, kind=data.get("kind"), amount_minor=data.get("amountMinor"),
                external_reference=data.get("externalReference"), reason=data.get("reason"), actor=current_user)
        elif action == "dispute":
            partner_sales.resolve_dispute(sale_id, data.get("outcome"), current_user)
        else:
            raise ApiError("Unknown action.", 404, code="not_found")
        return success_response(sale_payload(db.session.get(PartnerSale, sale_id), detail=True))


class PartnerBalanceResource(Resource):
    @permission_required("finance.view")
    def get(self, partner_id):
        partner = db.session.get(PartnerProfile, partner_id)
        if partner is None:
            raise ApiError("Partner not found.", 404, code="not_found")
        return success_response([money(settlement_svc.summary("partner", partner.id, cur))
                                 for cur in SUPPORTED_CURRENCIES])


class CommerceReportResource(Resource):
    """D7.2: platform commerce report, per currency (read-only)."""

    @permission_required("finance.view")
    def get(self):
        import datetime as dt

        from app.services.commerce_report import commerce_report

        today = dt.datetime.now(dt.timezone.utc).date()
        try:
            start = dt.date.fromisoformat(request.args["from"]) if request.args.get("from") else today.replace(day=1)
            end = dt.date.fromisoformat(request.args["to"]) if request.args.get("to") else today
        except ValueError as exc:
            raise ApiError("Use dates like 2027-01-31.", 422, code="validation_error") from exc
        if end < start or (end - start).days > 366:
            raise ApiError("Choose a period of up to one year, ending after it starts.", 422, code="validation_error")
        return success_response(commerce_report(start, end))


class ReconciliationResource(Resource):
    """D7.3: discrepancies for staff review. Read-only: nothing is repaired."""

    @permission_required("finance.view")
    def get(self):
        from app.services.commerce_report import reconciliation

        return success_response(reconciliation())


api.add_resource(SaleListResource, "/sales")
api.add_resource(CommerceReportResource, "/report")
api.add_resource(ReconciliationResource, "/reconciliation")
api.add_resource(SaleDetailResource, "/sales/<int:sale_id>")
api.add_resource(SaleActionResource, "/sales/<int:sale_id>/<string:action>")
api.add_resource(PartnerBalanceResource, "/partners/<int:partner_id>/balances")


# --- D1c (simplified): manual settlements ------------------------------------------------------

def _party_args():
    party_type = _check_party_type(request.args.get("party_type", "partner"))
    party_id = _int_arg("party_id")
    if not party_id:
        raise ApiError("party_id is required.", 422, code="validation_error")
    return party_type, party_id, _currency(request.args.get("currency"))


class SettlementDueResource(Resource):
    """Every partner and affiliate with something payable, held or to
    recover, per currency (derived; nothing is stored)."""

    @permission_required("finance.view")
    def get(self):
        from app.models.affiliates import AffiliateConversion

        parties = {("partner", pid, cur) for pid, cur in
                   db.session.query(PartnerSale.partner_id, PartnerSale.currency).distinct()}
        parties |= {("affiliate", aid, cur) for aid, cur in
                    db.session.query(AffiliateConversion.affiliate_id, AffiliateConversion.currency).distinct()}
        rows = []
        for party_type, party_id, currency in sorted(parties):
            row = settlement_svc.summary(party_type, party_id, currency)
            if row["outstandingMinor"] == 0 and row["recoveryDueMinor"] == 0:
                continue
            rows.append(money(dict(row, partyType=party_type, partyId=party_id,
                                   partyName=settlement_svc.party_name(party_type, party_id))))
        return success_response(rows)


class SettlementPreviewResource(Resource):
    @permission_required("finance.view")
    def get(self):
        party_type, party_id, currency = _party_args()
        return success_response(settlement_svc.preview(party_type, party_id, currency))


class SettlementListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = Settlement.query
        if request.args.get("party_type"):
            query = query.filter_by(party_type=_check_party_type(request.args["party_type"]))
        party_id = _int_arg("party_id")
        if party_id:
            query = query.filter_by(party_id=party_id)
        if request.args.get("currency"):
            query = query.filter_by(currency=_currency(request.args["currency"]))
        page = paginate(query.order_by(Settlement.paid_on.desc(), Settlement.id.desc()))
        return success_response([dict(settlement_svc.settlement_payload(s),
                                      partyName=settlement_svc.party_name(s.party_type, s.party_id))
                                 for s in page["items"]], meta=page["meta"])

    @permission_required("finance.manage")
    def post(self):
        data = _json()
        party_type = _check_party_type(data.get("partyType", "partner"))
        party_id = data.get("partyId")
        if not isinstance(party_id, int) or isinstance(party_id, bool):
            raise ApiError("partyId is required.", 422, code="validation_error")
        settlement, created = settlement_svc.record_settlement(
            party_type, party_id, _currency(data.get("currency")), current_user,
            external_reference=data.get("externalReference"), paid_on=data.get("paidOn"),
            payment_method=data.get("paymentMethod"), note=data.get("note"),
            expected_amount_minor=data.get("expectedAmountMinor"), confirmed=data.get("confirmed"))
        return success_response(settlement_svc.settlement_payload(settlement), status=201 if created else 200)


api.add_resource(SettlementDueResource, "/settlements/due")
api.add_resource(SettlementPreviewResource, "/settlements/preview")
api.add_resource(SettlementListResource, "/settlements")
