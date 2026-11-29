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
    settings = get_checkout_settings()
    resource = purchase.resource
    greeting = f"Hello {purchase.customer_name}," if purchase.customer_name else "Hello,"
    lines = [greeting, ""]
    if settings["emailIntro"]:
        lines += [settings["emailIntro"], ""]
    lines += [
        "Thank you for your purchase from Women Shaping Futures. Your payment has been confirmed.",
        "",
        f"Order number: {purchase.order_number}",
        f"Product: {resource.name}",
    ]
    amount = _amount(purchase)
    if amount:
        lines.append(f"Amount paid: {amount}")
    lines += [
        "",
        "Access your purchase (this link is personal — please don't share it):",
        _frontend(f"/purchases/access/{raw_token}"),
        "",
        f"This link works for {settings['accessLinkDays']} days. Your purchase doesn't expire: you can always get a "
        f"new link at {_frontend('/recover-purchases')} using this email address.",
        "",
        "Already have a Women Shaping Futures account with this email? Sign in, open the link above and choose "
        "\"Add to my account\" to keep your purchases together.",
        "",
        _support_line(settings),
    ]
    return f"Your Women Shaping Futures order {purchase.order_number}", "\n".join(lines)


def send_purchase_confirmation(purchase_id):
    """Sends the confirmation email for a guest purchase exactly once, however
    many times it is called (webhook + browser poll + retries race here).
    The send is claimed with one conditional UPDATE; a delivery failure is
    recorded ("failed") and never affects the purchase itself."""
    claimed = db.session.execute(text(
        "UPDATE resource_purchases SET confirmation_email_status = 'pending' "
        "WHERE id = :id AND confirmation_email_status IS NULL AND checkout_mode = 'guest' RETURNING id"),
        {"id": purchase_id}).first()
    db.session.commit()
    if claimed is None:
        return None
    return _deliver_confirmation(db.session.get(ResourcePurchase, purchase_id), actor=None)


def _deliver_confirmation(purchase, actor):
    raw = _issue_access_token(purpose="access", purchase=purchase)
    db.session.commit()
    subject, body = _confirmation_email(purchase, raw)
    try:
        sent = send_email(purchase.customer_email, subject, body)
    except Exception:  # pragma: no cover - send_email itself never raises
        sent = False
    purchase.confirmation_email_status = "sent" if sent else "failed"
    if sent:
        purchase.confirmation_email_sent_at = _now()
    db.session.commit()
    log_action(actor, "purchase.confirmation_email_" + ("sent" if sent else "failed"), "ResourcePurchase",
               purchase.id, changes={"orderNumber": purchase.order_number})
    return purchase.confirmation_email_status


def resend_purchase_access(purchase, actor):
    """Staff: email a fresh access link to the purchase address."""
    if purchase.checkout_mode != "guest" or not purchase.customer_email:
        raise ApiError("Only guest purchases have emailed access links.", 422, code="not_guest_purchase")
    if purchase.status != "active":
        raise ApiError("This purchase is no longer active.", 409, code="purchase_inactive")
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
    query = ResourcePurchase.query.filter(ResourcePurchase.status == "active",
                                          ResourcePurchase.checkout_mode == "guest")
    if token.purpose == "access":
        purchases = query.filter(ResourcePurchase.id == token.purchase_id).all()
    else:
        purchases = (query.filter(func.lower(ResourcePurchase.customer_email) == token.email,
                                  ResourcePurchase.user_id.is_(None))
                     .order_by(ResourcePurchase.purchased_at.desc()).all())
    return token, purchases


def purchase_summary(purchase):
    resource = purchase.resource
    payment = _payment_of(purchase)
    cover = getattr(resource, "cover_media", None)
    return {
        "orderNumber": purchase.order_number,
        "status": purchase.status,
        "purchasedAt": purchase.purchased_at.isoformat() if purchase.purchased_at else None,
        "productName": resource.name,
        "productSlug": resource.slug,
        "productType": resource.type,
        "fileFormat": resource.file_format,
        "coverUrl": getattr(cover, "public_url", None),
        "amount": payment.amount_subunits if payment else None,
        "currency": payment.currency if payment else None,
        "amountLabel": _amount(purchase),
        "claimed": purchase.user_id is not None,
    }


def issue_purchase_download(purchase):
    """Short-lived download authorization for an active purchase."""
    from app.services.resource_downloads import issue_download_token

    if purchase.status != "active":
        raise ApiError("This purchase is no longer active.", 409, code="purchase_inactive")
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
        _frontend(f"/purchases/access/{raw}"),
        "",
        f"This link works for {settings['recoveryLinkMinutes']} minutes. If you didn't ask for it, you can ignore "
        "this email.",
        "",
        _support_line(settings),
    ])
    send_email(email, "Access your Women Shaping Futures purchases", body)
    log_action(None, "purchase.recovery_link_sent", "PurchaseAccessToken", None)


# --- claiming into an account -------------------------------------------------------------------

def claim_purchases(user, raw):
    """Attach the guest purchases this emailed token opens to `user`.
    Requires a verified account email. Atomic per purchase (row lock); a
    purchase already claimed (by anyone) is never moved; an account that
    already owns the same resource keeps its own purchase and the guest one
    stays available by email. Returns {claimed: [...], alreadyOwned: [...]}."""
    if user.email_verified_at is None:
        raise ApiError("Please verify your account's email address before adding purchases to it.", 403,
                       code="email_not_verified")
    _token, purchases = purchases_for_token(raw)
    claimed, already_owned = [], []
    for purchase in purchases:
        locked = (ResourcePurchase.query.with_for_update().populate_existing()
                  .filter_by(id=purchase.id).one())
        if locked.user_id is not None or locked.status != "active":
            continue
        owns = ResourcePurchase.query.filter_by(user_id=user.id, resource_id=locked.resource_id,
                                                status="active").first()
        if owns is not None:
            already_owned.append(locked.order_number)
            continue
        locked.user_id = user.id
        locked.claimed_at = _now()
        db.session.flush()
        claimed.append(locked.order_number)
        log_action(user, "purchase.claimed", "ResourcePurchase", locked.id,
                   changes={"orderNumber": locked.order_number})
    db.session.commit()
    return {"claimed": claimed, "alreadyOwned": already_owned}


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
    if locked.user_id is not None:
        tokens = ResourceDownloadToken.query.filter(
            (ResourceDownloadToken.purchase_id == locked.id)
            | ((ResourceDownloadToken.user_id == locked.user_id)
               & (ResourceDownloadToken.resource_id == locked.resource_id)))
    tokens.delete(synchronize_session=False)
    db.session.commit()
    log_action(actor, f"purchase.{status}", "ResourcePurchase", locked.id,
               changes={"orderNumber": locked.order_number, "reason": locked.revocation_reason})
    return locked, True
