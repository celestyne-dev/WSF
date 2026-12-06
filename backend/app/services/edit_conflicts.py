"""Platform hardening: optimistic concurrency for Studio editors.

An editor sends the `updated_at` it loaded as `expectedUpdatedAt`. If the
record changed since (another admin or another tab saved), the write is
refused with 409 edit_conflict instead of silently overwriting it. The
token is optional, so older clients keep working unchanged.
"""
import datetime

from app.utils.responses import ApiError


def pop_expected_version(payload):
    """Removes `expectedUpdatedAt` from the JSON payload (so schemas that
    reject unknown fields never see it) and parses it."""
    if not isinstance(payload, dict):
        return None
    raw = payload.pop("expectedUpdatedAt", None)
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError("expectedUpdatedAt must be an ISO timestamp.", 422, code="validation_error")


def check_version(record, expected, label="This item"):
    if expected is None or getattr(record, "updated_at", None) is None:
        return
    current = record.updated_at
    if expected.tzinfo is None and current.tzinfo is not None:
        expected = expected.replace(tzinfo=current.tzinfo)
    if abs((current - expected).total_seconds()) > 0.000001:
        by = getattr(record, "updated_by", None)
        raise ApiError(
            f"{label} was changed by someone else (or in another tab) after you opened it. "
            "Your changes are still in the editor and have not been saved.",
            409,
            code="edit_conflict",
            errors={"currentUpdatedAt": current.isoformat(), "updatedBy": getattr(by, "full_name", None) if by else None},
        )
