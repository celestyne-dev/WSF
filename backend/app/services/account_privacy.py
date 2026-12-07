"""Self-service data export, account deletion and privacy requests (Step 16).

FK AUDIT — every foreign key to users.id (SQLAlchemy metadata: 61; the
database has 60 because media.uploaded_by_id was never created there, a
pre-existing drift) is classified in FK_TREATMENT below. A test fails if a
new FK appears without a decision.
  delete  : removed with the account (sessions, tokens, 2FA, saved items,
            registrations, enrolments, certificates, notifications, roles,
            comment restrictions/preferences — ON DELETE CASCADE)
  detach  : kept without the link to the person (SET NULL, or nulled here):
            staff authorship/review references, audit log, analytics events,
            comments ("Former member"), community member link, consent records
  retain  : payment records, kept 6 years and detached (circle/resource
            payments, subscriptions, purchases, orders)
  block   : staff-only NOT NULL references (internal notes). An account with
            staff roles can't be deleted self-service at all (a Super Admin
            removes staff).

Deletion: request -> every session revoked at once (auth_version bump) and
the account can't be used (login only offers cancellation) -> 14-day grace
period, cancellable by signing in or by the emailed link -> purge_due()
(the scheduled maintenance job) deletes/anonymises everything per the table.
"""
from datetime import date, datetime, timedelta, timezone

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select, update

from app.extensions import db
from app.models.privacy import PRIVACY_REQUEST_TARGET_DAYS, PrivacyRequest
from app.models.user import User

GRACE_PERIOD = timedelta(days=14)
_CANCEL_SALT = "wsf-account-deletion-cancel-v1"
_LOGIN_CANCEL_SALT = "wsf-account-deletion-login-cancel-v1"
NON_STAFF_ROLES = {"member", "employer"}

