"""Batch D6b: Studio programme sponsorships (SPONSORED_LEARNING.md).

Managed by partnerships.manage, the same permission that manages Sponsor
campaigns. Linking a discount code additionally needs finance.manage (it is
checked in the service). Sponsors themselves have no login and no access
to any of this: staff share an aggregate report when the sponsorship
permits it.
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.sponsorships import ProgramSponsorship
from app.services import sponsorships as svc
from app.services.audit import log_action
from app.utils.responses import ApiError, success_response

admin_sponsorships_bp = Blueprint("admin_sponsorships", __name__)
api = Api(admin_sponsorships_bp)


def _get(sponsorship_id):
    s = db.session.get(ProgramSponsorship, sponsorship_id)
    if s is None:
        raise ApiError("Sponsorship not found.", 404, code="not_found")
    return s


class SponsorshipListResource(Resource):
    @permission_required("partnerships.manage")
    def get(self):
        query = ProgramSponsorship.query
        for arg, column in (("sponsor_id", ProgramSponsorship.sponsor_id),
                            ("program_id", ProgramSponsorship.learning_program_id),
                            ("path_id", ProgramSponsorship.learning_path_id)):
            if request.args.get(arg, type=int):
                query = query.filter(column == request.args.get(arg, type=int))
        rows = query.order_by(ProgramSponsorship.created_at.desc(), ProgramSponsorship.id.desc()).all()
        return success_response([svc.admin_payload(s) for s in rows])

    @permission_required("partnerships.manage")
    def post(self):
        s = svc.create_sponsorship(request.get_json(silent=True), current_user)
        db.session.commit()
        log_action(current_user, "sponsorship.create", "ProgramSponsorship", s.id, None)
        return success_response(svc.admin_payload(s), status=201)


class SponsorshipDetailResource(Resource):
    @permission_required("partnerships.manage")
    def get(self, sponsorship_id):
        return success_response(svc.admin_payload(_get(sponsorship_id)))

    @permission_required("partnerships.manage")
    def patch(self, sponsorship_id):
        _get(sponsorship_id)
        s = svc.update_sponsorship(svc.lock_sponsorship(sponsorship_id), request.get_json(silent=True), current_user)
        db.session.commit()
        log_action(current_user, "sponsorship.update", "ProgramSponsorship", s.id, None)
        return success_response(svc.admin_payload(s))

    @permission_required("partnerships.manage")
    def delete(self, sponsorship_id):
        s = svc.lock_sponsorship(sponsorship_id)
        if s.status != "draft":
            raise ApiError("Only a draft can be deleted; an activated sponsorship is kept for history.", 409,
                           code="delete_restricted")
        db.session.delete(s)
        db.session.commit()
        log_action(current_user, "sponsorship.delete", "ProgramSponsorship", sponsorship_id, None)
        return success_response({"deleted": True})


class SponsorshipStatusResource(Resource):
    @permission_required("partnerships.manage")
    def post(self, sponsorship_id):
        body = request.get_json(silent=True) or {}
        _get(sponsorship_id)
        s = svc.change_status(svc.lock_sponsorship(sponsorship_id), body.get("status"), current_user,
                              body.get("reason"))
        db.session.commit()
        log_action(current_user, f"sponsorship.{s.status}", "ProgramSponsorship", s.id, {"reason": s.end_reason})
        return success_response(svc.admin_payload(s))


class SponsorshipReportResource(Resource):
    @permission_required("partnerships.manage")
    def get(self, sponsorship_id):
        s = _get(sponsorship_id)
        if s.status == "draft":
            raise ApiError("A draft sponsorship has no report yet.", 409, code="sponsorship_draft")
        report = svc.sponsorship_report(s)
        report["reportingPermitted"] = s.reporting_permitted
        return success_response(report)


api.add_resource(SponsorshipListResource, "/sponsorships")
api.add_resource(SponsorshipDetailResource, "/sponsorships/<int:sponsorship_id>")
api.add_resource(SponsorshipStatusResource, "/sponsorships/<int:sponsorship_id>/status")
api.add_resource(SponsorshipReportResource, "/sponsorships/<int:sponsorship_id>/report")
