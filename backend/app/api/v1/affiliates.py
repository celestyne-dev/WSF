"""Batch D6a: affiliate APIs (AFFILIATES.md).

Public    /api/v1/referrals/<code>        is a code usable + approved disclosure
          /api/v1/referrals/visit          aggregate visit count (browser sends it
                                           only with analytics consent)
Affiliate /api/v1/affiliate/...            the signed-in affiliate's OWN record only:
                                           no buyer identity, no other affiliate,
                                           no partner or unrelated WSF finance data
Studio    /api/v1/admin/affiliates/...     partners.manage: onboarding, agreements
                                           (drafts), codes, disclosure text;
                                           finance.approve: activate terms;
                                           finance.view: conversions, report;
                                           finance.manage: review, chargebacks.
Payouts, manual adjustments and statements use the existing finance API with
partyType "affiliate" (app/api/v1/admin_finance.py).
"""
from flask import Blueprint, Response, current_app, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource
from sqlalchemy import func

from app.auth.decorators import active_user_required, permission_required
from app.extensions import db, limiter
from app.models.affiliates import Affiliate, AffiliateCode, AffiliateConversion
from app.models.finance import FinancialStatement, Payout
from app.services import affiliates as svc
from app.services.finance_payloads import money
from app.services.payouts import payout_payload
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

affiliates_public_bp = Blueprint("affiliates_public", __name__)
affiliate_portal_bp = Blueprint("affiliate_portal", __name__)
admin_affiliates_bp = Blueprint("admin_affiliates", __name__)
public_api = Api(affiliates_public_bp)
portal_api = Api(affiliate_portal_bp)
admin_api = Api(admin_affiliates_bp)

def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object.", 422, code="validation_error")
    return data


# --- public -------------------------------------------------------------------------------------------

class ReferralCheckResource(Resource):
    decorators = [limiter.limit("60 per minute")]

    def get(self, code):
        return success_response(svc.referral_public(code))


class ReferralVisitResource(Resource):
    decorators = [limiter.limit("30 per minute")]

    def post(self):
        body = request.get_json(silent=True)
        code = body.get("code") if isinstance(body, dict) else None
        svc.record_visit(code if isinstance(code, str) and len(code) <= 40 else "")
        return success_response({"recorded": True})  # same answer either way: no code probing


public_api.add_resource(ReferralCheckResource, "/<string:code>")
public_api.add_resource(ReferralVisitResource, "/visit")


# --- the affiliate's own dashboard ----------------------------------------------------------------------

def _me():
    affiliate = svc.affiliate_for_user(current_user)
    if affiliate is None:
        raise ApiError("You don't have an affiliate account.", 404, code="not_affiliate")
    return affiliate


def _approved_me():
    affiliate = _me()
    if affiliate.status not in ("approved", "suspended", "terminated"):
        raise ApiError("Your affiliate application hasn't been approved.", 403, code="affiliate_not_approved")
    return affiliate


def _agreement_summary(agreement):
    if agreement is None:
        return None
    from app.services.finance_payloads import amount

    return {"reference": agreement.reference, "version": agreement.version,
            "commissionKind": agreement.commission_kind,
            "commissionPercent": (f"{agreement.commission_bps / 100:g}" if agreement.commission_bps
                                  and agreement.commission_kind == "percentage" else None),
            "commissionFixed": {c: amount(v, c) for c, v in (agreement.commission_fixed or {}).items()}
            if agreement.commission_kind == "fixed" else {},
            "basis": "Amount the buyer paid, after any discount", "currencies": agreement.currencies or [],
            "attributionDays": agreement.attribution_days, "holdingDays": agreement.holding_days,
            "minimumPayout": {c: amount(v, c) for c, v in (agreement.minimum_payout or {}).items()},
            "payoutTerms": agreement.payout_terms, "effectiveFrom": svc._iso(agreement.effective_from),
            "expiresOn": svc._iso(agreement.expires_on), "recurring": False}


