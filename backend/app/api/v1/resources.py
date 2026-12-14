"""Resources — public catalog, the one access-grant endpoint, and staff
CRUD. See app/models/resource.py (Resource.ACCESS_TYPES/
is_publicly_visible) and app/services/resource_access.py (the one place
access_type rules — including WSF Circle, via app/services/circle.py's
has_circle_access — are actually evaluated).

SECURITY: an anonymous/ordinary public caller must never receive
file_url/external_url directly from the list/detail endpoints — only
build_public_resource_payload() below is ever returned to such a caller,
and only POST /resources/{slug}/access, after check_resource_access()
succeeds, ever hands back a real target URL. Staff holding
resources.manage still receive the full ResourceSchema dump they need to
edit the resource.
"""
import os
from datetime import date

from flask import Blueprint, current_app, request, send_file
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_restful import Api, Resource
from sqlalchemy import or_

from app.auth.decorators import active_user_required
from app.extensions import db, limiter
from app.models.commerce import Product
from app.models.media import Media
from app.models.people import Author, Organization
from app.models.resource import (
    PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES,
    Resource as ResourceModel,
    ResourceImage,
    ResourceLead,
    ResourcePayment,
    ResourcePrice,
    ResourcePurchase,
)
from app.models.taxonomy import Tag, Topic
from app.schemas.media import MediaSchema
from app.schemas.people import AuthorSchema, OrganizationSchema
from app.schemas.resource import ResourceInputSchema, ResourceLeadInputSchema, ResourceSchema
from app.schemas.taxonomy import TagSchema, TopicSchema
from app.services.edit_conflicts import check_version, pop_expected_version
from app.services.content_blocks import sanitize_editor_blocks
from app.services.entity_redirects import create_entity_redirect_for_slug_change
from app.services.indexnow import capture_public_urls, notify_public_change
from app.services.engagement_settings import NEWSLETTER_CHECKBOX_CONSENT_VERSION
from app.services.newsletter import request_subscription_safely
from app.services.public_visibility import is_public_author, is_public_taxonomy, public_author_dump, public_organization_preview
from app.services.career_hub import CIRCLE_INCLUSION_LABELS, resource_estimated_time, resource_format, viewer_membership_label
from app.services.circle import circle_tier, has_lifetime_circle_access
from app.services.resource_access import (
    check_resource_access,
    get_viewer_access_source,
    resource_circle_inclusion,
    viewer_can_access,
)
from app.services.resource_downloads import (
    is_safe_protected_path,
    issue_download_token,
    protected_file_exists,
    resolve_download_target,
    resolve_real_protected_path,
    save_protected_upload,
)
from app.services.resource_payments import get_resource_payment_status, start_resource_checkout
from app.services.payment_providers import TRANSACTION_RESOURCE_PURCHASE
from app.services.pricing import (
    admin_prices_payload,
    apply_legacy_price,
    apply_prices,
    enabled_prices,
    legacy_public_price_fields,
    public_pricing_payload,
)
from app.services.slugs import generate_unique_slug, validate_explicit_slug
from app.utils.slugs import slugify
from app.utils.filtering import apply_equality_filters, apply_search
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response
from app.utils.urls import is_safe_http_url, is_safe_resource_target

resources_bp = Blueprint("resources", __name__)
api = Api(resources_bp)

resource_schema = ResourceSchema()


def _require_active_user():
    verify_jwt_in_request()
    if not current_user or not current_user.is_active:
        raise ApiError("Account is inactive or no longer exists.", 403, code="forbidden")
    return current_user


def _current_user_or_none():
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    if not current_user or not current_user.is_active:
        return None
    return current_user


def _require_manage():
    user = _require_active_user()
    if not user.has_permission("resources.manage"):
        raise ApiError("You do not have permission to manage resources.", 403, code="forbidden")
    return user


def _viewer_for_access_check():
    """Distinct from _current_user_or_none(): this one does NOT collapse
    an authenticated-but-inactive account into anonymous — it must reach
    check_resource_access() as itself so that function can tell "no
    account at all" (401 account_required) apart from "a real account
    that's inactive" (403 forbidden), per spec. Same unfiltered pattern
    as app/api/v1/circle.py's _current_user_or_none().
    """
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    return current_user if current_user else None


def _can_edit_or_none():
    try:
        return _require_manage()
    except Exception:
        return None


def _resolve_topics(topic_slugs):
    if not topic_slugs:
        return []
    found = {t.slug: t for t in Topic.query.filter(Topic.slug.in_(topic_slugs)).all()}
    missing = [slug for slug in topic_slugs if slug not in found]
    if missing:
        raise ApiError(f'Topic "{missing[0]}" not found.', 404, code="not_found")
    return [found[slug] for slug in topic_slugs]


def _resolve_tags(raw_tag_slugs):
    # Tags are freeform — same get-or-create-by-slug behavior as Article
    # tags — rather than a hard 404 for a tag an editor is typing for the
    # first time.
    tags = []
    for raw in raw_tag_slugs or []:
        slug = slugify(raw)
        tag = Tag.query.filter_by(slug=slug).first()
        if tag is None:
            tag = Tag(slug=slug, name=raw.replace("-", " ").replace("_", " ").title())
            db.session.add(tag)
        tags.append(tag)
    return tags


