"""Studio (Batch D1a): commercial learning partners, partner members,
versioned agreements and commerce activation switches.

Permissions: partners.manage (profiles, members, draft agreements);
finance.approve (approve, activate, suspend, resume, terminate agreements);
finance.manage (activation switches). Partner users never reach these
endpoints: they hold no global permission.
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.partners import PARTNER_STATUSES, PartnerAgreement, PartnerMember, PartnerProfile
from app.models.people import Organization
from app.services import partners as svc
from app.services.audit import log_action
from app.services.commerce_activation import activation_payload, save_activation
from app.services.edit_conflicts import check_version, pop_expected_version
from app.utils.responses import ApiError, success_response

admin_partners_bp = Blueprint("admin_partners", __name__)
api = Api(admin_partners_bp)


def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send a JSON object.", 422, code="validation_error")
    return data


def _partner_or_404(partner_id):
    partner = db.session.get(PartnerProfile, partner_id)
    if partner is None:
        raise ApiError("Partner not found.", 404, code="not_found")
    return partner


def _agreement_or_404(agreement_id):
    agreement = db.session.get(PartnerAgreement, agreement_id)
    if agreement is None:
        raise ApiError("Agreement not found.", 404, code="not_found")
    return agreement


class PartnerListResource(Resource):
    @permission_required("partners.manage", "finance.view")
    def get(self):
        query = PartnerProfile.query.join(Organization, PartnerProfile.organization_id == Organization.id)
        status = request.args.get("status")
        if status:
            if status not in PARTNER_STATUSES:
                raise ApiError("Unknown status.", 422, code="validation_error")
            query = query.filter(PartnerProfile.status == status)
        search = (request.args.get("q") or "").strip()
        if search:
            query = query.filter(Organization.name.ilike(f"%{search[:100]}%"))
        rows = query.order_by(Organization.name).all()
        return success_response([svc.partner_payload(p) for p in rows])

    @permission_required("partners.manage")
    def post(self):
        partner = svc.create_partner(_json(), current_user)
        return success_response(svc.partner_payload(partner, detail=True), status=201)


class PartnerDetailResource(Resource):
    @permission_required("partners.manage", "finance.view")
    def get(self, partner_id):
        return success_response(svc.partner_payload(_partner_or_404(partner_id), detail=True))

    @permission_required("partners.manage")
    def put(self, partner_id):
        partner = _partner_or_404(partner_id)
        data = _json()
        expected = pop_expected_version(data)
        check_version(partner, expected, "This partner")
        svc.update_partner(partner, data, current_user)
        return success_response(svc.partner_payload(partner, detail=True))


class PartnerStatusResource(Resource):
    @permission_required("partners.manage")
    def post(self, partner_id):
        data = _json()
        partner = svc.change_partner_status(_partner_or_404(partner_id), data.get("status"), data.get("reason"),
                                            current_user)
        return success_response(svc.partner_payload(partner, detail=True))


class PartnerMemberListResource(Resource):
    @permission_required("partners.manage")
    def post(self, partner_id):
        partner = _partner_or_404(partner_id)
        svc.add_member(partner, _json(), current_user)
        db.session.refresh(partner)
        return success_response(svc.partner_payload(partner, detail=True), status=201)


class PartnerMemberResource(Resource):
    def _member(self, partner_id, member_id):
        member = PartnerMember.query.filter_by(id=member_id, partner_id=partner_id).first()
        if member is None:
            raise ApiError("Member not found.", 404, code="not_found")
        return member

    @permission_required("partners.manage")
    def put(self, partner_id, member_id):
        svc.update_member_role(self._member(partner_id, member_id), _json().get("role"), current_user)
        return success_response(svc.partner_payload(_partner_or_404(partner_id), detail=True))

    @permission_required("partners.manage")
    def delete(self, partner_id, member_id):
        svc.remove_member(self._member(partner_id, member_id), current_user)
        return success_response(svc.partner_payload(_partner_or_404(partner_id), detail=True))


class PartnerAgreementListResource(Resource):
    @permission_required("partners.manage")
    def post(self, partner_id):
        agreement = svc.create_agreement(_partner_or_404(partner_id), _json(), current_user)
        return success_response(svc.agreement_payload(agreement), status=201)


class AgreementDetailResource(Resource):
    @permission_required("partners.manage", "finance.view")
    def get(self, agreement_id):
        return success_response(svc.agreement_payload(_agreement_or_404(agreement_id)))

    @permission_required("partners.manage")
    def put(self, agreement_id):
        agreement = _agreement_or_404(agreement_id)
        data = _json()
        expected = pop_expected_version(data)
        check_version(agreement, expected, "This agreement")
        svc.update_agreement(agreement, data, current_user)
        return success_response(svc.agreement_payload(agreement))

    @permission_required("partners.manage")
    def delete(self, agreement_id):
        svc.delete_draft_agreement(_agreement_or_404(agreement_id), current_user)
        return success_response({"deleted": True})


class AgreementActionResource(Resource):
    @permission_required("finance.approve", "partners.manage")
    def post(self, agreement_id, action):
        agreement = _agreement_or_404(agreement_id)
        data = request.get_json(silent=True) or {}
        reason = data.get("reason") if isinstance(data, dict) else None
        if action == "approve":
            result = svc.approve_agreement(agreement, current_user)
        elif action == "activate":
            result = svc.activate_agreement(agreement, current_user)
        elif action in ("suspend", "resume", "terminate"):
            status = {"suspend": "suspended", "resume": "active", "terminate": "terminated"}[action]
            result = svc.set_agreement_status(agreement, status, reason, current_user)
        elif action == "new-version":
            if not current_user.has_permission("partners.manage"):
                raise ApiError("You do not have permission to do this.", 403, code="forbidden")
            result = svc.new_agreement_version(agreement, current_user)
            return success_response(svc.agreement_payload(result), status=201)
        else:
            raise ApiError("Unknown action.", 404, code="not_found")
        return success_response(svc.agreement_payload(result))


class CommerceActivationResource(Resource):
    @permission_required("finance.view", "finance.manage", "partners.manage")
    def get(self):
        return success_response(activation_payload())

    @permission_required("finance.manage")
    def put(self):
        data = _json()
        before = {f["key"]: f["enabled"] for f in activation_payload()}
        after = save_activation(data)
        db.session.commit()
        changed = {k: after[k] for k in after if after[k] != before.get(k)}
        log_action(current_user, "commerce.activation_changed", "SiteSetting", "commerce_activation",
                   changes={"changed": changed})
        return success_response(activation_payload())


api.add_resource(PartnerListResource, "/partners")
api.add_resource(PartnerDetailResource, "/partners/<int:partner_id>")
api.add_resource(PartnerStatusResource, "/partners/<int:partner_id>/status")
api.add_resource(PartnerMemberListResource, "/partners/<int:partner_id>/members")
api.add_resource(PartnerMemberResource, "/partners/<int:partner_id>/members/<int:member_id>")
api.add_resource(PartnerAgreementListResource, "/partners/<int:partner_id>/agreements")
api.add_resource(AgreementDetailResource, "/agreements/<int:agreement_id>")
api.add_resource(AgreementActionResource, "/agreements/<int:agreement_id>/<string:action>")
api.add_resource(CommerceActivationResource, "/activation")


# --- D2: reconciliation of existing partner programmes (O27) ---------------------------------------

class PartnerProgramReconciliationResource(Resource):
    """Read-only list of partner programmes whose access or sale setup needs
    an owner decision. Nothing is changed automatically: existing learners
    keep their access."""

    @permission_required("partners.manage", "finance.view")
    def get(self):
        from app.models.learning import LearningProgram
        from app.services.course_purchases import course_ineligibility
        from app.services.partners import covering_agreement, partner_for_organization

        rows = []
        for program in LearningProgram.query.filter(LearningProgram.provider_organization_id.isnot(None)) \
                .order_by(LearningProgram.title).all():
            partner = partner_for_organization(program.provider_organization_id)
            agreement = covering_agreement(program)
            issues = []
            if program.access_type == "circle_only":
                issues.append("WSF Circle-only: Circle members get this partner programme with no partner "
                              "compensation model (O22/O27).")
            if partner is None:
                issues.append("The provider organization has no partner record.")
            elif agreement is None:
                issues.append("No active agreement covers this programme.")
            if program.access_type == "product" and program.status == "published":
                reason = course_ineligibility(program)
                if reason:
                    issues.append(f"Not on sale: {reason}")
            rows.append({
                "programId": program.id, "title": program.title, "slug": program.slug, "status": program.status,
                "accessType": program.access_type,
                "organization": program.provider_organization.name if program.provider_organization else None,
                "partnerId": partner.id if partner else None, "partnerStatus": partner.status if partner else None,
                "agreementId": agreement.id if agreement else None,
                "agreementReference": f"{agreement.reference} v{agreement.version}" if agreement else None,
                "issues": issues,
            })
        return success_response(rows)


api.add_resource(PartnerProgramReconciliationResource, "/reconciliation/programs")


# --- D3a: staff quality review of partner-authored programmes ------------------------------------

class PartnerReviewQueueResource(Resource):
    @permission_required("learning.manage")
    def get(self):
        from app.models.learning import LearningProgram
        from app.services.partner_content import review_payload

        status = request.args.get("review_status")
        query = LearningProgram.query.filter(LearningProgram.review_status.isnot(None))
        if status:
            query = query.filter(LearningProgram.review_status == status)
        rows = []
        for program in query.order_by(LearningProgram.updated_at.desc()).limit(200).all():
            row = review_payload(program)
            row["organization"] = program.provider_organization.name if program.provider_organization else None
            rows.append(row)
        return success_response(rows)


class PartnerReviewDetailResource(Resource):
    @permission_required("learning.manage")
    def get(self, program_id):
        from app.models.learning import LearningProgram
        from app.services.partner_content import review_payload

        program = db.session.get(LearningProgram, program_id)
        if program is None or program.review_status is None:
            raise ApiError("Partner course not found.", 404, code="not_found")
        payload = review_payload(program, detail=True)
        payload["organization"] = program.provider_organization.name if program.provider_organization else None
        payload["checklist"] = _review_checklist(program)
        return success_response(payload)

    @permission_required("learning.manage")
    def post(self, program_id, action=None):
        from app.services import partner_content

        body = request.get_json(silent=True) or {}
        if action == "approve":
            program = partner_content.approve(program_id, current_user, body.get("notes"))
        elif action == "request-changes":
            program = partner_content.request_changes(program_id, current_user, body.get("notes"))
        else:
            raise ApiError("Not found.", 404, code="not_found")
        return success_response(partner_content.review_payload(program, detail=True))


def _review_checklist(program):
    """Facts the reviewer checks (D3.5). Informational: approval is always
    the reviewer's explicit decision, never automatic."""
    from app.services.course_purchases import course_ineligibility

    lessons = [lesson for m in program.modules for lesson in m.lessons]
    return [
        {"item": "Curriculum", "ok": bool(lessons), "detail": f"{len(program.modules)} modules, {len(lessons)} lessons"},
        {"item": "Learning outcomes", "ok": bool(program.learning_outcomes),
         "detail": f"{len(program.learning_outcomes or [])} listed"},
        {"item": "Instructor", "ok": program.primary_instructor_id is not None,
         "detail": "Set by WSF in Studio before publishing"},
        {"item": "Cover image", "ok": program.hero_media_id is not None, "detail": "Check rights and alt text"},
        {"item": "Commercial set-up", "ok": course_ineligibility(program) is None,
         "detail": course_ineligibility(program) or "Can be sold"},
        {"item": "Certificate", "ok": True, "detail": "Off unless the partner agreement approves it"},
        {"item": "Accessibility, media rights, copyright, learning claims, policy references", "ok": None,
         "detail": "Reviewer's judgement"},
    ]


api.add_resource(PartnerReviewQueueResource, "/reviews")
api.add_resource(PartnerReviewDetailResource, "/reviews/<int:program_id>", "/reviews/<int:program_id>/<string:action>")
