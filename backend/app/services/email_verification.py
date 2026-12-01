"""First-party email verification (Batch 4 corrections).

* Secure random link token (only its SHA-256 hash is stored), valid 24 hours.
* A new link supersedes every earlier unused one; each link works once.
* Accounts registered under the verification-required flow get no normal
  authenticated access until verified (app/auth/decorators.py). Accounts
  that predate it keep access and are offered verification.
* Independent of newsletter double opt-in.
Audit events never contain the token."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models.email_verification import EmailVerificationToken
from app.models.user import User

TOKEN_LIFETIME = timedelta(hours=24)


def _now():
    return datetime.now(timezone.utc)


def _aware(value):
    return value if value is None or value.tzinfo else value.replace(tzinfo=timezone.utc)


def _hash(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_verified(user):
    return user is not None and user.email_verified_at is not None


def verification_pending(user):
    """True when this account may not be used until its email is verified."""
    return bool(user is not None and user.email_verification_required and user.email_verified_at is None)


LEARNING_RETURN_RE = re.compile(r"^/learning/[a-z0-9][a-z0-9-]{0,218}(\?enroll=1)?$")


def safe_learning_return(path):
    """An internal course path (optionally ?enroll=1), else None. Nothing
    else may ride along in a verification link."""
    return path if isinstance(path, str) and LEARNING_RETURN_RE.match(path) else None


def send_verification(user, actor=None, next_path=None):
    """Issue a fresh link (superseding earlier unused ones) and email it.
    Returns True only if the email service reports a successful hand-off.
    Caller commits."""
    from app.services.audit import log_action
    from app.services.email import TRANSACTIONAL, send_email

    now = _now()
    EmailVerificationToken.query.filter_by(user_id=user.id, used_at=None, superseded_at=None).update(
        {"superseded_at": now}, synchronize_session=False)
    raw = secrets.token_urlsafe(32)
    db.session.add(EmailVerificationToken(user_id=user.id, email=user.email.lower(), token_hash=_hash(raw),
                                          expires_at=now + TOKEN_LIFETIME))
    db.session.flush()
    base = current_app.config["FRONTEND_URL"].rstrip("/")
    sent = send_email(
        user.email, "Confirm your email address for Women Shaping Futures",
        "Please confirm that this is your email address for your Women Shaping Futures account:\n\n"
        f"{base}/verify-email/{raw}{_next_query(next_path)}\n\n"
        "Open the link and press the button to confirm. It works once, for 24 hours.\n"
        "If you didn't create a Women Shaping Futures account, ignore this email.\n",
        category=TRANSACTIONAL)
    if not sent:
        # Nothing reached the person: don't leave a live link behind, and
        # let them try again straight away.
        EmailVerificationToken.query.filter_by(user_id=user.id, used_at=None, superseded_at=None).update(
            {"superseded_at": now}, synchronize_session=False)
    log_action(actor or user, "user.email_verification_sent" if sent else "user.email_verification_send_failed",
               "User", user.id)
    return bool(sent)


def _next_query(next_path):
    from urllib.parse import quote

    safe = safe_learning_return(next_path)
    return f"?next={quote(safe, safe='')}" if safe else ""


def verify_token(raw, password):
    """Returns (outcome, user). Outcomes: "verified", "already_verified",
    "expired", "superseded", "invalid", "wrong_password".

    Clicking the link proves control of the inbox; the account password
    proves the click comes from the account holder. Both are required, so
    an inbox owner can never unknowingly verify (and so unlock) an account
    someone else registered with their address. On success every session
    of the account ends and a fresh sign-in is required. The token and
    user rows are locked, so concurrent clicks, resends or an email change
    can't race it; a wrong password doesn't use up the link."""
    from app.services.audit import log_action
    from app.services.refresh_sessions import invalidate_user_sessions

    if not raw or not isinstance(raw, str) or len(raw) > 100:
        return "invalid", None
    row = (EmailVerificationToken.query.filter_by(token_hash=_hash(raw)).with_for_update().first())
    if row is None:
        return "invalid", None
    user = User.query.filter_by(id=row.user_id).with_for_update().populate_existing().first()
    if user is None or user.email.lower() != row.email:
        return "invalid", None  # the address changed since this link was sent
    if row.used_at is not None:
        return ("already_verified" if is_verified(user) else "invalid"), user
    if row.superseded_at is not None:
        return ("already_verified" if is_verified(user) else "superseded"), user
    if _aware(row.expires_at) <= _now():
        return "expired", user
    if not isinstance(password, str) or not password or not user.check_password(password):
        db.session.rollback()  # release the locks; the link stays usable
        log_action(user, "user.email_verification_wrong_password", "User", user.id)
        return "wrong_password", user
    now = _now()
    row.used_at = now
    first = user.email_verified_at is None
    if first:
        user.email_verified_at = now
        invalidate_user_sessions(user, "email_verified")
    db.session.commit()
    if first:
        log_action(user, "user.email_verified", "User", user.id)
        _issue_pending_certificates(user)
    return ("verified" if first else "already_verified"), user


def _issue_pending_certificates(user):
    """Certificates earned before the email was verified (Learning Phase 5).
    Never lets a certificate problem undo the verification itself."""
    from flask import current_app

    from app.services.learning_certificates import issue_pending_certificates

    from app.services.learning_emails import safely, send_certificate_ready_once

    try:
        issued = issue_pending_certificates(user)
        if issued:
            db.session.commit()
            for certificate in issued:
                safely(send_certificate_ready_once, certificate)
    except Exception:  # pragma: no cover - defensive
        db.session.rollback()
        current_app.logger.exception("Issuing pending certificates failed for user_id=%s", user.id)


def mark_verified_by_password_reset(user):
    """A completed password reset proves control of the inbox and has just
    ended every session: legitimate recovery for an owner whose address was
    used by someone else. Caller commits."""
    from app.services.audit import log_action

    if user.email_verified_at is None:
        user.email_verified_at = _now()
        EmailVerificationToken.query.filter_by(user_id=user.id, used_at=None, superseded_at=None).update(
            {"superseded_at": _now()}, synchronize_session=False)
        log_action(user, "user.email_verified_by_password_reset", "User", user.id)
        from app.services.learning_certificates import issue_pending_certificates

        issue_pending_certificates(user)  # caller commits


def email_changed(user):
    """An email change (staff edit) voids ownership proof, outstanding
    verification links and outstanding password-reset links (a reset link
    sent to the old address must not prove ownership of the new one), and
    ends every session."""
    from app.models.password_reset import PasswordResetToken
    from app.services.refresh_sessions import invalidate_user_sessions

    now = _now()
    user.email_verified_at = None
    EmailVerificationToken.query.filter_by(user_id=user.id, used_at=None, superseded_at=None).update(
        {"superseded_at": now}, synchronize_session=False)
    PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).update({"used_at": now},
                                                                              synchronize_session=False)
    invalidate_user_sessions(user, "email_changed")