def _resolve_author(author_slug):
    if not author_slug:
        return None
    author = Author.query.filter_by(slug=author_slug).first()
    if author is None:
        raise ApiError(f'Author "{author_slug}" not found.', 404, code="not_found")
    return author


def _resolve_sponsor(sponsor_slug):
    if not sponsor_slug:
        return None
    sponsor = Organization.query.filter_by(slug=sponsor_slug).first()
    if sponsor is None:
        raise ApiError(f'Organization "{sponsor_slug}" not found.', 404, code="not_found")
    return sponsor


def _resolve_gallery(media_ids):
    if not media_ids:
        return []
    found = {m.id: m for m in Media.query.filter(Media.id.in_(media_ids)).all()}
    missing = [mid for mid in media_ids if mid not in found]
    if missing:
        raise ApiError(f"Media #{missing[0]} not found.", 404, code="not_found")
    return [ResourceImage(media_id=mid, position=i) for i, mid in enumerate(media_ids)]


def _validate_publish(resource):
    """A published (or scheduled) resource needs a real description and a
    real way to actually get it — same "don't let an empty shell go live"
    guard already applied to Job/Event/Product. Every access type whose
    target the /access endpoint would need to resolve must have one
    configured before it can go live — including circle_only and
    premium, so neither a Circle member nor someone who's purchased the
    resource can ever reach a published resource with nothing behind it.

    direct_download/email_gate/member_only accept any of
    protected_file_path, file_url, or external_url — an uploaded WSF-
    hosted file is the normal path going forward, but a Resource created
    before it existed (or one an editor still prefers to host elsewhere)
    keeps working unchanged. If `protected_file_path` IS set, though, it
    must resolve to a real file (see protected_file_exists()) — a typo'd
    filename, or one for a file staff haven't uploaded yet, is rejected
    outright rather than silently falling back to file_url/external_url
    even when one happens to also be present; an editor who explicitly
    configured an uploaded file almost certainly intends to serve that
    file, not a stale legacy URL left over from before.

    circle_only and premium deliberately do NOT accept `file_url` OR
    `external_url` at all (Module 10, part A; hardened in Module 10.1;
    premium joined this rule once purchase entitlement existed — see
    PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES) — either field points to a
    permanent, publicly reachable location (WSF's own MEDIA_ROOT tree,
    or a third-party host like Drive/S3/Dropbox) that, once handed out
    by /access, can be copied and reused forever outside any entitlement
    check. That defeats the entire point of a protected download, so a
    circle_only/premium resource's ONLY valid target is
    `protected_file_path`, served exclusively through the short-lived
    token in ResourceDownloadResource below — and, same as the other
    access types above, it must resolve to a real, existing regular file
    inside PROTECTED_MEDIA_ROOT.

    Draft/review resources are unaffected: this whole function only runs
    for status in (published, scheduled).
    """
    if resource.status not in ("published", "scheduled"):
        return
    if not resource.description or not any(
        (block.get("text") or block.get("items")) for block in resource.description if isinstance(block, dict)
    ):
        raise ApiError("A published resource needs a description.", 422, code="validation_error")

    if resource.access_type == "external_link":
        if not resource.external_url:
            raise ApiError("A published external-link resource needs an external URL.", 422, code="validation_error")
        return

    if resource.access_type == "circle_only":
        if not resource.protected_file_path:
            raise ApiError(
                "A published WSF Circle resource needs a protected file.",
                422,
                code="validation_error",
            )
        if not protected_file_exists(resource.protected_file_path):
            raise ApiError(
                "This Circle resource's protected file could not be found on the server. "
                "Check the protected file path and confirm the file has been uploaded.",
                422,
                code="validation_error",
            )
        return

    if resource.access_type == "premium":
        # Checkout is now connected (see app/services/resource_payments.py),
        # so a published premium resource needs real commercial facts: a
        # real price (schema/model already enforce a valid 3-letter
        # currency) and its own protected file — never a public file_url/
        # external_url (see this function's docstring on why those are
        # never valid for premium, same as circle_only).
        # Checkout Phase 1: at least one ENABLED price option (amount > 0 is
        # enforced per row by the schema and a DB CHECK).
        if not enabled_prices(resource):
            raise ApiError(
                "A published premium resource needs at least one enabled price greater than zero.",
                422,
                code="validation_error",
            )
        if not resource.protected_file_path:
            raise ApiError(
                "A published premium resource needs a protected file.",
                422,
                code="validation_error",
            )
        if not protected_file_exists(resource.protected_file_path):
            raise ApiError(
                "This premium resource's protected file could not be found on the server. "
                "Check the protected file path and confirm the file has been uploaded.",
                422,
                code="validation_error",
            )
        return

    if resource.access_type in ("direct_download", "email_gate", "member_only"):
        if resource.protected_file_path:
            if not protected_file_exists(resource.protected_file_path):
                raise ApiError(
                    "This resource's uploaded file could not be found on the server. "
                    "Check the uploaded file and confirm it has been uploaded.",
                    422,
                    code="validation_error",
                )
            return
        if not (resource.file_url or resource.external_url):
            raise ApiError("A published resource needs a file URL or external URL.", 422, code="validation_error")
        return


