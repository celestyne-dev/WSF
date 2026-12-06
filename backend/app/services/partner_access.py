"""Batch D (D1c/D3a): organization-scoped partner authorization.

Every partner-facing request names the partner in the URL and is checked
here against the caller's PartnerMember row. A user who is not a member
gets 404 (the partner's existence is not revealed); a member without the
needed role gets 403. Global WSF roles are NOT consulted: a WSF admin uses
the Studio endpoints, not the partner ones, and a partner member never
gains any global permission.
"""
from flask_jwt_extended import current_user

from app.extensions import db
from app.models.partners import PartnerMember, PartnerProfile
from app.utils.responses import ApiError

# Which partner roles may do what. "owner" may do everything a partner can.
CAPABILITIES = {
    "finance.read": ("owner", "finance_viewer"),
    "reports.read": ("owner", "reporting_viewer", "finance_viewer"),
    "content.edit": ("owner", "content_editor"),
    "content.read": ("owner", "content_editor", "reporting_viewer"),
    "organization.read": ("owner", "content_editor", "finance_viewer", "reporting_viewer"),
}
# Partner statuses in which members may still sign in to read records.
READABLE_STATUSES = ("approved", "active", "suspended", "terminated")


def memberships(user):
    return PartnerMember.query.filter_by(user_id=user.id).all() if user else []


def require_partner(partner_id, capability):
    if capability not in CAPABILITIES:
        raise ValueError(capability)
    member = PartnerMember.query.filter_by(partner_id=partner_id, user_id=current_user.id).first()
    partner = db.session.get(PartnerProfile, partner_id) if member is not None else None
    if member is None or partner is None or partner.status not in READABLE_STATUSES:
        raise ApiError("Not found.", 404, code="not_found")
    if member.role not in CAPABILITIES[capability]:
        raise ApiError("Your role in this organization doesn't allow this.", 403, code="forbidden")
    return partner, member
