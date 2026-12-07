"""Studio (Batch D1b/D1c): partner sales, the ledger, reconciliation,
balances, payouts and statements.

finance.view reads; finance.manage records (fee/tax reconciliation,
refunds, chargebacks, manual adjustments, payout steps); finance.approve
approves payouts and finalizes statements. Nothing here moves money: every
refund and payout is made outside WSF and only RECORDED here.
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.finance import LedgerEntry, PartnerSale
from app.models.partners import PartnerProfile
from app.services import ledger
from app.services.finance_payloads import entry_payload, money, sale_payload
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
    if party_type == "affiliate":
        try:
            import app.services.affiliates  # noqa: F401  (added in D6a)
        except ImportError:
            raise ApiError("Affiliate records are not available yet.", 422, code="validation_error")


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
        if request.args.get("held") == "1":
            from app.services.ledger import _held_sales_filter, _now

            query = query.filter(_held_sales_filter(_now()))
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
            ledger.reconcile_deduction(sale_id, action, data.get("amountMinor"), current_user,
                                       reference=(data.get("reference") or "")[:120] or None)
        elif action == "adjustments" and data.get("kind") == "refund" and "revokeAccess" in data:
            from app.services.partner_checkout import record_partner_refund

            record_partner_refund(sale_id, amount_minor=data.get("amountMinor"),
                                  external_reference=data.get("externalReference"), reason=data.get("reason"),
                                  revoke_access=data.get("revokeAccess") is True, actor=current_user)
        elif action == "adjustments":
            ledger.record_sale_adjustment(
                sale_id, kind=data.get("kind"), amount_minor=data.get("amountMinor"),
                external_reference=data.get("externalReference"), reason=data.get("reason"), actor=current_user)
        elif action == "dispute":
            ledger.resolve_dispute(sale_id, data.get("outcome"), current_user)
        else:
            raise ApiError("Unknown action.", 404, code="not_found")
        return success_response(sale_payload(db.session.get(PartnerSale, sale_id), detail=True))


class LedgerListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = LedgerEntry.query
        if request.args.get("party_type"):
            query = query.filter_by(party_type=request.args["party_type"])
        party_id = _int_arg("party_id")
        if party_id:
            query = query.filter_by(party_id=party_id)
        if request.args.get("currency"):
            query = query.filter_by(currency=_currency(request.args["currency"]))
        if request.args.get("type"):
            query = query.filter_by(entry_type=request.args["type"])
        page = paginate(query.order_by(LedgerEntry.id.desc()))
        return success_response([entry_payload(e) for e in page["items"]], meta=page["meta"])


class ManualAdjustmentResource(Resource):
    @permission_required("finance.manage")
    def post(self):
        data = _json()
        party_type = data.get("partyType", "partner")
        _check_party_type(party_type)
        party_id = data.get("partyId")
        if not isinstance(party_id, int) or isinstance(party_id, bool):
            raise ApiError("partyId is required.", 422, code="validation_error")
        entry = ledger.manual_adjustment(party_type=party_type, party_id=party_id,
                                         currency=_currency(data.get("currency")),
                                         amount_minor=data.get("amountMinor"), reason=data.get("reason"),
                                         actor=current_user, idempotency_key=data.get("idempotencyKey"))
        return success_response(entry_payload(entry), status=201)


class ReverseEntryResource(Resource):
    @permission_required("finance.manage")
    def post(self, entry_id):
        entry = ledger.reverse_adjustment(entry_id, _json().get("reason"), current_user)
        return success_response(entry_payload(entry), status=201)


class PartnerBalanceResource(Resource):
    @permission_required("finance.view")
    def get(self, partner_id):
        partner = db.session.get(PartnerProfile, partner_id)
        if partner is None:
            raise ApiError("Partner not found.", 404, code="not_found")
        return success_response([money(ledger.partner_balances(partner.id, cur)) for cur in SUPPORTED_CURRENCIES])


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
api.add_resource(LedgerListResource, "/ledger")
api.add_resource(ManualAdjustmentResource, "/adjustments")
api.add_resource(ReverseEntryResource, "/ledger/<int:entry_id>/reverse")
api.add_resource(PartnerBalanceResource, "/partners/<int:partner_id>/balances")


# --- D1c: payouts and statements ------------------------------------------------------------------

from flask import Response  # noqa: E402

from app.models.finance import FinancialStatement, Payout  # noqa: E402
from app.services import payouts as payout_svc  # noqa: E402
from app.services import statements as statement_svc  # noqa: E402


def _party_name(party_type, party_id):
    if party_type == "partner":
        partner = db.session.get(PartnerProfile, party_id)
        return partner.organization.name if partner else f"Partner {party_id}"
    from app.services.affiliates import affiliate_display_name

    return affiliate_display_name(party_id)


class PayoutListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = Payout.query
        if request.args.get("party_type"):
            query = query.filter_by(party_type=request.args["party_type"])
        party_id = _int_arg("party_id")
        if party_id:
            query = query.filter_by(party_id=party_id)
        if request.args.get("currency"):
            query = query.filter_by(currency=_currency(request.args["currency"]))
        if request.args.get("status"):
            query = query.filter_by(status=request.args["status"])
        page = paginate(query.order_by(Payout.id.desc()))
        return success_response([dict(payout_svc.payout_payload(p), partyName=_party_name(p.party_type, p.party_id))
                                 for p in page["items"]], meta=page["meta"])

    @permission_required("finance.manage")
    def post(self):
        data = _json()
        party_type = data.get("partyType", "partner")
        _check_party_type(party_type)
        party_id = data.get("partyId")
        if not isinstance(party_id, int) or isinstance(party_id, bool):
            raise ApiError("partyId is required.", 422, code="validation_error")
        payout = payout_svc.propose_payout(party_type, party_id, _currency(data.get("currency")),
                                           data.get("amountMinor"), current_user, note=data.get("note"),
                                           period_label=data.get("periodLabel"))
        return success_response(payout_svc.payout_payload(payout), status=201)


class PayoutActionResource(Resource):
    @permission_required("finance.manage", "finance.approve")
    def post(self, payout_id, action):
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            raise ApiError("Send a JSON object.", 422, code="validation_error")
        if action == "approve":
            payout = payout_svc.approve_payout(payout_id, current_user)
        elif not current_user.has_permission("finance.manage"):
            raise ApiError("You do not have permission to do this.", 403, code="forbidden")
        elif action == "complete":
            payout = payout_svc.complete_payout(payout_id, current_user,
                                                external_reference=data.get("externalReference"),
                                                paid_on=data.get("paidOn"), payment_method=data.get("paymentMethod"),
                                                confirmed=data.get("confirmed"))
        elif action in ("reject", "cancel", "fail"):
            payout = payout_svc.close_payout(payout_id, action, data.get("reason"), current_user)
        elif action == "reconcile":
            payout = payout_svc.reconcile_payout(payout_id, data.get("note"), current_user)
        else:
            raise ApiError("Unknown action.", 404, code="not_found")
        return success_response(payout_svc.payout_payload(payout))


def _statement_party():
    party_type = request.args.get("party_type", "partner")
    _check_party_type(party_type)
    party_id = _int_arg("party_id")
    if not party_id:
        raise ApiError("partyId is required.", 422, code="validation_error")
    return party_type, party_id, _currency(request.args.get("currency")), request.args.get("period") or ""


class StatementPreviewResource(Resource):
    @permission_required("finance.view")
    def get(self):
        party_type, party_id, currency, period = _statement_party()
        final = FinancialStatement.query.filter_by(party_type=party_type, party_id=party_id, currency=currency,
                                                   period=period).first()
        snapshot = final.snapshot if final else statement_svc.compute_statement(party_type, party_id, currency, period)
        if request.args.get("format") == "csv":
            text = statement_svc.statement_csv(snapshot, _party_name(party_type, party_id))
            response = Response(text, mimetype="text/csv")
            response.headers["Content-Disposition"] = (
                f"attachment; filename=statement-{party_type}-{party_id}-{currency}-{snapshot['period']}"
                f"{'' if final else '-preview'}.csv")
            return response
        return success_response({"finalized": final is not None, "finalizedAt": final.created_at.isoformat()
                                 if final else None, "statement": snapshot})


class StatementFinalizeResource(Resource):
    @permission_required("finance.approve")
    def post(self):
        data = _json()
        party_type = data.get("partyType", "partner")
        _check_party_type(party_type)
        party_id = data.get("partyId")
        if not isinstance(party_id, int) or isinstance(party_id, bool):
            raise ApiError("partyId is required.", 422, code="validation_error")
        statement, created = statement_svc.finalize_statement(party_type, party_id, _currency(data.get("currency")),
                                                              data.get("period") or "", current_user)
        return success_response({"id": statement.id, "created": created, "statement": statement.snapshot},
                                status=201 if created else 200)


class StatementListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = FinancialStatement.query
        if request.args.get("party_type"):
            query = query.filter_by(party_type=request.args["party_type"])
        party_id = _int_arg("party_id")
        if party_id:
            query = query.filter_by(party_id=party_id)
        rows = query.order_by(FinancialStatement.period.desc(), FinancialStatement.id.desc()).limit(200).all()
        return success_response([{"id": s.id, "partyType": s.party_type, "partyId": s.party_id,
                                  "currency": s.currency, "period": s.period, "timezone": s.timezone,
                                  "closingBalanceMinor": s.snapshot["closingBalanceMinor"],
                                  "finalizedAt": s.created_at.isoformat(),
                                  "finalizedBy": s.finalized_by.full_name if s.finalized_by else None} for s in rows])


api.add_resource(PayoutListResource, "/payouts")
api.add_resource(PayoutActionResource, "/payouts/<int:payout_id>/<string:action>")
api.add_resource(StatementPreviewResource, "/statements/preview")
api.add_resource(StatementFinalizeResource, "/statements/finalize")
api.add_resource(StatementListResource, "/statements")