D, X, R, B = "delete", "detach", "retain", "block"
FK_TREATMENT = {
    "analytics_events.user_id": (X, "event kept, person unlinked (deleted at 14 months by retention)"),
    "article_revisions.created_by_id": (X, "staff authorship reference"),
    "articles.approved_by_user_id": (X, "staff reference"),
    "articles.created_by_id": (X, "staff reference"),
    "audit_logs.user_id": (X, "audit history kept, identity link removed (SET NULL)"),
    "authors.user_id": (X, "published byline profile kept, account link removed"),
    "circle_payments.user_id": (R, "payment record, 6 years (SET NULL)"),
    "circle_subscriptions.user_id": (R, "billing record, 6 years (SET NULL)"),
    "comment_events.actor_id": (X, "moderation history, person unlinked"),
    "comment_events.subject_user_id": (X, "moderation history, person unlinked"),
    "comment_notification_preferences.user_id": (D, "reply-email choice"),
    "comment_reports.reporter_id": (X, "report kept, reporter unlinked"),
    "comment_restrictions.created_by_id": (X, "moderator reference"),
    "comment_restrictions.lifted_by_id": (X, "moderator reference"),
    "comment_restrictions.user_id": (D, "restriction on the deleted account"),
    "comments.approved_by_id": (X, "moderator reference"),
    "comments.removed_by_id": (X, "moderator reference"),
    "comments.user_id": (X, "comments kept as 'Former member' (or removed on request), IP hash cleared"),
    "consent_records.user_id": (X, "kept 2 years after deletion (account_deleted_at), unlinked"),
    "contact_inquiries.assigned_to_user_id": (X, "staff reference"),
    "contact_inquiries.resolved_by_user_id": (X, "staff reference"),
    "contact_notes.user_id": (B, "staff note author (staff only)"),
    "directory_listings.reviewed_by_user_id": (X, "staff reference"),
    "directory_listings.verified_by_user_id": (X, "staff reference"),
    "directory_submission_notes.user_id": (B, "staff note author (staff only)"),
    "directory_submissions.reviewed_by_user_id": (X, "staff reference"),
    "event_registrations.user_id": (D, "the person's registrations"),
    "jobs.posted_by_id": (X, "listing kept, poster unlinked"),
    "learning_certificates.user_id": (D, "certificates deleted (public verification then shows not found)"),
    "learning_enrollments.user_id": (D, "enrolments + lesson progress"),
    "learning_material_tokens.user_id": (D, "learning material download tokens (hashes only)"),
    "learning_materials.uploaded_by_id": (X, "staff reference (uploaded course file kept)"),
    "learning_assignment_submissions.reviewer_id": (X, "staff reviewer reference (the learner's own submissions go with her enrolment)"),
    "media.uploaded_by_id": (X, "uploaded media kept, uploader unlinked"),
    # Batch D: partner and finance records are kept (financial obligations and
    # history); only the staff/actor link is removed. The append-only
    # triggers allow exactly this SET NULL of an actor column.
    "partner_profiles.created_by_id": (X, "staff reference (partner record kept)"),
    "partner_profiles.updated_by_id": (X, "staff reference (partner record kept)"),
    "partner_agreements.created_by_id": (X, "staff reference (agreement and its terms kept)"),
    "partner_agreements.approved_by_id": (X, "staff reference (agreement and its terms kept)"),
    "partner_agreements.activated_by_id": (X, "staff reference (agreement and its terms kept)"),
    "partner_members.added_by_id": (X, "staff reference (membership kept)"),
    "partner_members.user_id": (D, "her partner-organization membership ends with the account"),
    "ledger_entries.created_by_id": (X, "actor reference (append-only ledger kept)"),
    "sale_adjustments.recorded_by_id": (X, "actor reference (refund/chargeback record kept)"),
    "payouts.proposed_by_id": (X, "staff reference (payout record kept)"),
    "payouts.approved_by_id": (X, "staff reference (payout record kept)"),
    "payouts.completed_by_id": (X, "staff reference (payout record kept)"),
    "payouts.reconciled_by_id": (X, "staff reference (payout record kept)"),
    "financial_statements.finalized_by_id": (X, "staff reference (finalized statement kept)"),
    "learning_program_reviews.created_by_id": (X, "actor reference (review history kept)"),
    "purchase_partial_refunds.recorded_by_id": (X, "staff reference (refund record kept for accounting)"),
    "discount_codes.created_by_id": (X, "staff reference (Batch D5)"),
    "discount_code_accounts.user_id": (D, "eligibility for an account-specific discount code (Batch D5)"),
    "discount_redemptions.user_id": (X, "discount use kept for accounting, person unlinked (SET NULL, Batch D5)"),
    # Batch D6a: an affiliate's commission and payout record is a financial
    # obligation: kept, unlinked from the account (SET NULL). Staff columns detach.
    "affiliates.user_id": (R, "affiliate financial record kept, account unlinked (SET NULL, Batch D6a)"),
    "affiliates.created_by_id": (X, "staff reference (Batch D6a)"),
    "affiliates.reviewed_by_id": (X, "staff reference (Batch D6a)"),
    "affiliate_agreements.created_by_id": (X, "staff reference (agreement terms kept, Batch D6a)"),
    "affiliate_agreements.activated_by_id": (X, "staff reference (agreement terms kept, Batch D6a)"),
    "affiliate_codes.created_by_id": (X, "staff reference (Batch D6a)"),
    "affiliate_conversions.reviewed_by_id": (X, "staff reviewer reference (conversion kept, Batch D6a)"),
    "program_sponsorships.created_by_id": (X, "staff reference (sponsorship kept, Batch D6b)"),
    "program_sponsorships.activated_by_id": (X, "staff reference (sponsorship kept, Batch D6b)"),
    "member_notes.user_id": (B, "staff note author (staff only)"),
    "members.user_id": (D, "the linked community member profile is deleted"),
    "mentorship_application_notes.user_id": (B, "staff note author (staff only)"),
    "mentorship_applications.reviewed_by_id": (X, "staff reference"),
    "mentorship_match_notes.user_id": (B, "staff note author (staff only)"),
    "newsletter_send_records.actor_id": (X, "staff reference"),
    "newsletter_subscriber_events.actor_id": (X, "staff reference"),
    "newsletter_suppression_imports.actor_id": (X, "staff reference"),
    "nomination_notes.user_id": (B, "staff note author (staff only)"),
    "nominations.assigned_reviewer_id": (X, "staff reference"),
    "notifications.recipient_user_id": (D, "the person's notifications"),
    "order_notes.user_id": (B, "staff note author (staff only)"),
    "orders.user_id": (R, "payment record, 6 years (SET NULL)"),
    "page_revisions.created_by_id": (X, "staff reference"),
    "pages.last_reviewed_by_id": (X, "staff reference"),
    "pages.updated_by_id": (X, "staff reference"),
    "partnership_inquiries.assigned_to_id": (X, "staff reference"),
    "partnership_notes.user_id": (B, "staff note author (staff only)"),
    "password_reset_tokens.user_id": (D, "reset tokens"),
    "privacy_requests.created_by_id": (X, "staff reference"),
    "privacy_requests.user_id": (X, "the request documents the deletion; name/email cleared"),
    "email_verification_tokens.user_id": (D, "verification links (hashes only) deleted with the account"),
    "refresh_sessions.user_id": (D, "sessions"),
    "resource_download_tokens.user_id": (D, "download tokens"),
    "resource_payments.user_id": (R, "payment record, 6 years (SET NULL)"),
    "resource_purchases.user_id": (R, "purchase record, 6 years (SET NULL)"),
    "saved_items.user_id": (D, "saved items"),
    "story_submissions.assigned_editor_id": (X, "staff reference"),
    "submission_notes.user_id": (B, "staff note author (staff only)"),
    "token_blocklist.user_id": (D, "revoked-token entries"),
    "two_factor_recovery_codes.user_id": (D, "2FA recovery codes"),
    "user_roles.user_id": (D, "role assignments"),
    "user_two_factor.user_id": (D, "2FA secret"),
}


