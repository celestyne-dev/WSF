"""Delivery for purchases made without an account (guest checkout).

Ownership vs. access, deliberately separate:
- A ResourcePurchase is the permanent record of ownership. It never expires.
- A PurchaseAccessToken (emailed) proves the holder received an email at the
  purchase address. It expires (Studio setting, bounded) and can always be
  renewed through purchase recovery — losing a link never loses the eBook.
- A ResourceDownloadToken authorizes one short download window and is
  re-checked against the purchase at redemption (refunds/revocations stop
  unused links).

Nothing here signs anyone in, creates an account, or links records by
matching email addresses. Claiming a guest purchase into an account needs
both an emailed token (proof of the purchase inbox) and a signed-in account
with a verified email.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.resource import PurchaseAccessToken, ResourceDownloadToken, ResourcePurchase
from app.services.audit import log_action
from app.services.email import send_email
from app.services.guest_checkout import get_checkout_settings
from app.services.money import format_money
from app.utils.responses import ApiError

_GENERIC_LINK_MESSAGE = "This link is invalid or has expired. You can request a new one."
RECOVERY_COOLDOWN = timedelta(minutes=2)


def _now():
    return datetime.now(timezone.utc)


def _hash(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def normalize_email(value):
    return (value or "").strip().lower()


def _frontend(path):
    return f"{(current_app.config.get('FRONTEND_URL') or '').rstrip('/')}{path}"


def _issue_access_token(*, purpose, purchase=None, email=None):
    settings = get_checkout_settings()
    lifetime = (timedelta(days=settings["accessLinkDays"]) if purpose == "access"
                else timedelta(minutes=settings["recoveryLinkMinutes"]))
    raw = secrets.token_urlsafe(32)
    db.session.add(PurchaseAccessToken(purpose=purpose, token_hash=_hash(raw),
                                       purchase_id=purchase.id if purchase else None,
                                       email=normalize_email(email) if email else None,
                                       expires_at=_now() + lifetime))
    return raw


def _amount(purchase):
    payment = _payment_of(purchase)
    return format_money(payment.amount_subunits, payment.currency) if payment else None


def _payment_of(purchase):
    from app.models.resource import ResourcePayment

    return ResourcePayment.query.filter_by(reference=purchase.payment_reference).first() \
        if purchase.payment_reference else None


def _support_line(settings):
    return (f"Questions about your order? Contact {settings['supportEmail']}."
            if settings["supportEmail"] else "Questions about your order? Reply to this email or use our contact page.")


def _confirmation_email(purchase, raw_token):
    """Receipt + access instructions. Guest purchases get a personal access
    link; account purchases point to My purchases (no guest token)."""
    settings = get_checkout_settings()
    resource = purchase.item
    is_bundle = purchase.course_bundle_id is not None
    # A bundle is delivered like a course: activation link for a guest,
    # My learning for an account.
    is_course = purchase.learning_program_id is not None or is_bundle
    name = purchase.customer_name or (purchase.user.first_name if purchase.user_id and purchase.user else None)
    lines = [f"Hello {name}," if name else "Hello,", ""]
    if settings["emailIntro"]:
        lines += [settings["emailIntro"], ""]
    lines += [
        "Thank you for your purchase from Women Shaping Futures. Your payment has been confirmed.",
        "",
        f"Order number: {purchase.order_number}",
        f"{'Bundle' if is_bundle else ('Course' if is_course else 'Product')}: {_item_title(resource)}",
        f"Purchase date: {purchase.purchased_at:%d %B %Y}" if purchase.purchased_at else "",
    ]
    if is_bundle:
        from app.services.course_bundles import grants_for

        lines.append("Courses included:")
        lines += [f"  - {grant.title}" for grant in grants_for(purchase)]
    amount = _amount(purchase)
    discount = _discount_summary(_payment_of(purchase))
    if discount:
        lines.append(f"Price: {discount['originalFormatted']}")
        lines.append(f"Discount ({discount['code']}): -{discount['discountFormatted']}")
    if amount:
        lines.append(f"Amount paid: {amount}")
    lines.append("")
    if raw_token and is_course:
        lines += [
            "Activate your course (this link is personal — please don't share it):",
            _frontend(f"/purchases/access#{raw_token}"),
            "",
            "Open the link, then sign in or create a free Women Shaping Futures account with this same email "
            "address (we'll ask you to confirm it) and choose \"Add to my account\". Your course then appears in "
            "My learning with your progress, assessments and certificate.",
            "",
            f"This link works for {settings['accessLinkDays']} days; you can always get a new one at "
            f"{_frontend('/recover-purchases')}.",
        ]
    elif is_bundle:
        lines += ["Your courses are ready in your account. Start learning:", _frontend("/account/learning"),
                  "Your receipt is in My purchases: " + _frontend("/account/purchases")]
    elif is_course:
        lines += ["Your course is ready in your account. Start learning:",
                  _frontend(f"/learning/{resource.slug}"),
                  "Your receipt is in My purchases: " + _frontend("/account/purchases")]
    elif raw_token:
        lines += [
            "Access your purchase (this link is personal — please don't share it):",
            _frontend(f"/purchases/access#{raw_token}"),
            "",
            f"This link works for {settings['accessLinkDays']} days. Your purchase doesn't expire: you can always get "
            f"a new link at {_frontend('/recover-purchases')} using this email address.",
            "",
            "Already have a Women Shaping Futures account with this email? Sign in, open the link above and choose "
            "\"Add to my account\" to keep your purchases together.",
        ]
    else:
        lines += ["Your purchase is in your account. Sign in and open My purchases to download it:",
                  _frontend("/account/purchases")]
    lines += ["", _support_line(settings)]
    return f"Your Women Shaping Futures order {purchase.order_number}", "\n".join(l for l in lines if l is not None)


MAX_EMAIL_ATTEMPTS = 5
SENDING_LEASE = timedelta(minutes=15)


def _retry_delay(attempts):
    return timedelta(minutes=min(5 * (2 ** max(attempts - 1, 0)), 240))


def _claim_send(purchase_id, *, condition, params=None):
    """Atomically claim the next delivery attempt (one worker wins)."""
    row = db.session.execute(text(
        "UPDATE resource_purchases SET confirmation_email_status = 'sending', "
        "confirmation_email_attempts = confirmation_email_attempts + 1, "
        "confirmation_email_last_attempt_at = now() "
        f"WHERE id = :id AND ({condition}) RETURNING id"), {"id": purchase_id, **(params or {})}).first()
    db.session.commit()
    return row is not None


def send_purchase_confirmation(purchase_id):
    """First delivery of a purchase confirmation (guest or account). Called
    after the purchase is committed, from every confirmation path (browser
    poll, webhook, staff re-check): only the first caller wins the claim.
    Failures are recorded and retried by the maintenance job; nothing here
    can undo the purchase."""
    if not _claim_send(purchase_id, condition="confirmation_email_status IS NULL"):
        return None
    return _deliver_confirmation(db.session.get(ResourcePurchase, purchase_id), actor=None)


def retry_confirmation_emails(now=None, limit=50):
    """Maintenance job: retry failed deliveries with backoff, and attempts
    whose worker died while "sending" (lease expired), up to
    MAX_EMAIL_ATTEMPTS. SMTP gives no exactly-once guarantee: a crash after
    the provider accepted a message but before success was recorded means
    the customer may receive the same receipt twice (never zero times, while
    attempts remain). Returns the number of attempts made."""
    now = now or _now()
    candidates = (ResourcePurchase.query.filter(
        ResourcePurchase.status == "active",
        ResourcePurchase.confirmation_email_status.in_(("failed", "sending")),
        ResourcePurchase.confirmation_email_attempts < MAX_EMAIL_ATTEMPTS)
        .order_by(ResourcePurchase.id).limit(limit).all())
    made = 0
    for purchase in candidates:
        last = purchase.confirmation_email_last_attempt_at
        if purchase.confirmation_email_status == "sending":
            due = last is None or last < now - SENDING_LEASE
        else:
            due = last is None or last < now - _retry_delay(purchase.confirmation_email_attempts)
        if not due:
            continue
        # Claim only if nobody else moved it since we read it.
        if _claim_send(purchase.id, condition="confirmation_email_status = :status AND "
                       "confirmation_email_attempts = :attempts",
                       params={"status": purchase.confirmation_email_status,
                               "attempts": purchase.confirmation_email_attempts}):
            made += 1
            _deliver_confirmation(db.session.get(ResourcePurchase, purchase.id), actor=None, retry=True)
    return made


def _deliver_confirmation(purchase, actor, retry=False):
    raw = None
    if purchase.checkout_mode == "guest" and purchase.user_id is None:
        raw = _issue_access_token(purpose="access", purchase=purchase)
        db.session.commit()
    subject, body = _confirmation_email(purchase, raw)
    to = purchase.customer_email or (purchase.user.email if purchase.user else None)
    try:
        sent = bool(to) and send_email(to, subject, body)
    except Exception:  # pragma: no cover - send_email itself never raises
        sent = False
    db.session.refresh(purchase)
    purchase.confirmation_email_status = "sent" if sent else "failed"
    if sent:
        purchase.confirmation_email_sent_at = _now()
    db.session.commit()
    action = "purchase.confirmation_email_" + ("sent" if sent else "failed") + ("_retry" if retry else "")
    log_action(actor, action, "ResourcePurchase", purchase.id,
               changes={"orderNumber": purchase.order_number, "attempts": purchase.confirmation_email_attempts})
    return purchase.confirmation_email_status


def resend_purchase_access(purchase, actor):
    """Staff: resend the receipt and access instructions (guest: a fresh
    access link; account: My purchases). Audited; not counted against the
    automatic retry budget."""
    if purchase.status != "active":
        raise ApiError("This purchase is no longer active.", 409, code="purchase_inactive")
    if not (purchase.customer_email or purchase.user_id):
        raise ApiError("This purchase has no email address to send to.", 422, code="no_recipient")
    log_action(actor, "purchase.confirmation_resend_requested", "ResourcePurchase", purchase.id)
    return _deliver_confirmation(purchase, actor)


# --- access links -------------------------------------------------------------------------------

def _usable_token(raw):
    if not raw or not isinstance(raw, str) or len(raw) > 200:
        raise ApiError(_GENERIC_LINK_MESSAGE, 404, code="link_invalid")
    token = PurchaseAccessToken.query.filter_by(token_hash=_hash(raw)).first()
    if token is None or token.revoked_at is not None or token.expires_at < _now():
        raise ApiError(_GENERIC_LINK_MESSAGE, 404, code="link_invalid")
    return token


def purchases_for_token(raw):
    """(token, active purchases it opens). Refunded, revoked and unpaid
    purchases are never included; nor are purchases already claimed into
    an account (they're managed there)."""
    token = _usable_token(raw)
    # Only active, never-claimed guest purchases: once claimed, a purchase is
    # managed by its account and no emailed token opens it again (even if
    # the account is later deleted).
    query = ResourcePurchase.query.filter(ResourcePurchase.status == "active",
                                          ResourcePurchase.checkout_mode == "guest",
                                          ResourcePurchase.user_id.is_(None),
                                          ResourcePurchase.claimed_at.is_(None))
    if token.purpose == "access":
        purchases = query.filter(ResourcePurchase.id == token.purchase_id).all()
    else:
        purchases = (query.filter(func.lower(ResourcePurchase.customer_email) == token.email)
                     .order_by(ResourcePurchase.purchased_at.desc()).all())
    return token, purchases


def _item_title(item):
    return getattr(item, "name", None) or getattr(item, "title", None)


def _discount_summary(payment):
    from app.services.discounts import snapshot_summary

    return snapshot_summary(payment)


def purchase_summary(purchase):
    resource = purchase.item
    kind = purchase.kind
    is_course = kind == "course"
    payment = _payment_of(purchase)
    cover = getattr(resource, "cover_media", None) or getattr(resource, "hero_media", None)
    extra = {}
    if kind == "bundle":
        from app.services.course_bundles import purchase_programs

        extra = {"programs": purchase_programs(purchase), "productType": "Course bundle", "fileFormat": None,
                 "courseUrl": None, "productName": (payment.bundle_snapshot or {}).get("name") if payment else None}
        extra["productName"] = extra["productName"] or _item_title(resource)
    return {
        "orderNumber": purchase.order_number,
        "status": purchase.status,
        "kind": kind,
        "purchasedAt": purchase.purchased_at.isoformat() if purchase.purchased_at else None,
        "productName": _item_title(resource),
        "productSlug": resource.slug,
        "productType": "Course" if is_course else resource.type,
        "fileFormat": None if is_course else resource.file_format,
        "courseUrl": f"/learning/{resource.slug}" if is_course else None,
        "coverUrl": getattr(cover, "public_url", None),
        "amount": payment.amount_subunits if payment else None,
        "currency": payment.currency if payment else None,
        "amountLabel": _amount(purchase),
        "claimed": purchase.user_id is not None,
        "discount": _discount_summary(payment),
        **extra,
    }


def issue_purchase_download(purchase):
    """Short-lived download authorization for an active purchase."""
    from app.services.resource_downloads import issue_download_token

    if purchase.status != "active":
        raise ApiError("This purchase is no longer active.", 409, code="purchase_inactive")
    if purchase.resource_id is None:
        raise ApiError("Courses are opened from your account, not downloaded.", 422, code="not_downloadable")
    raw = issue_download_token(purchase.resource, None, purchase=purchase,
                               ttl_minutes=get_checkout_settings()["downloadLinkMinutes"])
    db.session.commit()
    log_action(None, "purchase.download_issued", "ResourcePurchase", purchase.id)
    return f"/api/v1/resources/downloads/{raw}"


def download_via_token(raw, order_number):
    _token, purchases = purchases_for_token(raw)
    purchase = next((p for p in purchases if p.order_number == order_number), None)
    if purchase is None:
        raise ApiError(_GENERIC_LINK_MESSAGE, 404, code="link_invalid")
    return issue_purchase_download(purchase)


# --- recovery -----------------------------------------------------------------------------------

def request_recovery(email):
    """Always returns None and the caller always gives the same answer, so
    nobody can learn whether an address has purchases. An email is sent only
    when active unclaimed guest purchases exist, at most once per cooldown."""
    email = normalize_email(email)
    if not email:
        return
    has_purchases = db.session.query(ResourcePurchase.id).filter(
        func.lower(ResourcePurchase.customer_email) == email, ResourcePurchase.status == "active",
        ResourcePurchase.checkout_mode == "guest", ResourcePurchase.user_id.is_(None)).first() is not None
    if not has_purchases:
        return
    recent = PurchaseAccessToken.query.filter(PurchaseAccessToken.purpose == "recovery",
                                              PurchaseAccessToken.email == email,
                                              PurchaseAccessToken.created_at > _now() - RECOVERY_COOLDOWN).first()
    if recent is not None:
        return
    raw = _issue_access_token(purpose="recovery", email=email)
    db.session.commit()
    settings = get_checkout_settings()
    body = "\n".join([
        "Hello,",
        "",
        "Someone (hopefully you) asked to access purchases made with this email address on Women Shaping Futures.",
        "",
        "Open your purchases:",
        _frontend(f"/purchases/access#{raw}"),
        "",
        f"This link works for {settings['recoveryLinkMinutes']} minutes. If you didn't ask for it, you can ignore "
        "this email.",
        "",
        _support_line(settings),
    ])
    send_email(email, "Access your Women Shaping Futures purchases", body)
    log_action(None, "purchase.recovery_link_sent", "PurchaseAccessToken", None)


# --- claiming into an account -------------------------------------------------------------------

EMAIL_MISMATCH_MESSAGE = ("This purchase can only be added to an account that uses the same email address it was "
                          "bought with. If your email address has changed, please contact us and we'll help.")


def claim_purchases(user, raw):
    """Attach the guest purchases this emailed token opens to `user`.
    Requires ALL of: a valid emailed token (proof of the purchase inbox), a
    signed-in account, a verified account email, and that verified email
    being the purchase email (same normalization). An email match alone
    never links anything. Each purchase is locked; a purchase already
    claimed is never moved; an account that already owns the same item
    keeps its own purchase (the database's one-active-purchase index is the
    final guard against concurrent claims). Claimed purchases' emailed links
    are revoked. Returns {claimed: [...], alreadyOwned: [...]}."""
    if user.email_verified_at is None:
        raise ApiError("Please verify your account's email address before adding purchases to it.", 403,
                       code="email_not_verified")
    token, purchases = purchases_for_token(raw)
    account_email = normalize_email(user.email)
    bound_email = token.email if token.purpose == "recovery" else (
        normalize_email(purchases[0].customer_email) if purchases else None)
    if purchases and bound_email != account_email:
        log_action(user, "purchase.claim_email_mismatch", "PurchaseAccessToken", token.id)
        raise ApiError(EMAIL_MISMATCH_MESSAGE, 403, code="email_mismatch")
    claimed, already_owned = [], []
    for purchase in purchases:
        try:
            with db.session.begin_nested():
                locked = (ResourcePurchase.query.with_for_update().populate_existing()
                          .filter_by(id=purchase.id).one())
                if locked.user_id is not None or locked.claimed_at is not None or locked.status != "active":
                    continue
                if normalize_email(locked.customer_email) != account_email:
                    continue
                owns = ResourcePurchase.query.filter(
                    ResourcePurchase.user_id == user.id, ResourcePurchase.status == "active",
                    ResourcePurchase.id != locked.id,
                    *_same_item(locked)).first()
                if owns is not None:
                    already_owned.append(locked.order_number)
                    continue
                locked.user_id = user.id
                locked.claimed_at = _now()
                db.session.flush()  # the partial unique index decides concurrent claims here
                PurchaseAccessToken.query.filter(PurchaseAccessToken.purchase_id == locked.id,
                                                 PurchaseAccessToken.revoked_at.is_(None)).update(
                    {"revoked_at": _now()}, synchronize_session=False)
            claimed.append(locked.order_number)
            log_action(user, "purchase.claimed", "ResourcePurchase", locked.id,
                       changes={"orderNumber": locked.order_number})
        except IntegrityError:
            # Another claim for the same item into this account won the race.
            already_owned.append(purchase.order_number)
    db.session.commit()
    if claimed:
        from app.services.purchase_entitlements import after_claim

        after_claim(user, claimed)
    return {"claimed": claimed, "alreadyOwned": already_owned}


def _same_item(purchase):
    if getattr(purchase, "course_bundle_id", None):
        return (ResourcePurchase.course_bundle_id == purchase.course_bundle_id,)
    if getattr(purchase, "learning_program_id", None):
        return (ResourcePurchase.learning_program_id == purchase.learning_program_id,)
    return (ResourcePurchase.resource_id == purchase.resource_id,)


# --- refunds / revocation -----------------------------------------------------------------------

def revoke_purchase(purchase, *, status, reason, actor):
    """Records a refund (confirmed outside WSF, e.g. in the Paystack
    dashboard) or a revocation. Keeps the purchase and payment rows for
    accounting; stops new downloads and invalidates every unused link.
    Idempotent: repeating it changes nothing. Files already downloaded
    cannot be retrieved from the customer's device."""
    if status not in ("refunded", "revoked"):
        raise ApiError("Status must be 'refunded' or 'revoked'.", 422, code="validation_error")
    locked = ResourcePurchase.query.with_for_update().populate_existing().filter_by(id=purchase.id).one()
    if locked.status != "active":
        db.session.commit()
        return locked, False
    locked.status = status
    locked.revoked_at = _now()
    locked.revocation_reason = (reason or "").strip()[:300] or None
    PurchaseAccessToken.query.filter(PurchaseAccessToken.purchase_id == locked.id,
                                     PurchaseAccessToken.revoked_at.is_(None)).update(
        {"revoked_at": _now()}, synchronize_session=False)
    tokens = ResourceDownloadToken.query.filter(ResourceDownloadToken.purchase_id == locked.id)
    if locked.user_id is not None and locked.resource_id is not None:
        tokens = ResourceDownloadToken.query.filter(
            (ResourceDownloadToken.purchase_id == locked.id)
            | ((ResourceDownloadToken.user_id == locked.user_id)
               & (ResourceDownloadToken.resource_id == locked.resource_id)))
    tokens.delete(synchronize_session=False)
    if status == "refunded":
        # Batch D5: a discounted sale's redemption is marked refunded; the
        # use only returns if the code's approved policy says so.
        from app.services.discounts import refund_for_purchase

        refund_for_purchase(locked)
        # Batch D6a: the affiliate commission follows the refund.
        from app.services.affiliates import on_purchase_refunded

        on_purchase_refunded(locked, "refund:full", actor=actor)
    db.session.commit()
    log_action(actor, f"purchase.{status}", "ResourcePurchase", locked.id,
               changes={"orderNumber": locked.order_number, "reason": locked.revocation_reason})
    return locked, True