class AffiliateMeResource(Resource):
    @active_user_required
    def get(self):
        from app.services.commerce_activation import is_enabled

        affiliate = svc.affiliate_for_user(current_user)
        if affiliate is None:
            return success_response({"affiliate": None, "programOpen": is_enabled("affiliateProgram")})
        agreement = svc.active_agreement(affiliate) if affiliate.status == "approved" else None
        approved = affiliate.status in ("approved", "suspended", "terminated")
        return success_response({
            "affiliate": svc.affiliate_payload(affiliate, staff=False),
            "programOpen": is_enabled("affiliateProgram"),
            "agreement": _agreement_summary(agreement),
            "codes": [svc.code_payload(c) for c in affiliate.codes] if approved else [],
            "eligibleItems": svc.eligible_items(agreement),
            "disclosure": svc.disclosure_text(),
            "visits": svc.visit_totals(affiliate.id) if approved else {},
        })


class AffiliateApplyResource(Resource):
    decorators = [limiter.limit("5 per hour")]

    @active_user_required
    def post(self):
        affiliate = svc.apply(current_user, _json())
        return success_response(svc.affiliate_payload(affiliate, staff=False), status=201)


class AffiliateLinkResource(Resource):
    """Builds a referral link to an ELIGIBLE item or a fixed section page.
    No arbitrary path or URL is accepted, so there is no open redirect."""
    SECTIONS = {"home": "/", "learning": "/learning", "resources": "/resources", "shop": "/shop"}

    @active_user_required
    def post(self):
        affiliate = _approved_me()
        if affiliate.status != "approved":
            raise ApiError("Your affiliate account isn't active.", 403, code="affiliate_not_active")
        body = _json()
        code = AffiliateCode.query.filter_by(affiliate_id=affiliate.id, code=svc.normalize_code(body.get("code")),
                                             status="active").first()
        if code is None:
            raise ApiError("Choose one of your active codes.", 422, code="validation_error")
        if body.get("section") is not None:
            path = self.SECTIONS.get(body.get("section"))
        else:
            agreement = svc.active_agreement(affiliate)
            wanted = (body.get("type"), body.get("id"))
            path = next((i["path"] for i in svc.eligible_items(agreement) if (i["type"], i["id"]) == wanted), None)
        if not path:
            raise ApiError("That page can't be linked.", 422, code="validation_error")
        base = (current_app.config.get("FRONTEND_URL") or "").rstrip("/")
        return success_response({"url": f"{base}{path}?ref={code.code}", "path": path, "code": code.code})


class AffiliateConversionsResource(Resource):
    @active_user_required
    def get(self):
        affiliate = _approved_me()
        query = AffiliateConversion.query.filter_by(affiliate_id=affiliate.id)
        if request.args.get("currency") in svc.SUPPORTED_CURRENCIES:
            query = query.filter_by(currency=request.args["currency"])
        page = paginate(query.order_by(AffiliateConversion.recognized_at.desc(), AffiliateConversion.id.desc()))
        return success_response([svc.conversion_payload(c, staff=False) for c in page["items"]], meta=page["meta"])


class AffiliateBalancesResource(Resource):
    @active_user_required
    def get(self):
        affiliate = _approved_me()
        return success_response([money(svc.affiliate_balances(affiliate.id, cur))
                                 for cur in svc.SUPPORTED_CURRENCIES])


class AffiliatePayoutsResource(Resource):
    @active_user_required
    def get(self):
        affiliate = _approved_me()
        rows = Payout.query.filter_by(party_type="affiliate", party_id=affiliate.id).order_by(Payout.id.desc()).all()
        keep = ("id", "currency", "amount", "status", "periodLabel", "approvedAt", "completedAt", "externalReference",
                "paidOn", "paymentMethod")
        return success_response([{k: v for k, v in payout_payload(p).items() if k in keep} for p in rows])


def _affiliate_statement(snapshot):
    """The finalized statement without payment references (they could be
    matched to buyers' receipts)."""
    out = dict(snapshot)
    out["lines"] = [{k: v for k, v in line.items() if k != "reference"} for line in snapshot.get("lines", [])]
    return out


class AffiliateStatementsResource(Resource):
    @active_user_required
    def get(self):
        affiliate = _approved_me()
        rows = FinancialStatement.query.filter_by(party_type="affiliate", party_id=affiliate.id) \
            .order_by(FinancialStatement.period.desc()).all()
        return success_response([{"id": s.id, "currency": s.currency, "period": s.period, "timezone": s.timezone,
                                  "closingBalanceMinor": s.snapshot["closingBalanceMinor"]} for s in rows])


