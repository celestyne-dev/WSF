import re

from marshmallow import fields, validate, validates_schema, ValidationError

from app.services.pricing import prices_field
from app.extensions import ma
from app.models.resource import (
    ACCESS_TYPES,
    CIRCLE_ACCESS_LEVELS,
    ESTIMATED_TIME_UNITS,
    FILE_FORMATS,
    Resource,
    ResourceImage,
    ResourceLead,
    RESOURCE_STATUSES,
    RESOURCE_TYPES,
)
from app.schemas.media import MediaSchema
from app.schemas.people import AuthorSchema, OrganizationSchema
from app.schemas.taxonomy import TagSchema, TopicSchema
from app.services.resource_downloads import is_safe_protected_path
from app.utils.urls import is_safe_http_url, is_safe_resource_target


def _validate_external_url(value):
    if value and not is_safe_http_url(value):
        raise ValidationError("Must be a valid http(s) URL.")


def _validate_file_url(value):
    if value and not is_safe_resource_target(value):
        raise ValidationError("Must be a valid http(s) URL or an internal /media/ path.")


def _validate_protected_file_path(value):
    if value and not is_safe_protected_path(value):
        raise ValidationError("Must be a bare relative filename/path with no '..' or leading '/'.")


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def _validate_protected_original_filename(value):
    # Display/Content-Disposition metadata only — this never resolves to
    # a filesystem path (see protected_original_filename below), so this
    # checks shape only, not containment like _validate_protected_file_path.
    if value is None:
        return
    if not value.strip():
        raise ValidationError("Must not be blank.")
    if "/" in value or "\\" in value:
        raise ValidationError("Must be a filename only, not a path.")
    if _CONTROL_CHARS_RE.search(value):
        raise ValidationError("Must not contain control characters.")


class ResourceImageSchema(ma.SQLAlchemyAutoSchema):
    media = fields.Nested(MediaSchema, dump_only=True)

    class Meta:
        model = ResourceImage
        load_instance = False
        exclude = ("resource_id",)


class ResourceSchema(ma.SQLAlchemyAutoSchema):
    cover_media = fields.Nested(MediaSchema, dump_only=True)
    images = fields.Nested(ResourceImageSchema, many=True, dump_only=True)
    topics = fields.Nested(TopicSchema, many=True, dump_only=True, exclude=("article_count",))
    tags = fields.Nested(TagSchema, many=True, dump_only=True)
    # marshmallow-sqlalchemy's auto schema omits FK columns that back a
    # declared relationship — declared explicitly so the CMS editor can
    # always resolve/pre-select the linked Author/Sponsor.
    author_id = fields.Integer(dump_only=True)
    author = fields.Nested(AuthorSchema, dump_only=True, exclude=("article_count",))
    sponsor_id = fields.Integer(dump_only=True)
    sponsor = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    is_free = fields.Method("get_is_free")
    requires_email = fields.Method("get_requires_email")
    requires_account = fields.Method("get_requires_account")
    requires_circle = fields.Method("get_requires_circle")
    # Overrides the auto-serialized stored column (see get_is_downloadable)
    # so a pre-existing premium row's stale stored False doesn't leak into
    # the admin CMS; same field name/key, so no CMS consumer is affected.
    is_downloadable = fields.Method("get_is_downloadable")
    # The existing Product.resource_id hook — surfaced read-only so an
    # editor can see (not create) a Shop listing that already wraps this
    # Resource, without duplicating any product/payment logic here.
    linked_product = fields.Method("get_linked_product")

    class Meta:
        model = Resource
        load_instance = False

    def get_is_free(self, obj):
        return obj.access_type != "premium" and not obj.is_premium

    def get_requires_email(self, obj):
        return obj.access_type == "email_gate"

    def get_requires_account(self, obj):
        # Any valid authenticated WSF account is enough for member_only;
        # circle_only and premium also strictly require one (circle_only
        # plus active Circle entitlement — see get_requires_circle; premium
        # plus a one-time purchase — see has_resource_purchase), so both
        # are "account required" too, just not account-SUFFICIENT.
        return obj.access_type in ("member_only", "circle_only", "premium")

    def get_requires_circle(self, obj):
        return obj.access_type == "circle_only"

    def get_is_downloadable(self, obj):
        # Mirrors the public payload's computed isDownloadable (see
        # build_public_resource_payload in app/api/v1/resources.py):
        # derived from access_type rather than the stored legacy
        # is_downloadable column, which can be stale False on a premium
        # row created before purchase-gated downloads existed.
        return obj.access_type in ("direct_download", "email_gate", "member_only", "circle_only", "premium")

    def get_linked_product(self, obj):
        from app.models.commerce import Product

        product = Product.query.filter_by(resource_id=obj.id).first()
        if product is None:
            return None
        return {"id": product.id, "slug": product.slug, "name": product.name, "status": product.status}