class AccountPrivacyError(Exception):
    def __init__(self, message, status=400, code="account_privacy_error"):
        super().__init__(message)
        self.status = status
        self.code = code


def _now():
    return datetime.now(timezone.utc)


def _aware(value):
    return value if value is None or value.tzinfo else value.replace(tzinfo=timezone.utc)


def user_foreign_keys():
    """[(table, column, ondelete, nullable)] for every FK to users.id."""
    rows = []
    for table in db.metadata.sorted_tables:
        for fk in table.foreign_keys:
            if fk.column.table.name == "users":
                rows.append((table, fk.parent, (fk.ondelete or "NO ACTION").upper(), fk.parent.nullable))
    return rows


# --- privacy requests --------------------------------------------------------------------------


def open_privacy_request(*, request_type, user=None, source="studio", details=None, requester_name=None,
                         requester_email=None, status="open", created_by=None):
    now = _now()
    row = PrivacyRequest(user_id=user.id if user else None, request_type=request_type, status=status, source=source,
                         details=details, requester_name=requester_name or (user.full_name if user else None),
                         requester_email=requester_email or (user.email if user else None), opened_at=now,
                         due_at=now + timedelta(days=PRIVACY_REQUEST_TARGET_DAYS),
                         completed_at=now if status == "completed" else None,
                         created_by_id=created_by.id if created_by else None)
    db.session.add(row)
    db.session.flush()
    return row


# --- export ------------------------------------------------------------------------------------

# Never exported: credentials, token hashes, keyed IP hashes, payment gateway
# internals, staff-only fields.
_NEVER = {"password_hash", "auth_version", "token_hash", "code_hash", "secret_encrypted", "pending_secret_encrypted",
          "ip_hash", "ip_hash_expires_at", "unsubscribe_token", "provider_snapshot", "authorization_url", "dedupe_key",
          "admin_tags", "referral_note", "last_used_step", "jti"}