def _guest_checkout_open(resource):
    from app.services.guest_checkout import guest_checkout_available

    return guest_checkout_available(resource)


def _apply_checkout_mode(resource, data, *, is_new, became_premium=False):
    """Server-side rule: guest checkout only for a premium (paid) resource.
    New premium resources — and resources becoming premium — default to
    guest; an existing premium resource keeps its mode unless the editor
    sends one; leaving premium always reverts to account (so a later switch
    to member/circle content can never inherit guest purchasing)."""
    from app.services.guest_checkout import default_checkout_mode, resource_checkout_mode_error

    if "checkout_mode" in data:
        error = resource_checkout_mode_error(resource.access_type, data["checkout_mode"])
        if error:
            raise ApiError(error, 422, code="validation_error", errors={"checkoutMode": [error]})
        resource.checkout_mode = data["checkout_mode"]
    elif is_new or became_premium:
        resource.checkout_mode = default_checkout_mode(resource.access_type)
    if resource.access_type != "premium":
        resource.checkout_mode = "account"


def _apply_fields(resource, data, topics, tags, author, sponsor, gallery_images):
    resource.name = data["name"]
    resource.subtitle = data.get("subtitle")
    resource.short_description = data.get("short_description")
    resource.description = sanitize_editor_blocks(data.get("description", []), "Description")
    # Hardening Batch C (media contract): an omitted coverMediaId or
    # galleryMediaIds keeps what is stored; an explicit null cover or an
    # explicit empty gallery clears it. The Studio sends null on removal.
    if "cover_media_id" in data:
        resource.cover_media_id = data["cover_media_id"]
    if gallery_images is not None:
        resource.images = gallery_images
    resource.type = data.get("type")
    resource.topics = topics
    resource.tags = tags
    resource.author = author
    resource.author_name = data.get("author_name")
    resource.price = data.get("price", 0)
    resource.currency = data.get("currency", "KES")
    previous_access_type = resource.access_type
    resource.access_type = data.get("access_type", "direct_download")
    _apply_checkout_mode(resource, data, is_new=previous_access_type is None,
                         became_premium=previous_access_type != "premium" and resource.access_type == "premium")
    # Checkout Phase 1: `prices` (when sent) replaces the price rows; a
    # legacy price/currency-only payload is converted explicitly into that
    # one currency's row. Only premium Resources are sold, but rows are
    # kept as-is for other access types (never charged — checkout requires
    # premium), so switching back to premium doesn't lose them.
    if "prices" in data:
        apply_prices(resource, data["prices"], ResourcePrice)
    else:
        apply_legacy_price(resource, resource.price, resource.currency, ResourcePrice)
    # Meaningful only for circle_only (see app/models/resource.py's
    # CIRCLE_ACCESS_LEVELS) — normalized back to the default for every
    # other access_type so a value saved while briefly circle_only can
    # never survive a later edit that moves the Resource off that type.
    resource.circle_access_level = (
        data.get("circle_access_level", "all_members") if resource.access_type == "circle_only" else "all_members"
    )
    # is_premium/is_downloadable/is_external are legacy stored booleans kept
    # for existing call sites (Product-resource linkage, old mock parity);
    # derived here from the one field an editor actually sets, so they can
    # never drift out of sync with it. circle_only is deliberately NOT
    # is_premium — WSF Circle membership and a one-off premium resource
    # purchase are separate commercial concepts (see model docstring).
    resource.is_premium = resource.access_type == "premium"
    resource.is_external = resource.access_type == "external_link"
    resource.is_downloadable = resource.access_type in (
        "direct_download",
        "email_gate",
        "member_only",
        "circle_only",
        "premium",
    )
    resource.file_url = data.get("file_url")
    resource.external_url = data.get("external_url")
    resource.protected_file_path = data.get("protected_file_path")
    resource.protected_original_filename = data.get("protected_original_filename")
    resource.file_format = data.get("file_format")
    resource.file_size = data.get("file_size")
    resource.page_count = data.get("page_count")
    resource.estimated_time_value = data.get("estimated_time_value")
    resource.estimated_time_max_value = data.get("estimated_time_max_value")
    resource.estimated_time_unit = data.get("estimated_time_unit")
    resource.sponsor = sponsor
    resource.sponsored = data.get("sponsored", False)
    resource.featured = data.get("featured", False)
    resource.status = data.get("status", "draft")
    resource.seo = data.get("seo")
    if resource.status in ("published", "scheduled") and resource.published_date is None:
        resource.published_date = data.get("published_date") or date.today()
    elif data.get("published_date"):
        resource.published_date = data["published_date"]
    _validate_publish(resource)


def _dump_admin_resource(resource):
    data = resource_schema.dump(resource)
    data["prices"] = admin_prices_payload(resource)
    return data


def _is_referenced(resource):
    """A Resource with a linked Shop Product, or any historical
    ResourcePurchase/ResourcePayment row, can never be hard-deleted —
    see ResourcePurchase/ResourcePayment's own docstrings in
    app/models/resource.py for why commercial purchase history must
    never silently disappear. Archiving (Resource.status) remains the
    correct way to retire paid content.
    """
    if Product.query.filter_by(resource_id=resource.id).first() is not None:
        return True
    if ResourcePurchase.query.filter_by(resource_id=resource.id).first() is not None:
        return True
    return ResourcePayment.query.filter_by(resource_id=resource.id).first() is not None