class ResourceInputSchema(ma.Schema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=200))
    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    subtitle = fields.String(required=False, allow_none=True, validate=validate.Length(max=300))
    short_description = fields.String(required=False, allow_none=True, data_key="shortDescription")
    # Ordered content-block list — same shape/sanitizer as Job/Product
    # description. The editor structures "What's included"/"Who it's
    # for"/"Key benefits" themselves rather than the app hard-coding them.
    description = fields.List(fields.Dict(), required=False, load_default=list)
    cover_media_id = fields.Integer(required=False, allow_none=True, data_key="coverMediaId")
    gallery_media_ids = fields.List(fields.Integer(), required=False, load_default=list, data_key="galleryMediaIds")
    type = fields.String(required=False, allow_none=True, validate=validate.OneOf(RESOURCE_TYPES))
    topic_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="topicSlugs")
    tag_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="tagSlugs")
    author_slug = fields.String(required=False, allow_none=True, data_key="authorSlug")
    author_name = fields.String(required=False, allow_none=True, data_key="authorName")

    price = fields.Integer(required=False, load_default=0, validate=validate.Range(min=0))
    # WSF currently transacts in KES (Paystack USD is pending business/
    # merchant setup) — this is only the fallback for a payload that omits
    # currency entirely; an editor can still supply any ISO-4217 code
    # explicitly (see validate below), and this never touches existing rows.
    currency = fields.String(required=False, load_default="KES", validate=validate.Length(equal=3))
    # Checkout Phase 1: multi-currency price options (minor units) for a
    # premium Resource. When present they REPLACE the price rows; when
    # absent, the legacy price/currency above is converted explicitly.
    prices = prices_field()

    access_type = fields.String(required=False, load_default="direct_download", data_key="accessType", validate=validate.OneOf(ACCESS_TYPES))
    # Guest checkout: "account" | "guest". Omitted -> new premium resources
    # default to guest, existing resources keep their mode (see
    # app/services/guest_checkout.py).
    checkout_mode = fields.String(required=False, data_key="checkoutMode", validate=validate.OneOf(("account", "guest")))
    # Meaningful only when access_type == "circle_only" — the caller
    # (_apply_fields in app/api/v1/resources.py) normalizes this back to
    # "all_members" for every other access_type, so a value loaded here
    # for a non-circle_only save never survives into the saved row.
    circle_access_level = fields.String(
        required=False,
        load_default="all_members",
        data_key="circleAccessLevel",
        validate=validate.OneOf(CIRCLE_ACCESS_LEVELS),
    )
    file_url = fields.String(required=False, allow_none=True, data_key="fileUrl", validate=_validate_file_url)
    external_url = fields.String(required=False, allow_none=True, data_key="externalUrl", validate=_validate_external_url)
    # A WSF-hosted private resource file — usable by direct_download,
    # email_gate, member_only, circle_only, and premium (mandatory for
    # the latter two); see app/models/resource.py's
    # Resource.protected_file_path and app/services/resource_downloads.py.
    protected_file_path = fields.String(
        required=False, allow_none=True, data_key="protectedFilePath", validate=_validate_protected_file_path
    )
    # Display/download metadata only (see app/models/resource.py's column
    # docstring) — never consulted for any path-safety/containment
    # decision, so validation below checks shape only (filename, not a
    # path), not containment like _validate_protected_file_path.
    protected_original_filename = fields.String(
        required=False,
        allow_none=True,
        data_key="protectedOriginalFilename",
        validate=[validate.Length(max=255), _validate_protected_original_filename],
    )
    file_format = fields.String(required=False, allow_none=True, data_key="fileFormat", validate=validate.OneOf(FILE_FORMATS))
    # Optional "how long to use/complete" (NOT media duration) — see
    # app/models/resource.py's ESTIMATED_TIME_UNITS; checked together in
    # validate_estimated_time below.
    estimated_time_value = fields.Integer(required=False, allow_none=True, load_default=None, data_key="estimatedTimeValue", validate=validate.Range(min=1, max=10000))
    estimated_time_max_value = fields.Integer(required=False, allow_none=True, load_default=None, data_key="estimatedTimeMaxValue", validate=validate.Range(min=1, max=10000))
    estimated_time_unit = fields.String(required=False, allow_none=True, load_default=None, data_key="estimatedTimeUnit", validate=validate.OneOf(ESTIMATED_TIME_UNITS))
    file_size = fields.Integer(required=False, allow_none=True, data_key="fileSize", validate=validate.Range(min=0))
    page_count = fields.Integer(required=False, allow_none=True, data_key="pageCount", validate=validate.Range(min=0))

    sponsor_slug = fields.String(required=False, allow_none=True, data_key="sponsorSlug")
    sponsored = fields.Boolean(required=False, load_default=False)

    featured = fields.Boolean(required=False, load_default=False)
    status = fields.String(required=False, load_default="draft", validate=validate.OneOf(RESOURCE_STATUSES))
    published_date = fields.Date(required=False, allow_none=True, data_key="publishedDate")
    seo = fields.Dict(required=False, allow_none=True)

    # File/external-URL requirements are enforced only at publish time (see
    # _validate_publish in app/api/v1/resources.py) — a draft is allowed to
    # be saved incomplete, same as every other content type's draft state.

    @validates_schema
    def validate_estimated_time(self, data, **kwargs):
        validate_estimated_time_fields(
            data.get("estimated_time_value"), data.get("estimated_time_max_value"), data.get("estimated_time_unit")
        )