def _value(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _rows(table_name, where_column, value, exclude=(), limit=None):
    table = db.metadata.tables[table_name]
    stmt = select(table).where(table.c[where_column] == value).order_by(table.c[table.primary_key.columns.keys()[0]])
    if limit:
        stmt = stmt.limit(limit)
    skip = _NEVER | set(exclude)
    return [{k: _value(v) for k, v in row._mapping.items() if k not in skip}
            for row in db.session.execute(stmt).all()]


def build_export(user):
    """Everything WSF holds that is this person's own data, as JSON-able
    dicts. Never other people's data, credentials, token hashes, IP hashes or
    staff-only notes."""
    from app.models.newsletter import NewsletterSubscriber, NewsletterSubscriberEvent
    from app.models.submissions import StorySubmission
    from app.services.comments import comments_for_export
    from app.services.two_factor import is_enabled

    account = {
        "email": user.email, "first_name": user.first_name, "last_name": user.last_name,
        "display_name": user.display_name, "bio": user.bio, "country_code": user.country_code,
        "created_at": _value(user.created_at), "last_login_at": _value(user.last_login_at),
        # Ownership proof (Batch 4 corrections); is_verified was never proof.
        "email_verified": user.email_verified_at is not None,
        "email_verified_at": _value(user.email_verified_at), "roles": sorted(user.role_names()),
        "career_goals": user.career_goals, "two_factor_enabled": is_enabled(user),
        "avatar_url": user.avatar.public_url if user.avatar else None,
        "age_confirmed_at": _value(user.age_confirmed_at),
        "age_confirmed_minimum": user.age_confirmed_minimum,
        "terms_version_accepted": user.terms_version_accepted,
        "privacy_version_accepted": user.privacy_version_accepted,
        "legal_accepted_at": _value(user.legal_accepted_at),
        "certificate_public_name": user.certificate_public_name,
    }
    enrollments = _rows("learning_enrollments", "user_id", user.id)
    for e in enrollments:
        e["lesson_progress"] = _rows("learning_lesson_progress", "enrollment_id", e["id"])
        e["media_positions"] = _rows("learning_media_positions", "enrollment_id", e["id"])  # Phase 5
        e["assessment_attempts"] = _rows("learning_assessment_attempts", "enrollment_id", e["id"])  # scores only
        e["assessment_sessions"] = _rows("learning_assessment_sessions", "enrollment_id", e["id"])  # Phase 6
        e["assignment_submissions"] = _rows("learning_assignment_submissions", "enrollment_id", e["id"],
                                            exclude=("reviewer_id",))  # Phase 7: answers + feedback
    orders = _rows("orders", "user_id", user.id)
    for o in orders:
        o["items"] = _rows("order_items", "order_id", o["id"])
    # Independently collected records (newsletter, story submissions) are
    # matched only by email address. A bare email match is not proof that
    # this account holder sent them, so they are included only once the
    # account has proven it controls the address; otherwise the export says
    # so and points to a verified privacy request. Nominations, contact
    # enquiries and mentorship applications are never matched by email here.
    owns_email = user.email_verified_at is not None
    subscriber = NewsletterSubscriber.query.filter_by(email=user.email.lower()).first() if owns_email else None
    newsletter = None
    if subscriber is not None:
        newsletter = {
            "status": subscriber.status, "consent_at": _value(subscriber.consent_at),
            "consent_version": subscriber.consent_version, "consent_source": subscriber.consent_source,
            "confirmed_at": _value(subscriber.confirmed_at), "subscribed_at": _value(subscriber.subscribed_at),
            "unsubscribed_at": _value(subscriber.unsubscribed_at), "interests": [t.slug for t in subscriber.interests],
            "history": [{"event": e.event, "at": _value(e.created_at)} for e in NewsletterSubscriberEvent.query
                        .filter_by(subscriber_id=subscriber.id).order_by(NewsletterSubscriberEvent.id).all()],
        }
    stories = [{"reference": s.reference, "title": s.title, "summary": s.summary, "body": s.body,
                "status": s.status, "submitted_at": _value(s.created_at) if hasattr(s, "created_at") else None}
               for s in (StorySubmission.query.filter_by(email=user.email.lower()).all() if owns_email else [])]
    return {
        "format": "wsf-account-export-v1",
        "generated_at": _value(_now()),
        "account": account,
        "sign_in_sessions": _rows("refresh_sessions", "user_id", user.id),
        "community_membership": _rows("members", "user_id", user.id),
        "saved_items": _rows("saved_items", "user_id", user.id),
        "event_registrations": _rows("event_registrations", "user_id", user.id),
        "learning_enrollments": enrollments,
        "learning_certificates": _rows("learning_certificates", "user_id", user.id),
        "circle_subscriptions": _rows("circle_subscriptions", "user_id", user.id),
        "circle_payments": _rows("circle_payments", "user_id", user.id),
        "resource_purchases": _rows("resource_purchases", "user_id", user.id),
        "resource_payments": _rows("resource_payments", "user_id", user.id),
        "orders": orders,
        "comments": comments_for_export(user),
        "comment_reply_emails": _rows("comment_notification_preferences", "user_id", user.id),
        "newsletter": newsletter,
        "cookie_consent_records": _rows("consent_records", "user_id", user.id),
        "story_submissions": stories,
        "notifications": _rows("notifications", "recipient_user_id", user.id),
        "analytics_events": _rows("analytics_events", "user_id", user.id, limit=5000),
        "privacy_requests": _rows("privacy_requests", "user_id", user.id, exclude=("admin_notes", "created_by_id")),
        # Batch D: her own partner memberships, discount uses and affiliate
        # record (never staff notes, buyer payment references or review flags).
        "partner_memberships": _rows("partner_members", "user_id", user.id, exclude=("added_by_id",)),
        "discount_redemptions": _rows("discount_redemptions", "user_id", user.id),
        "affiliate": _affiliate_export(user),
        "independent_records": independent_records_note(user),
    }


def _affiliate_export(user):
    from app.models.affiliates import Affiliate

    affiliate = Affiliate.query.filter_by(user_id=user.id).first()
    if affiliate is None:
        return None
    staff = ("internal_notes", "created_by_id", "reviewed_by_id")
    return {
        "profile": _rows("affiliates", "id", affiliate.id, exclude=staff)[0],
        "agreements": _rows("affiliate_agreements", "affiliate_id", affiliate.id,
                            exclude=("created_by_id", "activated_by_id")),
        "codes": _rows("affiliate_codes", "affiliate_id", affiliate.id, exclude=("created_by_id",)),
        "conversions": _rows("affiliate_conversions", "affiliate_id", affiliate.id,
                             exclude=("resource_payment_id", "payment_reference", "flags", "review_note",
                                      "reviewed_by_id", "partner_sale_id", "chargeback_reference")),
    }


def independent_records_note(user):
    """How records collected outside the account are treated (export + deletion)."""
    base = ("Nominations, contact enquiries and mentorship applications are kept separately from your account and "
            "are not included here; ask for them with a privacy request.")
    if user.email_verified_at is not None:
        return {"email_verified": True, "newsletter_and_stories_included": True, "note": base}
    return {"email_verified": False, "newsletter_and_stories_included": False,
            "note": "Your email address isn't confirmed, so newsletter and story records sent from it are not "
                    "included. Confirm your email, or send a privacy request so we can check them. " + base}


# --- deletion ----------------------------------------------------------------------------------


def has_external_recurring_billing(user):
    """WSF's own Paystack checkout is one-off charges per period (no recurring
    charge API is used: app/services/paystack.py), so deleting the account
    leaves nothing charging. A current subscription on a recurring plan that
    is billed OUTSIDE WSF (a provider subscription id was recorded, or the
    plan sends members to an external billing portal) may keep charging the
    person; WSF can't safely cancel that itself."""
    from app.models.circle import CIRCLE_RECURRING_BILLING_INTERVALS, CircleSubscription

    for sub in CircleSubscription.query.filter(CircleSubscription.user_id == user.id,
                                               CircleSubscription.status.in_(("pending", "active", "past_due"))).all():
        plan = sub.plan
        if plan is None or plan.billing_interval not in CIRCLE_RECURRING_BILLING_INTERVALS or sub.cancel_at_period_end:
            continue
        if sub.provider_subscription_id or plan.manage_billing_url:
            return True
    return False


def deletion_blockers(user):
    """Reasons this account can't be deleted automatically (self-service,
    grace-period purge or inactive-account retention): staff accounts, rows
    in tables that must not lose their account, and externally billed
    recurring subscriptions (manual privacy review instead)."""
    blockers = []
    if set(user.role_names()) - NON_STAFF_ROLES:
        blockers.append("staff_roles")
    if has_external_recurring_billing(user):
        blockers.append("external_recurring_billing")
    for table, column, ondelete, nullable in user_foreign_keys():
        if FK_TREATMENT.get(f"{table.name}.{column.name}", (None,))[0] == B:
            if db.session.execute(select(column).where(column == user.id).limit(1)).first() is not None:
                blockers.append(f"{table.name}")
    return blockers


def _serializer(salt):
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=salt)


