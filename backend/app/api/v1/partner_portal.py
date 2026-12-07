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


# --- D3a: partner self-service authoring ----------------------------------------------------------
# Every route: active account + membership of THIS partner + the role's
# capability (partner_access.require_partner) + the programme belongs to
# this partner's organization (partner_content.partner_program). Studio
# endpoints are never reachable this way.

from app.extensions import limiter  # noqa: E402
from app.models.learning import LearningProgram  # noqa: E402
from app.services import partner_content as content  # noqa: E402


def _json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object.", 422, code="validation_error")
    return data


def _program_detail(program):
    from app.api.v1.learning import program_schema

    data = program_schema.dump(program)
    data["reviewStatus"] = program.review_status
    return data


class PartnerProgramListResource(Resource):
    @active_user_required
    def get(self, partner_id):
        partner, _ = require_partner(partner_id, "content.read")
        rows = LearningProgram.query.filter(LearningProgram.provider_organization_id == partner.organization_id,
                                            LearningProgram.review_status.isnot(None)) \
            .order_by(LearningProgram.updated_at.desc()).all()
        return success_response([content.review_payload(p) for p in rows])

    @active_user_required
    def post(self, partner_id):
        partner, _ = require_partner(partner_id, "content.edit")
        program = content.create_draft(partner, _json_body(), current_user)
        return success_response(_program_detail(program), status=201)


class PartnerProgramImportResource(Resource):
    decorators = [limiter.limit("20 per hour")]

    @active_user_required
    def post(self, partner_id):
        from app.api.v1.learning import _import_document

        partner, _ = require_partner(partner_id, "content.edit")
        program, result = content.import_draft(partner, _import_document(), current_user)
        return success_response({"program": _program_detail(program), **result}, status=201)


class PartnerProgramDetailResource(Resource):
    @active_user_required
    def get(self, partner_id, program_id):
        partner, _ = require_partner(partner_id, "content.read")
        return success_response(_program_detail(content.partner_program(partner, program_id)))

    @active_user_required
    def patch(self, partner_id, program_id):
        partner, _ = require_partner(partner_id, "content.edit")
        program = content.update_details(partner, program_id, _json_body(), current_user)
        return success_response(_program_detail(program))


class PartnerProgramCurriculumResource(Resource):
    @active_user_required
    def put(self, partner_id, program_id):
        partner, _ = require_partner(partner_id, "content.edit")
        program = content.save_curriculum(partner, program_id, _json_body(), current_user)
        return success_response(_program_detail(program))


class PartnerProgramReviewResource(Resource):
    @active_user_required
    def get(self, partner_id, program_id, action=None):
        partner, _ = require_partner(partner_id, "content.read")
        return success_response(content.review_payload(content.partner_program(partner, program_id), detail=True, for_partner=True))

    @active_user_required
    def post(self, partner_id, program_id, action=None):
        partner, _ = require_partner(partner_id, "content.edit")
        if action == "submit":
            program = content.submit(partner, program_id, current_user, (request.get_json(silent=True) or {}).get("notes"))
        elif action == "withdraw":
            program = content.withdraw(partner, program_id, current_user)
        else:
            raise ApiError("Not found.", 404, code="not_found")
        return success_response(content.review_payload(program, detail=True, for_partner=True))


# Storage locations and uploader ids are staff-only; partners get the public
# URL, variants and descriptive fields (D3c: "expose no storage paths").
_PARTNER_MEDIA_HIDDEN = ("file_path", "stored_filename", "uploaded_by_id", "uploaded_by", "organization_id")


def partner_media(media):
    from app.api.v1.media import media_schema

    data = media_schema.dump(media)
    for key in _PARTNER_MEDIA_HIDDEN:
        data.pop(key, None)
    return data


class PartnerMediaResource(Resource):
    decorators = [limiter.limit("60 per hour")]

    @active_user_required
    def get(self, partner_id):
        from app.models.media import Media

        partner, _ = require_partner(partner_id, "content.read")
        rows = Media.query.filter_by(organization_id=partner.organization_id).order_by(Media.id.desc()).limit(200).all()
        return success_response([partner_media(m) for m in rows])

    @active_user_required
    def post(self, partner_id):
        partner, _ = require_partner(partner_id, "content.edit")
        media = content.upload_media(partner, request.files.get("file"), current_user, request.form.get("alt_text"))
        return success_response(partner_media(media), status=201)