def validate_estimated_time_fields(value, max_value, unit):
    """Mirrors ck_resources_estimated_time with editor-friendly messages:
    nothing set = no estimate; "self_paced" takes no number; every other
    unit needs a value, and an optional upper bound above it (a range)."""
    if unit is None:
        if value is not None or max_value is not None:
            raise ValidationError("Choose a unit for the estimated time.", field_name="estimatedTimeUnit")
        return
    if unit == "self_paced":
        if value is not None or max_value is not None:
            raise ValidationError("Self-paced doesn't take a number — leave the time empty.", field_name="estimatedTimeValue")
        return
    if value is None:
        raise ValidationError("Enter how long it takes, or clear the unit.", field_name="estimatedTimeValue")
    if max_value is not None and max_value <= value:
        raise ValidationError("The upper end of a range must be larger than its start.", field_name="estimatedTimeMaxValue")


class ResourceLeadSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = ResourceLead
        load_instance = False
        exclude = ("resource_id",)


class ResourceLeadInputSchema(ma.Schema):
    email = fields.Email(required=True)
    first_name = fields.String(required=False, allow_none=True, data_key="firstName")
    country_code = fields.String(required=False, allow_none=True, data_key="countryCode")
    newsletter_consent = fields.Boolean(required=False, load_default=False, data_key="newsletterConsent")
    acquisition = fields.Dict(required=False, allow_none=True)