def _protected_path_still_referenced(path):
    """True if any Resource row still has `path` as its protected_file_path
    — legacy data may have several Resources sharing one manually-typed
    path, so a cleanup must never assume one path belongs to exactly one
    Resource. Called only after the row that stopped referencing `path`
    has itself already been committed, so that row's own (now different,
    or deleted) state never spuriously counts as "still referenced" here.
    """
    from app.models.learning_material import LearningMaterial

    # Learning materials (Phase 4) share PROTECTED_MEDIA_ROOT; never remove a
    # file one of them still uses.
    return (ResourceModel.query.filter_by(protected_file_path=path).first() is not None
            or LearningMaterial.query.filter_by(protected_file_path=path).first() is not None)


def _cleanup_orphaned_protected_file(old_path):
    """Removes `old_path`'s real file from PROTECTED_MEDIA_ROOT only if no
    Resource row references it anymore. Must only ever be called AFTER
    the DB change that stopped referencing it has already committed
    successfully (Module 13B) — never before, and never as part of the
    same transaction: deleting the old file first and then failing to
    save would destroy data a still-valid Resource needed, and deleting
    it only after a confirmed commit means a failed save never touches
    the old file at all. A filesystem failure here is logged and
    swallowed, never surfaced as a save error — the Resource change
    already succeeded and must be reported as such regardless of whether
    this best-effort cleanup lands.
    """
    if not old_path or _protected_path_still_referenced(old_path):
        return
    real_path = resolve_real_protected_path(old_path)
    if real_path is None:
        return
    try:
        os.remove(real_path)
    except OSError:
        current_app.logger.warning("Failed to remove orphaned protected resource file: %s", old_path)


def _build_query(user):
    can_manage = bool(user and user.has_permission("resources.manage"))
    query = ResourceModel.query.order_by(ResourceModel.featured.desc(), ResourceModel.published_date.desc())

    if can_manage and request.args.get("status"):
        query = query.filter(ResourceModel.status == request.args["status"])
    elif not can_manage:
        today = date.today()
        # Mirrors Resource.is_publicly_visible() exactly — a scheduled
        # resource with a NULL published_date is excluded here the same
        # way that method excludes it (NULL <= today evaluates to NULL/
        # false in SQL, same as the explicit `is not None` check there).
        query = query.filter(
            or_(
                ResourceModel.status == "published",
                (ResourceModel.status == "scheduled") & (ResourceModel.published_date <= today),
            )
        )

    query = apply_equality_filters(query, ResourceModel, request.args, ["type", "access_type", "circle_access_level"])
    query = apply_search(query, ResourceModel, request.args, ["name", "subtitle", "short_description"])

    if request.args.get("topic"):
        query = query.filter(ResourceModel.topics.any(slug=request.args["topic"]))
    if request.args.get("author"):
        query = query.filter(ResourceModel.author.has(slug=request.args["author"]))
    if request.args.get("featured") == "true":
        query = query.filter(ResourceModel.featured.is_(True))
    # "Free" must exclude circle_only too — it requires an active, paid
    # WSF Circle membership, so it is not genuinely free to a visitor who
    # doesn't have one. ?access_type=circle_only (via apply_equality_filters
    # above) is the public listing's own, correctly-labeled way to find
    # WSF Circle resources; "Free" here means truly free/public access.
    free = request.args.get("free")
    if free == "true":
        query = query.filter(ResourceModel.access_type.notin_(["premium", "circle_only"]))
    elif free == "false":
        query = query.filter(ResourceModel.access_type == "premium")

    return query


_TIER_UNSET = object()


def _public_pricing(resource):
    if resource.access_type == "premium":
        pricing = public_pricing_payload(resource, TRANSACTION_RESOURCE_PURCHASE)
    else:
        pricing = {"prices": [], "defaultCurrency": None}
    return {**pricing, **legacy_public_price_fields(pricing)}