class PartnerMaterialResource(Resource):
    decorators = [limiter.limit("30 per minute")]

    @active_user_required
    def get(self, partner_id, program_id):
        from app.models.learning_material import LearningMaterial

        partner, _ = require_partner(partner_id, "content.read")
        program = content.partner_program(partner, program_id)
        return success_response([m.to_dict() for m in LearningMaterial.query.filter_by(
            learning_program_id=program.id).order_by(LearningMaterial.id).all()])

    @active_user_required
    def post(self, partner_id, program_id):
        partner, _ = require_partner(partner_id, "content.edit")
        material = content.upload_material(partner, program_id, request.files.get("file"), request.form.get("title"),
                                           current_user)
        return success_response(material.to_dict(), status=201)


class PartnerMediaDetailResource(Resource):
    decorators = [limiter.limit("60 per hour")]

    @active_user_required
    def patch(self, partner_id, media_id):
        partner, _ = require_partner(partner_id, "content.edit")
        return success_response(partner_media(
            content.update_media(partner, media_id, request.get_json(silent=True), current_user)))

    @active_user_required
    def delete(self, partner_id, media_id):
        partner, _ = require_partner(partner_id, "content.edit")
        return success_response(content.delete_media(partner, media_id, current_user))


class PartnerMaterialDetailResource(Resource):
    decorators = [limiter.limit("30 per minute")]

    @active_user_required
    def patch(self, partner_id, program_id, material_id):
        partner, _ = require_partner(partner_id, "content.edit")
        title = (request.get_json(silent=True) or {}).get("title")
        return success_response(content.rename_material(partner, program_id, material_id, title, current_user).to_dict())

    @active_user_required
    def delete(self, partner_id, program_id, material_id):
        partner, _ = require_partner(partner_id, "content.edit")
        return success_response(content.delete_material(partner, program_id, material_id, current_user))


api.add_resource(PartnerProgramListResource, "/partners/<int:partner_id>/programs")
api.add_resource(PartnerProgramImportResource, "/partners/<int:partner_id>/programs/import")
api.add_resource(PartnerProgramDetailResource, "/partners/<int:partner_id>/programs/<int:program_id>")
api.add_resource(PartnerProgramCurriculumResource, "/partners/<int:partner_id>/programs/<int:program_id>/curriculum")
api.add_resource(PartnerProgramReviewResource, "/partners/<int:partner_id>/programs/<int:program_id>/review",
                 "/partners/<int:partner_id>/programs/<int:program_id>/review/<string:action>")
api.add_resource(PartnerMediaResource, "/partners/<int:partner_id>/media")
api.add_resource(PartnerMaterialResource, "/partners/<int:partner_id>/programs/<int:program_id>/materials")


# --- D3b: overview, aggregate reports, organization -----------------------------------------------

class PartnerOverviewResource(Resource):
    @active_user_required
    def get(self, partner_id):
        from app.services.partner_reports import partner_overview

        partner, _ = require_partner(partner_id, "organization.read")
        return success_response(partner_overview(partner))


class PartnerReportsResource(Resource):
    @active_user_required
    def get(self, partner_id):
        from app.services.partner_access import CAPABILITIES
        from app.services.partner_reports import partner_report

        partner, member = require_partner(partner_id, "reports.read")
        return success_response(partner_report(partner, member.role in CAPABILITIES["finance.read"]))


class PartnerOrganizationResource(Resource):
    @active_user_required
    def get(self, partner_id):
        from app.services.partner_reports import organization_payload

        partner, member = require_partner(partner_id, "organization.read")
        return success_response(organization_payload(partner, member))


api.add_resource(PartnerOverviewResource, "/partners/<int:partner_id>/overview")
api.add_resource(PartnerReportsResource, "/partners/<int:partner_id>/reports")
api.add_resource(PartnerOrganizationResource, "/partners/<int:partner_id>/organization")
api.add_resource(PartnerMediaDetailResource, "/partners/<int:partner_id>/media/<int:media_id>")
api.add_resource(PartnerMaterialDetailResource,
                 "/partners/<int:partner_id>/programs/<int:program_id>/materials/<int:material_id>")
