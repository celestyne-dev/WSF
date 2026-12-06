"""Partner portal API (Batch D1c finance; D3 adds content and reports).

Every route names the partner in the URL and is authorized by
app/services/partner_access.require_partner() against the caller's own
membership: a partner member sees ONLY their own organization's records,
and never customer personal data, other partners or WSF-wide finance.
"""
from flask import Blueprint, Response, request
from flask_restful import Api, Resource

from app.auth.decorators import active_user_required
from app.models.finance import FinancialStatement, Payout
from app.services.finance_payloads import money
from app.services.ledger import partner_balances
from app.services.partner_access import memberships, require_partner
from app.services.partners import SUPPORTED_CURRENCIES, contract_status
from app.services.payouts import payout_payload
from app.services.statements import statement_csv
from app.utils.responses import ApiError, success_response
from flask_jwt_extended import current_user

partner_portal_bp = Blueprint("partner_portal", __name__)
api = Api(partner_portal_bp)


class MyPartnersResource(Resource):
    @active_user_required
    def get(self):
        rows = []
        for member in memberships(current_user):
            partner = member.partner
            if partner.status in ("inquiry", "applied", "under_review", "archived"):
                continue
            rows.append({"partnerId": partner.id, "name": partner.organization.name, "role": member.role,
                         "status": partner.status, "contractStatus": contract_status(partner),
                         "partnershipModel": partner.partnership_model})
        return success_response(rows)


class PartnerBalancesResource(Resource):
    @active_user_required
    def get(self, partner_id):
        partner, _ = require_partner(partner_id, "finance.read")
        return success_response([money(partner_balances(partner.id, cur)) for cur in SUPPORTED_CURRENCIES])


class PartnerPayoutsResource(Resource):
    @active_user_required
    def get(self, partner_id):
        partner, _ = require_partner(partner_id, "finance.read")
        rows = Payout.query.filter_by(party_type="partner", party_id=partner.id).order_by(Payout.id.desc()).all()
        keep = ("id", "currency", "amount", "status", "periodLabel", "approvedAt", "completedAt", "externalReference",
                "paidOn", "paymentMethod")
        return success_response([{k: v for k, v in payout_payload(p).items() if k in keep} for p in rows])


class PartnerStatementsResource(Resource):
    @active_user_required
    def get(self, partner_id):
        partner, _ = require_partner(partner_id, "finance.read")
        rows = FinancialStatement.query.filter_by(party_type="partner", party_id=partner.id) \
            .order_by(FinancialStatement.period.desc()).all()
        return success_response([{"id": s.id, "currency": s.currency, "period": s.period, "timezone": s.timezone,
                                  "closingBalanceMinor": s.snapshot["closingBalanceMinor"]} for s in rows])


class PartnerStatementResource(Resource):
    @active_user_required
    def get(self, partner_id, statement_id):
        partner, _ = require_partner(partner_id, "finance.read")
        statement = FinancialStatement.query.filter_by(id=statement_id, party_type="partner",
                                                       party_id=partner.id).first()
        if statement is None:
            raise ApiError("Not found.", 404, code="not_found")
        if request.args.get("format") == "csv":
            response = Response(statement_csv(statement.snapshot, partner.organization.name), mimetype="text/csv")
            response.headers["Content-Disposition"] = (
                f"attachment; filename=statement-{statement.currency}-{statement.period}.csv")
            return response
        return success_response(statement.snapshot)


api.add_resource(MyPartnersResource, "/partners")
api.add_resource(PartnerBalancesResource, "/partners/<int:partner_id>/balances")
api.add_resource(PartnerPayoutsResource, "/partners/<int:partner_id>/payouts")
api.add_resource(PartnerStatementsResource, "/partners/<int:partner_id>/statements")
api.add_resource(PartnerStatementResource, "/partners/<int:partner_id>/statements/<int:statement_id>")