def build_public_resource_payload(resource, viewer, *, linked_products=None, viewer_tier=_TIER_UNSET):
    """The one public-safe Resource representation — never includes
    file_url/external_url (see module docstring). `viewerCanAccess` is a
    serialization-only hint (app/services/resource_access.py never
    resolves or leaks the target itself); POST /access remains the sole
    authoritative grant.
    """
    return {
        "id": resource.id,
        "slug": resource.slug,
        "name": resource.name,
        "subtitle": resource.subtitle,
        "shortDescription": resource.short_description,
        "description": resource.description or [],
        "coverMedia": MediaSchema().dump(resource.cover_media) if resource.cover_media else None,
        "images": [
            {"id": img.id, "position": img.position, "media": MediaSchema().dump(img.media)}
            for img in resource.images
        ],
        "type": resource.type,
        # Linked Topics/Tags/Author/sponsor previews only when each is itself
        # public (app/services/public_visibility.py); authorName (stored on
        # the Resource) stays as public fallback text.
        "topics": TopicSchema(many=True, exclude=("article_count",)).dump(
            [t for t in resource.topics if is_public_taxonomy(t)]
        ),
        "tags": TagSchema(many=True).dump([t for t in resource.tags if is_public_taxonomy(t)]),
        "author": (
            public_author_dump(AuthorSchema(exclude=("article_count",)).dump(resource.author), resource.author)
            if is_public_author(resource.author)
            else None
        ),
        "authorName": resource.author_name,
        # Checkout Phase 1: `prices` (enabled options with server-formatted
        # text + per-currency checkout availability) is the source of
        # truth for premium Resources; legacy price/currency kept for
        # backward compatibility only.
        # The deprecated whole-unit price/currency keys are derived from
        # that same authoritative option (never the stored legacy columns,
        # which can name a retired or globally disabled currency).
        **_public_pricing(resource),
        "accessType": resource.access_type,
        "isFree": resource.access_type != "premium",
        "isPremium": resource.is_premium,
        # Computed from access_type directly, not the stored is_downloadable
        # column: a premium row created before purchase-gated downloads
        # existed can have a stale stored False, which would otherwise
        # mislead the public payload. Display/UX metadata only — never an
        # authorization mechanism; POST /resources/<slug>/access remains
        # authoritative.
        "isDownloadable": resource.access_type
        in ("direct_download", "email_gate", "member_only", "circle_only", "premium"),
        "isExternal": resource.is_external,
        "requiresEmail": resource.access_type == "email_gate",
        "requiresAccount": resource.access_type in ("member_only", "circle_only")
        or (resource.access_type == "premium" and not _guest_checkout_open(resource)),
        # Guest checkout (premium only): buy with an email address, no account.
        "guestCheckout": _guest_checkout_open(resource),
        "requiresCircle": resource.access_type == "circle_only",
        # "all_members" | "yearly_members" — meaningful only for
        # circle_only (see app/models/resource.py's CIRCLE_ACCESS_LEVELS);
        # display/filter metadata only, never itself an authorization
        # mechanism, same posture as isDownloadable/requiresCircle above.
        "circleAccessLevel": resource.circle_access_level,
        "viewerCanAccess": viewer_can_access(resource, viewer),
        # Premium only — "purchase", "circle", or null; see
        # get_viewer_access_source's own docstring for the precedence
        # rule and exactly what it never leaks (no subscription/plan/
        # payment id or date, ever).
        "viewerAccessSource": get_viewer_access_source(resource, viewer),
        "fileFormat": resource.file_format,
        # WSF Career Hub metadata (display only): user-facing format and the
        # optional "how long to use/complete" estimate.
        "format": resource_format(resource),
        "estimatedTime": resource_estimated_time(resource),
        # Whether an active WSF Circle membership includes this Resource —
        # display only, derived from the same rules check_resource_access
        # enforces (premium: purchase OR Circle; circle_only: Circle, yearly-
        # level when circleAccessLevel == "yearly_members").
        "circleInclusion": _circle_inclusion_payload(resource),
        # Viewer-specific (null for anonymous / non-members): "Included with
        # your Lifetime membership" etc. when the viewer's own tier covers
        # this Resource. Display only; POST /access stays authoritative.
        "viewerMembershipLabel": viewer_membership_label(
            resource_circle_inclusion(resource)["scope"],
            (circle_tier(viewer) if viewer else None) if viewer_tier is _TIER_UNSET else viewer_tier,
            free=resource.access_type in ("direct_download", "member_only", "external_link"),
        ),
        "fileSize": resource.file_size,
        "pageCount": resource.page_count,
        "sponsor": public_organization_preview(resource.sponsor, OrganizationSchema(only=("id", "slug", "name", "logo")).dump),
        "sponsored": resource.sponsored,
        "downloadCount": resource.download_count,
        "featured": resource.featured,
        "status": resource.status,
        "publishedDate": resource.published_date.isoformat() if resource.published_date else None,
        "seo": resource.seo or {},
        "linkedProduct": _linked_product_payload(resource, linked_products),
    }


def _circle_inclusion_payload(resource):
    inclusion = resource_circle_inclusion(resource)
    return {**inclusion, "label": CIRCLE_INCLUSION_LABELS.get(inclusion["scope"])}


def prefetch_linked_products(resources):
    """{resource_id: Product} for many resources in one query (lowest
    product id per resource, matching a single-row lookup's natural order)."""
    ids = [r.id for r in resources]
    if not ids:
        return {}
    found = {}
    for product in Product.query.filter(Product.resource_id.in_(ids)).order_by(Product.id).all():
        found.setdefault(product.resource_id, product)
    return found


def _linked_product_payload(resource, linked_products=None):
    """`linked_products` is an optional {resource_id: Product} map a caller
    building many payloads can prefetch in one query (see
    prefetch_linked_products); without it, one lookup as before."""
    if linked_products is not None:
        product = linked_products.get(resource.id)
    else:
        product = Product.query.filter_by(resource_id=resource.id).first()
    if product is None:
        return None
    return {"id": product.id, "slug": product.slug, "name": product.name, "status": product.status}


