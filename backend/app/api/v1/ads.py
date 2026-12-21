"""GET /api/v1/ads/eligibility?kind=article&slug=<slug>

AdSense Phase 3: the viewer-specific advertising decision for one page
(app/services/ad_eligibility.py). The answer depends on who is asking, so
it is never cacheable by a shared cache: Cache-Control: private, no-store
and Vary: Authorization. It carries only {eligible, reason, consentRequired,
testMode}: no membership, plan, purchase or account detail.

The viewer is the bearer token on the request, verified here. A request
without one is an anonymous visitor. A token that is present but cannot be
verified (expired, revoked, malformed) is NOT treated as anonymous: the
answer is 401 "viewer_unresolved" (no advertising), which the browser's API
client answers with its usual silent session refresh and one retry
(frontend/src/api/client.js), so a member whose token lapsed never sees an
ad in between.
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_restful import Api, Resource

from app.extensions import limiter
from app.services.ad_eligibility import VIEWER_UNRESOLVED, decide
from app.services.advertising_settings import advertising_active, get_advertising_settings
from app.utils.responses import error_response, success_response

ads_bp = Blueprint("ads", __name__)
api = Api(ads_bp)

PRIVATE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}
NO_STORE = {"Cache-Control": "no-store"}


def _viewer():
    """(user_or_None, resolved)."""
    if not request.headers.get("Authorization"):
        return None, True
    try:
        verify_jwt_in_request()
    except Exception:  # noqa: BLE001 - any token problem = unresolved
        return None, False
    user = current_user
    if user is None:
        return None, False
    return user, True


class AdEligibilityResource(Resource):
    decorators = [limiter.limit("120 per minute")]

    def get(self):
        user, resolved = _viewer()
        if not resolved:
            body, status = error_response("Your session needs refreshing.", 401, code=VIEWER_UNRESOLVED)
            return body, status, PRIVATE
        decision = decide(request.args.get("kind"), request.args.get("slug"), user, viewer_resolved=resolved)
        try:
            test_mode = bool(get_advertising_settings()["testMode"])
        except Exception:  # noqa: BLE001
            test_mode = True
        body, status = success_response(
            {**decision, "consentRequired": True, "testMode": test_mode}
        )
        return body, status, PRIVATE


class AdStatusResource(Resource):
    # An open tab asks about once a minute while a unit is on screen.
    decorators = [limiter.limit("30 per minute")]

    def get(self):
        try:
            active = advertising_active()
        except Exception:  # noqa: BLE001 - unknown = off in the browser
            body, status = error_response("Advertising status unavailable.", 503, code="status_unavailable")
            return body, status, NO_STORE
        body, status = success_response({"active": bool(active)})
        return body, status, NO_STORE


api.add_resource(AdEligibilityResource, "/eligibility")
api.add_resource(AdStatusResource, "/status")