class AffiliateStatementResource(Resource):
    @active_user_required
    def get(self, statement_id):
        from app.services.statements import statement_csv

        affiliate = _approved_me()
        statement = FinancialStatement.query.filter_by(id=statement_id, party_type="affiliate",
                                                       party_id=affiliate.id).first()
        if statement is None:
            raise ApiError("Not found.", 404, code="not_found")
        snapshot = _affiliate_statement(statement.snapshot)
        if request.args.get("format") == "csv":
            response = Response(statement_csv(snapshot, affiliate.display_name), mimetype="text/csv")
            response.headers["Content-Disposition"] = (
                f"attachment; filename=affiliate-statement-{statement.currency}-{statement.period}.csv")
            return response
        return success_response(snapshot)


portal_api.add_resource(AffiliateMeResource, "/me")
portal_api.add_resource(AffiliateApplyResource, "/apply")
portal_api.add_resource(AffiliateLinkResource, "/links")
portal_api.add_resource(AffiliateConversionsResource, "/conversions")
portal_api.add_resource(AffiliateBalancesResource, "/balances")
portal_api.add_resource(AffiliatePayoutsResource, "/payouts")
portal_api.add_resource(AffiliateStatementsResource, "/statements")
portal_api.add_resource(AffiliateStatementResource, "/statements/<int:statement_id>")


# --- Studio ----------------------------------------------------------------------------------------------

def _affiliate_or_404(affiliate_id):
    affiliate = db.session.get(Affiliate, affiliate_id)
    if affiliate is None:
        raise ApiError("Affiliate not found.", 404, code="not_found")
    return affiliate


class AdminAffiliateListResource(Resource):
    @permission_required("partners.manage")
    def get(self):
        query = Affiliate.query
        if request.args.get("status"):
            query = query.filter_by(status=request.args["status"])
        rows = query.order_by(Affiliate.created_at.desc(), Affiliate.id.desc()).all()
        return success_response([svc.affiliate_payload(a) for a in rows])

    @permission_required("partners.manage")
    def post(self):
        affiliate = svc.create_affiliate(_json(), current_user)
        return success_response(svc.affiliate_payload(affiliate), status=201)


class AdminAffiliateResource(Resource):
    @permission_required("partners.manage")
    def get(self, affiliate_id):
        affiliate = _affiliate_or_404(affiliate_id)
        return success_response({**svc.affiliate_payload(affiliate),
                                 "agreements": [svc.agreement_payload(g) for g in affiliate.agreements],
                                 "codes": [svc.code_payload(c) for c in affiliate.codes],
                                 "visits": svc.visit_totals(affiliate.id),
                                 "balances": [money(svc.affiliate_balances(affiliate.id, c))
                                              for c in svc.SUPPORTED_CURRENCIES]})

    @permission_required("partners.manage")
    def patch(self, affiliate_id):
        affiliate = svc.update_affiliate(affiliate_id, _json(), current_user)
        return success_response(svc.affiliate_payload(affiliate))


class AdminAffiliateStatusResource(Resource):
    @permission_required("partners.manage")
    def post(self, affiliate_id):
        body = _json()
        affiliate = svc.change_status(affiliate_id, body.get("status"), body.get("reason"), current_user)
        return success_response(svc.affiliate_payload(affiliate))


class AdminAffiliateAgreementsResource(Resource):
    @permission_required("partners.manage")
    def post(self, affiliate_id):
        agreement = svc.create_agreement(affiliate_id, _json(), current_user)
        return success_response(svc.agreement_payload(agreement), status=201)


class AdminAgreementResource(Resource):
    @permission_required("partners.manage")
    def patch(self, agreement_id):
        agreement = svc.update_agreement(agreement_id, _json(), current_user)
        return success_response(svc.agreement_payload(agreement))


class AdminAgreementActivateResource(Resource):
    @permission_required("finance.approve")
    def post(self, agreement_id):
        return success_response(svc.agreement_payload(svc.activate_agreement(agreement_id, current_user)))


class AdminAgreementEndResource(Resource):
    @permission_required("partners.manage")
    def post(self, agreement_id):
        body = _json()
        return success_response(svc.agreement_payload(svc.end_agreement(agreement_id, body.get("reason"),
                                                                        current_user)))


class AdminAffiliateCodesResource(Resource):
    @permission_required("partners.manage")
    def post(self, affiliate_id):
        body = request.get_json(silent=True) or {}
        requested = body.get("code") if isinstance(body, dict) else None
        return success_response(svc.code_payload(svc.create_code(affiliate_id, requested, current_user)), status=201)