class ResourceListResource(Resource):
    def get(self):
        user = _current_user_or_none()
        query = _build_query(user)
        can_manage = bool(user and user.has_permission("resources.manage"))
        result = paginate(query, None)
        if can_manage:
            return success_response([_dump_admin_resource(r) for r in result["items"]], meta=result["meta"])
        # The viewer's Circle tier is resolved once for the whole page.
        tier = circle_tier(user) if user else None
        items = [build_public_resource_payload(r, user, viewer_tier=tier) for r in result["items"]]
        return success_response(items, meta=result["meta"])

    def post(self):
        _require_manage()
        data = ResourceInputSchema().load(request.get_json(silent=True) or {})
        topics = _resolve_topics(data.get("topic_slugs", []))
        tags = _resolve_tags(data.get("tag_slugs", []))
        author = _resolve_author(data.get("author_slug"))
        sponsor = _resolve_sponsor(data.get("sponsor_slug"))
        gallery_images = _resolve_gallery(data.get("gallery_media_ids", []))
        resource = ResourceModel()
        if data.get("slug"):
            resource.slug = validate_explicit_slug(ResourceModel, data["slug"])
        else:
            resource.slug = generate_unique_slug(ResourceModel, data["name"])

        _apply_fields(resource, data, topics, tags, author, sponsor, gallery_images)
        db.session.add(resource)
        db.session.commit()
        notify_public_change({}, resource)
        return success_response(_dump_admin_resource(resource), status=201)


class ResourceDetailResource(Resource):
    def get(self, slug):
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None:
            raise ApiError("Resource not found.", 404, code="not_found")
        editor = _can_edit_or_none()
        if not resource.is_publicly_visible() and not editor:
            raise ApiError("Resource not found.", 404, code="not_found")
        # ?view=public: the public Resource page always gets the public
        # payload (offered prices with checkout availability, guestCheckout,
        # viewer access), even for a signed-in editor — the admin dump (every
        # price row, no availability) is for the CMS editor only.
        if editor and request.args.get("view") != "public":
            return success_response(_dump_admin_resource(resource))
        return success_response(build_public_resource_payload(resource, _current_user_or_none()))

    def put(self, slug):
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None:
            raise ApiError("Resource not found.", 404, code="not_found")
        public_before = capture_public_urls(resource)
        _require_manage()

        old_slug = resource.slug
        was_public = resource.is_publicly_visible()

        payload = request.get_json(silent=True) or {}
        # Batch B checkpoint: refuse to overwrite a newer save (optional token).
        check_version(resource, pop_expected_version(payload), "This resource")
        data = ResourceInputSchema().load(payload)
        topics = _resolve_topics(data.get("topic_slugs", []))
        tags = _resolve_tags(data.get("tag_slugs", []))
        author = _resolve_author(data.get("author_slug"))
        sponsor = _resolve_sponsor(data.get("sponsor_slug"))
        # None = omitted = keep the stored gallery (media contract).
        gallery_images = _resolve_gallery(data["gallery_media_ids"]) if "gallery_media_ids" in data else None

        if data.get("slug") and data["slug"] != resource.slug:
            resource.slug = validate_explicit_slug(ResourceModel, data["slug"], current_id=resource.id)

        # Captured before _apply_fields() mutates the row — if it (or
        # _validate_publish within it) raises, the DB is never touched
        # (Flask-SQLAlchemy's per-request session is torn down unsaved),
        # so the old file must stay untouched too; cleanup below only
        # ever runs after a successful commit.
        old_protected_path = resource.protected_file_path
        _apply_fields(resource, data, topics, tags, author, sponsor, gallery_images)

        # WSF SEO Phase 2B — redirect only when the slug changed and the
        # resource was publicly visible both before and after this save,
        # using the same is_publicly_visible() rule its own public detail
        # route already uses. Placed after _apply_fields() (whose own
        # _validate_publish call may raise) and before commit, so a
        # failed save persists neither the slug change nor the redirect.
        if resource.slug != old_slug and was_public and resource.is_publicly_visible():
            create_entity_redirect_for_slug_change("resource", old_slug, resource.slug)

        db.session.commit()

        if old_protected_path and old_protected_path != resource.protected_file_path:
            _cleanup_orphaned_protected_file(old_protected_path)

        notify_public_change(public_before, resource)
        return success_response(_dump_admin_resource(resource))

    def delete(self, slug):
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None:
            raise ApiError("Resource not found.", 404, code="not_found")
        public_before = capture_public_urls(resource)
        _require_manage()

        if _is_referenced(resource):
            raise ApiError(
                "This resource is referenced by existing commercial records and can't be "
                "deleted. Archive it instead to preserve purchase history.",
                409,
                code="reference_conflict",
            )

        protected_path = resource.protected_file_path
        db.session.delete(resource)
        db.session.commit()

        if protected_path:
            _cleanup_orphaned_protected_file(protected_path)

        notify_public_change(public_before, None)
        return success_response({"deleted": True})