def request_deletion(user, password, remove_comments=False):
    from app.services.audit import log_action
    from app.services.email import TRANSACTIONAL, send_email
    from app.services.refresh_sessions import invalidate_user_sessions

    if not password or not user.check_password(password):
        raise AccountPrivacyError("Your password isn't right.", 422, "invalid_credentials")
    if user.deletion_scheduled_for is not None:
        raise AccountPrivacyError("Deletion is already scheduled.", 409, "deletion_already_scheduled")
    blockers = deletion_blockers(user)
    if "external_recurring_billing" in blockers:
        # Never leave a recurring charge running against a deleted account:
        # route to a manually reviewed privacy request instead.
        open_privacy_request(request_type="deletion", user=user, source="self_service", status="open",
                             details="Self-service deletion requested, but the account has a recurring membership "
                                     "billed outside WSF. Cancel the billing first, then complete the deletion.")
        db.session.commit()
        raise AccountPrivacyError("Your membership renews through an external billing service, so we'll handle this "
                                  "deletion by hand to make sure the billing stops. We've logged your request and will "
                                  "be in touch.", 409, "deletion_needs_review")
    if blockers:
        raise AccountPrivacyError("Staff accounts can't be deleted here. Ask a Super Admin.", 409, "deletion_blocked")
    now = _now()
    user.deletion_requested_at = now
    user.deletion_scheduled_for = now + GRACE_PERIOD
    user.deletion_remove_comments = bool(remove_comments)
    # Every session ends now; nothing issued before this works any more.
    invalidate_user_sessions(user, "deletion_requested")
    open_privacy_request(request_type="deletion", user=user, source="self_service", status="in_progress",
                         details=f"Self-service deletion scheduled for {user.deletion_scheduled_for.date().isoformat()}"
                                 f"{'; also remove comments' if remove_comments else ''}.")
    db.session.commit()
    log_action(user, "account.deletion_requested", "User", user.id, {"remove_comments": bool(remove_comments)})
    token = _serializer(_CANCEL_SALT).dumps({"u": user.id, "r": _request_stamp(now)})
    base = current_app.config["FRONTEND_URL"].rstrip("/")
    when = user.deletion_scheduled_for.strftime("%d %B %Y")
    send_email(user.email, "Your Women Shaping Futures account is scheduled for deletion",
               f"You asked us to delete your Women Shaping Futures account. It will be permanently deleted on {when}.\n\n"
               "Until then you can change your mind: sign in, or use this link to cancel the deletion:\n"
               f"{base}/account/deletion/cancel/{token}\n\n"
               "If you didn't ask for this, use the link above and change your password.\n",
               category=TRANSACTIONAL)
    return user


