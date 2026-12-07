"""Batch D5: Studio discount codes (DISCOUNT_CODES.md).

Viewing needs finance.view; creating, editing, enabling and disabling need
finance.manage (a code changes what customers are charged). There is no
delete: a code with redemptions is kept for accounting and disabled.
Editing affects future checkouts only; every payment keeps its snapshot.
"""
from flask import Blueprint, Response, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.discounts import DiscountCode
from app.services import discounts as svc
from app.utils.responses import ApiError, success_response

admin_discounts_bp = Blueprint("admin_discounts", __name__)
api = Api(admin_discounts_bp)


def _code_or_404(code_id):
    code = db.session.get(DiscountCode, code_id)
    if code is None:
        raise ApiError("Discount code not found.", 404, code="not_found")
    return code


class DiscountListResource(Resource):
    @permission_required("finance.view")
    def get(self):
        rows = DiscountCode.query.order_by(DiscountCode.created_at.desc(), DiscountCode.id.desc()).all()
        return success_response([svc.code_payload(c) for c in rows])

    @permission_required("finance.manage")
    def post(self):
        code = svc.create_code(request.get_json(silent=True), current_user)
        return success_response(svc.code_payload(code), status=201)


class DiscountDetailResource(Resource):
    @permission_required("finance.view")
    def get(self, code_id):
        return success_response(svc.code_payload(_code_or_404(code_id)))

    @permission_required("finance.manage")
    def patch(self, code_id):
        _code_or_404(code_id)
        return success_response(svc.code_payload(svc.update_code(code_id, request.get_json(silent=True), current_user)))


class DiscountRedemptionsResource(Resource):
    @permission_required("finance.view")
    def get(self, code_id):
        code = _code_or_404(code_id)
        return success_response({"totals": svc.totals(code), "redemptions": svc.redemption_rows(code)})


class DiscountExportResource(Resource):
    @permission_required("finance.view")
    def get(self, code_id):
        code = _code_or_404(code_id)
        return Response(svc.redemptions_csv(code), mimetype="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="discount-{code.code.lower()}.csv"'})


api.add_resource(DiscountListResource, "/discounts")
api.add_resource(DiscountDetailResource, "/discounts/<int:code_id>")
api.add_resource(DiscountRedemptionsResource, "/discounts/<int:code_id>/redemptions")
api.add_resource(DiscountExportResource, "/discounts/<int:code_id>/redemptions.csv")