def _resolve_target_url(resource, viewer):
    """The one place a real target is ever computed — only ever called
    after check_resource_access() has already succeeded. Re-validates
    safety at resolution time too (not just at save time), so a row
    saved before this validation existed can never hand back an unsafe
    scheme or a raw filesystem path.

    For every PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES member (direct_
    download/email_gate/member_only/circle_only), a configured
    `protected_file_path` always wins: it never hands back a raw
    filesystem path or a public/external URL (Module 10.1) — it issues a
    short-lived, resource-bound download token (Module 10, part A;
    generalized beyond circle_only) and returns the path to
    ResourceDownloadResource below instead, or raises if the configured
    path doesn't resolve to a real file. This deliberately does NOT fall
    back to file_url/external_url in that case, even if one is also
    present — matching _validate_publish()'s same "don't silently fall
    back to a legacy URL when a broken protected file is explicitly
    configured" rule.

    circle_only and premium have no further fallback at all: file_url/
    external_url are never consulted for either, matching
    _validate_publish()'s rule that neither one's publish validation
    accepts either field. direct_download/email_gate/member_only DO fall
    back to file_url/external_url when no protected_file_path is
    configured at all — the legacy behavior every Resource created
    before this upload flow existed still relies on.
    """
    if resource.access_type == "external_link":
        candidate = resource.external_url
        if not candidate or not is_safe_http_url(candidate):
            raise ApiError("This resource has no file or link configured yet.", 409, code="not_configured")
        return candidate

    if resource.access_type in PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES:
        if resource.protected_file_path:
            if not is_safe_protected_path(resource.protected_file_path) or not protected_file_exists(
                resource.protected_file_path
            ):
                raise ApiError("This resource has no file configured yet.", 409, code="not_configured")
            raw_token = issue_download_token(resource, viewer)
            return f"/api/v1/resources/downloads/{raw_token}"

        if resource.access_type in ("circle_only", "premium"):
            raise ApiError("This resource has no file configured yet.", 409, code="not_configured")

        candidate = resource.file_url or resource.external_url
        if not candidate or not is_safe_resource_target(candidate):
            raise ApiError("This resource has no file or link configured yet.", 409, code="not_configured")
        return candidate

    # Every access_type is either "external_link" or a member of
    # PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES — this branch is unreachable.
    raise ApiError("This resource has no file or link configured yet.", 409, code="not_configured")


class ResourceAccessResource(Resource):
    """The ONE access-grant endpoint — every access_type's real target
    resolves through here, and only here. See
    app/services/resource_access.py's check_resource_access() for the
    actual entitlement rules (member_only/circle_only/premium); nothing
    here re-derives WSF Circle logic.
    """

    def post(self, slug):
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None or not resource.is_publicly_visible():
            raise ApiError("Resource not found.", 404, code="not_found")

        viewer = _viewer_for_access_check()
        # Raises (401/403) and stops here on denial — no target is
        # resolved, no lead is recorded, no download_count increment
        # happens for a denied request of any kind.
        check_resource_access(resource, viewer)

        # email_gate's submitted data is validated BEFORE _resolve_target_url()
        # runs — that call is what actually mints a download token for a
        # resource with an uploaded file (see issue_download_token(), which
        # only adds the row to this request's session rather than
        # committing it independently). Validating first means an invalid/
        # missing email never gets as far as having a token pending in the
        # session at all, rather than relying on the later rollback-on-
        # error to discard an already-minted one.
        lead_data = None
        if resource.access_type == "email_gate":
            body = request.get_json(silent=True) or {}
            if not body.get("email") and viewer is not None and has_lifetime_circle_access(viewer):
                # An active Lifetime member skips the lead form: the lead is
                # recorded from her own account (no marketing consent
                # assumed). Download security below is unchanged.
                body = {"email": viewer.email, "firstName": viewer.first_name, "newsletterConsent": False}
            lead_data = ResourceLeadInputSchema().load(body)

        target_url = _resolve_target_url(resource, viewer)

        lead = None
        if resource.access_type == "email_gate":
            email = lead_data["email"].lower()
            lead = ResourceLead(
                resource_id=resource.id,
                email=email,
                first_name=lead_data.get("first_name"),
                country_code=lead_data.get("country_code"),
                newsletter_consent=lead_data.get("newsletter_consent", False),
                acquisition=lead_data.get("acquisition"),
            )
            db.session.add(lead)

            # Never force a subscription — only upsert into the newsletter
            # list when the visitor explicitly consented. Goes through the
            # one shared newsletter consent function so suppression/
            # resubscribe rules stay consistent with every other signup
            # surface on the site.
            if lead_data.get("newsletter_consent"):
                request_subscription_safely(
                    email,
                    first_name=lead_data.get("first_name"),
                    country_code=lead_data.get("country_code"),
                    placement="resource_download",
                    acquisition=lead_data.get("acquisition"),
                    consent_version=NEWSLETTER_CHECKBOX_CONSENT_VERSION,
                )

        # One commit for the whole grant — the token _resolve_target_url()
        # may have added to the session above, the lead, and the
        # download_count increment all land together, or (on any earlier
        # raise) none of them do.
        resource.download_count = (resource.download_count or 0) + 1
        db.session.commit()

        response = {"url": target_url, "accessType": resource.access_type}
        return success_response(response, status=201 if lead else 200)