class AdminCodeRetireResource(Resource):
    @permission_required("partners.manage")
    def post(self, code_id):
        return success_response(svc.code_payload(svc.retire_code(code_id, current_user)))


class AdminConversionListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        query = AffiliateConversion.query
        if request.args.get("affiliate_id", "").isdigit():
            query = query.filter_by(affiliate_id=int(request.args["affiliate_id"]))
        if request.args.get("review_status"):
            query = query.filter_by(review_status=request.args["review_status"])
        page = paginate(query.order_by(AffiliateConversion.recognized_at.desc(), AffiliateConversion.id.desc()))
        return success_response([svc.conversion_payload(c) for c in page["items"]], meta=page["meta"])


class AdminConversionReviewResource(Resource):
    @permission_required("finance.manage")
    def post(self, conversion_id):
        body = _json()
        conversion = svc.review_conversion(conversion_id, body.get("action"), body.get("note"), current_user)
        return success_response(svc.conversion_payload(conversion))


class AdminConversionChargebackResource(Resource):
    @permission_required("finance.manage")
    def post(self, conversion_id):
        body = _json()
        if body.get("outcome"):
            conversion = svc.resolve_chargeback(conversion_id, body["outcome"], current_user)
        else:
            conversion = svc.record_chargeback(conversion_id, body.get("amountMinor"), body.get("reference"),
                                               current_user)
        return success_response(svc.conversion_payload(conversion))


class AdminAffiliateReportResource(Resource):
    """Aggregate per affiliate and currency. No buyer data."""

    @permission_required("finance.view")
    def get(self):
        rows = db.session.query(
            AffiliateConversion.affiliate_id, AffiliateConversion.currency, func.count(AffiliateConversion.id),
            func.sum(AffiliateConversion.charged_minor), func.sum(AffiliateConversion.commission_minor),
        ).group_by(AffiliateConversion.affiliate_id, AffiliateConversion.currency).all()
        out = []
        for affiliate_id, currency, count, sales, commission in rows:
            balance = svc.affiliate_balances(affiliate_id, currency)
            out.append({"affiliateId": affiliate_id, "affiliate": svc.affiliate_display_name(affiliate_id),
                        "currency": currency, "conversions": int(count),
                        "verifiedSales": svc._money(int(sales), currency),
                        "commissionAtSale": svc._money(int(commission), currency),
                        "currentCommission": svc._money(balance["earningsMinor"], currency),
                        "eligible": svc._money(balance["eligibleMinor"], currency)})
        return success_response(out)


class AdminAffiliateSettingsResource(Resource):
    @permission_required("partners.manage")
    def get(self):
        return success_response({"disclosure": svc.disclosure_text()})

    @permission_required("partners.manage")
    def put(self):
        return success_response({"disclosure": svc.save_disclosure(_json().get("disclosure"), current_user)})


admin_api.add_resource(AdminAffiliateListResource, "/affiliates")
admin_api.add_resource(AdminAffiliateSettingsResource, "/affiliates/settings")
admin_api.add_resource(AdminAffiliateReportResource, "/affiliates/report")
admin_api.add_resource(AdminConversionListResource, "/affiliates/conversions")
admin_api.add_resource(AdminConversionReviewResource, "/affiliates/conversions/<int:conversion_id>/review")
admin_api.add_resource(AdminConversionChargebackResource, "/affiliates/conversions/<int:conversion_id>/chargeback")
admin_api.add_resource(AdminAffiliateResource, "/affiliates/<int:affiliate_id>")
admin_api.add_resource(AdminAffiliateStatusResource, "/affiliates/<int:affiliate_id>/status")
admin_api.add_resource(AdminAffiliateAgreementsResource, "/affiliates/<int:affiliate_id>/agreements")
admin_api.add_resource(AdminAffiliateCodesResource, "/affiliates/<int:affiliate_id>/codes")
admin_api.add_resource(AdminAgreementResource, "/affiliates/agreements/<int:agreement_id>")
admin_api.add_resource(AdminAgreementActivateResource, "/affiliates/agreements/<int:agreement_id>/activate")
admin_api.add_resource(AdminAgreementEndResource, "/affiliates/agreements/<int:agreement_id>/end")
admin_api.add_resource(AdminCodeRetireResource, "/affiliates/codes/<int:code_id>/retire")