def _cancel(user, how):
    from app.services.audit import log_action

    if user.deletion_scheduled_for is None:
        return False
    user.deletion_requested_at = None
    user.deletion_scheduled_for = None
    user.deletion_remove_comments = False
    for row in PrivacyRequest.query.filter_by(user_id=user.id, request_type="deletion", status="in_progress").all():
        row.status = "declined"
        row.completed_at = _now()
        row.admin_notes = ((row.admin_notes or "") + f"\nCancelled by the member ({how}).").strip()
    db.session.commit()
    log_action(user, "account.deletion_cancelled", "User", user.id, {"via": how})
    return True


def _request_stamp(moment):
    """The deletion request's time in whole microseconds (what PostgreSQL
    stores), so a link from an earlier request in the same second can't
    cancel a later one."""
    return int(moment.timestamp()) * 1_000_000 + moment.microsecond


def cancel_with_email_token(token):
    try:
        data = _serializer(_CANCEL_SALT).loads(token or "", max_age=int(GRACE_PERIOD.total_seconds()) + 86400)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("u"))
    if user is None or user.deletion_requested_at is None or \
            _request_stamp(_aware(user.deletion_requested_at)) != data.get("r"):
        return None
    _cancel(user, "email link")
    return user


def issue_login_cancel_token(user):
    """Login of an account scheduled for deletion: no session, only the
    option to cancel (10 minutes, after a correct password)."""
    return _serializer(_LOGIN_CANCEL_SALT).dumps({"u": user.id, "av": user.auth_version})