class ResourceDownloadResource(Resource):
    """Redeems a short-lived download token issued by
    ResourceAccessResource above and streams the protected file. The
    token alone is the credential — no JWT/session is checked here; the
    resource's current access rule is re-applied to the account the token
    was issued to (or its purchase must still be active) — see
    app/services/resource_downloads.py's resolve_download_token().

    Served by Flask/Gunicorn directly, never by Nginx — see the final
    report's "Flask streaming vs X-Accel-Redirect" comparison for why
    that's the right choice at WSF's current scale.

    Containment against symlink escape (Module 10.1): resolve_download_
    target() resolves the stored protected_file_path against the real,
    symlink-resolved PROTECTED_MEDIA_ROOT and confirms the result both
    stays inside it and is a real, existing regular file — this is
    stricter than send_from_directory()'s own guard, which only blocks
    lexical `..` traversal and would not catch a symlink stored inside
    the root that points somewhere else. The resolved real path is what
    gets streamed, via send_file(), not the raw stored string.
    """

    def get(self, token):
        resource, real_path = resolve_download_target(token)
        # Never the real disk path (a server-generated UUID name) as the
        # user-facing filename unless it's the only thing available — a
        # legacy row saved before this field existed has no
        # protected_original_filename, so NULL falls back to the stored
        # name's own basename (still safe: real_path is already the
        # fully-resolved, containment-checked path, not client input).
        download_name = resource.protected_original_filename or os.path.basename(resource.protected_file_path)
        return send_file(real_path, as_attachment=True, download_name=download_name)


class ResourceProtectedUploadResource(Resource):
    """Uploads a Resource's downloadable file into PROTECTED_MEDIA_ROOT
    (see app/services/resource_downloads.py's save_protected_upload())
    and returns safe metadata only — never a filesystem path, never
    PROTECTED_MEDIA_ROOT's own value. Usable for any access type an
    editor is preparing a WSF-hosted file for — direct_download,
    email_gate, member_only, circle_only, or premium (see
    PROTECTED_FILE_ELIGIBLE_ACCESS_TYPES). Does not require (or create/
    modify) any Resource row: staff attach the returned
    protectedFilePath/protectedOriginalFilename to a Resource via the
    ordinary create/update flow afterwards, the same upload-then-attach
    shape the CMS Media Library already uses for images (see
    app/api/v1/media.py's MediaUploadResource + MediaPicker.jsx on the
    frontend) — just writing into a different, non-public storage root.
    Kept at this same URL (/resources/uploads/protected) for backward
    compatibility — Nginx already gives it its own upload size limit —
    even though "protected" now undersells what it's for.
    """

    def post(self):
        _require_manage()
        metadata = save_protected_upload(request.files.get("file"))
        return success_response(
            {
                "protectedFilePath": metadata["protected_file_path"],
                "protectedOriginalFilename": metadata["protected_original_filename"],
                "fileFormat": metadata["file_format"],
                "fileSize": metadata["file_size"],
            },
            status=201,
        )


class ResourceCheckoutResource(Resource):
    """Stage 1 of the premium-Resource Paystack integration: start a
    hosted checkout for a premium Resource (see app/services/
    resource_payments.py's start_resource_checkout). The request body is
    never read — amount/currency/customer email all come from the
    database and the authenticated session, so there is nothing in the
    body that could influence checkout terms even if a client sent one.
    No frontend calls this yet (Stage 2 adds that) — the endpoint exists
    now so the backend contract can be reviewed ahead of that work.
    """

    @limiter.limit("10 per minute")
    @active_user_required
    def post(self, slug):
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None:
            raise ApiError("Resource not found.", 404, code="not_found")
        # Checkout Phase 1: only `currency` is read from the body — it picks
        # which stored price row is charged; never an amount/email/user.
        body = request.get_json(silent=True)
        currency = body.get("currency") if isinstance(body, dict) and isinstance(body.get("currency"), str) else None
        code = body.get("discountCode") if isinstance(body, dict) and isinstance(body.get("discountCode"), str) else None
        from app.api.v1.checkout import _referral

        result = start_resource_checkout(current_user, resource, currency,
                                         discount_code=(code or "").strip()[:60] or None, referral=_referral(body))
        return success_response(
            {"reference": result["reference"], "authorizationUrl": result["authorization_url"]}, status=201
        )


class ResourcePaymentStatusResource(Resource):
    """Stage 1: owner-only payment status/verification — the function a
    future checkout-callback page will poll (see app/services/
    resource_payments.py's get_resource_payment_status). Never accepts
    or trusts anything from the query string; verification against
    Paystack happens server-side only. Same anti-enumeration policy as
    Circle's equivalent endpoint: a wrong user and a nonexistent
    reference return the same 404.
    """

    @limiter.limit("30 per minute")
    @active_user_required
    def get(self, reference):
        status = get_resource_payment_status(current_user, reference)
        return success_response(
            {
                "reference": status["reference"],
                "status": status["status"],
                "purchaseActivated": status["purchase_activated"],
                "reconciliationRequired": status["reconciliation_required"],
                "reason": status["reason"],
                "resourceSlug": status["resource_slug"],
                "courseSlug": status.get("course_slug"),
                "bundleSlug": status.get("bundle_slug"),
            }
        )


api.add_resource(ResourceListResource, "")
api.add_resource(ResourceDetailResource, "/<string:slug>")
api.add_resource(ResourceAccessResource, "/<string:slug>/access")
api.add_resource(ResourceDownloadResource, "/downloads/<string:token>")
api.add_resource(ResourceProtectedUploadResource, "/uploads/protected")
api.add_resource(ResourceCheckoutResource, "/<string:slug>/checkout")
api.add_resource(ResourcePaymentStatusResource, "/payments/<string:reference>")