def cancel_with_login_token(token):
    try:
        data = _serializer(_LOGIN_CANCEL_SALT).loads(token or "", max_age=600)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("u"))
    if user is None or user.auth_version != data.get("av") or user.deletion_scheduled_for is None:
        return None
    _cancel(user, "sign-in")
    return user


def purge_user(user):
    """Permanently delete one account per FK_TREATMENT. Caller commits."""
    from app.models.comment import Comment  # noqa: F401  (detach helper below)
    from app.models.community import Member
    from app.models.consent import ConsentRecord
    from app.models.submissions import StorySubmission
    from app.models.token_blocklist import TokenBlocklist
    from app.services.comments import detach_user_comments

    uid, email, now = user.id, user.email.lower(), _now()
    summary = {"comments_removed": bool(user.deletion_remove_comments)}
    detach_user_comments(uid, remove=bool(user.deletion_remove_comments))

    # Records collected independently of the account (story submissions,
    # newsletter subscriptions, nominations, contact enquiries, mentorship
    # applications) are matched only by email address. A matching address
    # never establishes ownership on its own, so none of them is deleted,
    # anonymised or unsubscribed automatically. If any exist, a separate
    # privacy request is opened for staff to review by hand (keeping the
    # address, which is needed to find them).
    from app.models.newsletter import NewsletterSubscriber

    matched = {"story_submissions": StorySubmission.query.filter_by(email=email).count(),
               "newsletter": NewsletterSubscriber.query.filter_by(email=email).count()}
    summary["independent_records"] = "left_for_manual_review" if any(matched.values()) else "none"
    if any(matched.values()):
        open_privacy_request(
            request_type="deletion", source="account_deletion", status="open", requester_email=email,
            details=("Account deleted. Records sent from this address independently of the account were NOT "
                     f"changed automatically (story submissions: {matched['story_submissions']}, newsletter "
                     f"subscriptions: {matched['newsletter']}"
                     f"{'; the address was verified' if user.email_verified_at else '; the address was never verified'}). "
                     "Check with the person before deleting or anonymising them; published stories stay unless they "
                     "ask otherwise."))

    # The linked community member profile is the person's own data.
    from app.models.mentorship import MentorshipApplication

    for member in Member.query.filter_by(user_id=uid).all():
        MentorshipApplication.query.filter_by(member_id=member.id).update({"member_id": None},
                                                                            synchronize_session=False)
        db.session.delete(member)

    ConsentRecord.query.filter_by(user_id=uid).update({"account_deleted_at": now}, synchronize_session=False)
    TokenBlocklist.query.filter_by(user_id=uid).delete(synchronize_session=False)
    for row in PrivacyRequest.query.filter_by(user_id=uid).all():
        row.requester_name = None
        row.requester_email = None
        if row.request_type == "deletion" and row.status != "completed":
            row.status = "completed"
            row.completed_at = now
    # Every other nullable reference with no ON DELETE rule is nulled here.
    for table, column, ondelete, nullable in user_foreign_keys():
        if ondelete == "NO ACTION" and nullable and table.name != "token_blocklist":
            db.session.execute(update(table).where(column == uid).values({column.name: None}))
    db.session.flush()
    db.session.delete(user)
    db.session.flush()
    return summary


def purge_due(now=None):
    """Purge every account whose grace period has ended. Idempotent; logs
    counts only. Returns {"purged": n, "skipped": n}."""
    from app.services.audit import log_action

    now = now or _now()
    purged = skipped = 0
    for user in User.query.filter(User.deletion_scheduled_for.isnot(None), User.deletion_scheduled_for <= now).all():
        if deletion_blockers(user):
            skipped += 1
            continue
        uid = user.id
        summary = purge_user(user)
        db.session.commit()
        log_action(None, "account.purged", "User", uid, summary)
        purged += 1
    return {"purged": purged, "skipped": skipped}
