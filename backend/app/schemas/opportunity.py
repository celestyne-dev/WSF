from datetime import date

from marshmallow import fields, validate, validates_schema, ValidationError

from app.extensions import ma
from app.models.geography import REGIONS
from app.models.opportunity import (
    CAREER_LEVELS,
    EMPLOYMENT_TYPES,
    EVENT_ACCESS_TYPES,
    EVENT_FORMATS,
    EVENT_REGISTRATION_MODES,
    EVENT_STATUSES,
    EVENT_TYPES,
    FUNDING_TYPES,
    JOB_ACCESS_TYPES,
    JOB_STATUSES,
    OPPORTUNITY_ACCESS_TYPES,
    OPPORTUNITY_STATUSES,
    OPPORTUNITY_TYPES,
    REMOTE_SCOPES,
    SPONSOR_TIERS,
    WORK_MODES,
    Event,
    EventSpeaker,
    EventSponsor,
    Job,
    Opportunity,
)
from app.schemas.commerce import SponsorSchema
from app.schemas.geography import CountrySchema
from app.schemas.media import MediaSchema
from app.schemas.people import OrganizationSchema, PersonSchema
from app.schemas.taxonomy import TopicSchema
from app.utils.urls import is_safe_http_url


def _validate_application_url(value):
    # Tighter than marshmallow's own validate.URL (which still allows
    # ftp/ftps by default) — an Opportunity application target must be
    # an absolute http(s) URL only (spec section F), reusing the same
    # safety check every other off-site target field in this app relies
    # on (see app/utils/urls.py).
    if value and not is_safe_http_url(value):
        raise ValidationError("Must be a valid http(s) URL.")


class JobSchema(ma.SQLAlchemyAutoSchema):
    logo = fields.Nested(MediaSchema, dump_only=True)
    country = fields.Nested(CountrySchema, dump_only=True)
    # marshmallow-sqlalchemy's auto schema omits FK columns that back a
    # declared relationship — declared explicitly so the CMS editor can
    # always resolve/pre-select the linked Organization.
    organization_id = fields.Integer(dump_only=True)
    organization = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    sponsor_id = fields.Integer(dump_only=True)
    sponsor = fields.Nested(SponsorSchema, dump_only=True, only=("id", "tier", "organization"))
    is_closed = fields.Method("get_is_closed")
    is_scheduled = fields.Method("get_is_scheduled")

    class Meta:
        model = Job
        load_instance = False
        # posted_by_id is an internal workflow field (which staff/employer
        # account created this listing) — never part of any Job payload,
        # public or CMS; scoping for jobs.create_own happens server-side.
        # application_url/application_email/application_instructions are
        # the protected application channel — safe-by-default so EVERY
        # caller of this schema (list, detail, saved items, search, …) is
        # safe by construction rather than relying on call-site discipline.
        # The one place that re-attaches them is
        # app/api/v1/jobs.py's _dump_job_for_editor(), gated behind the
        # real jobs.manage/jobs.create_own authorization check.
        exclude = ("posted_by_id", "application_url", "application_email", "application_instructions")

    def get_is_closed(self, obj):
        """True when the job should present as no longer accepting
        applications — computed at read time rather than via a scheduler.
        """
        if obj.status in ("expired", "archived"):
            return True
        today = date.today()
        if obj.expiry_date and obj.expiry_date < today:
            return True
        if obj.deadline and obj.deadline < today:
            return True
        return False

    def get_is_scheduled(self, obj):
        """True while a scheduled job's publish date is still in the
        future — flips to publicly visible automatically once that date
        arrives, computed at read time rather than via a scheduler.
        """
        return obj.status == "scheduled" and bool(obj.published_date) and obj.published_date > date.today()


class OpportunitySchema(ma.SQLAlchemyAutoSchema):
    logo = fields.Nested(MediaSchema, dump_only=True)
    countries_eligible = fields.Nested(CountrySchema, many=True, dump_only=True)
    topics = fields.Nested(TopicSchema, many=True, dump_only=True, exclude=("article_count",))
    # marshmallow-sqlalchemy's auto schema omits FK columns that back a
    # declared relationship — declared explicitly so the CMS editor can
    # always resolve/pre-select the linked Organization.
    organization_id = fields.Integer(dump_only=True)
    organization = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    is_closed = fields.Method("get_is_closed")

    class Meta:
        model = Opportunity
        load_instance = False
        # application_url/application_instructions are the protected
        # application destination/details for a circle_only Opportunity
        # (see app/services/opportunity_access.py) — excluded from this
        # schema's dump UNCONDITIONALLY, never merely hidden by the
        # frontend, so every caller of OpportunitySchema (public list/
        # detail, Saved Items, search, …) is safe by construction, the
        # same pattern EventSchema uses for virtual_link. app/api/v1/
        # opportunities.py's _dump_opportunity_for_staff() is the one
        # place that re-attaches them, and only after an
        # opportunities.manage check; the public-safe detail builder
        # re-attaches application_url/application_instructions on its
        # own terms (open + public + URL-safe) separately.
        exclude = ("application_url", "application_instructions")

    def get_is_closed(self, obj):
        """True when the opportunity should present as no longer accepting
        applications — computed at read time rather than via a scheduler.
        """
        if obj.status in ("closed", "archived"):
            return True
        today = date.today()
        if obj.expiry_date and obj.expiry_date < today:
            return True
        if obj.deadline and obj.deadline < today:
            return True
        return False


class EventSpeakerSchema(ma.SQLAlchemyAutoSchema):
    person = fields.Nested(PersonSchema, dump_only=True, only=("id", "slug", "name", "title", "photo"))
    headshot = fields.Nested(MediaSchema, dump_only=True)

    class Meta:
        model = EventSpeaker
        load_instance = False
        exclude = ("event_id",)


class EventSponsorSchema(ma.SQLAlchemyAutoSchema):
    organization = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    logo = fields.Nested(MediaSchema, dump_only=True)

    class Meta:
        model = EventSponsor
        load_instance = False
        exclude = ("event_id",)


class EventSchema(ma.SQLAlchemyAutoSchema):
    cover_media = fields.Nested(MediaSchema, dump_only=True)
    country = fields.Nested(CountrySchema, dump_only=True)
    # The stored JSON uses AgendaItemSchema's internal (snake_case) field
    # names (agenda is loaded through EventInputSchema before it's saved,
    # like every other JSON blob in this app) — re-declared here so dumping
    # translates it back through the same data_key mapping into the
    # camelCase shape the frontend actually consumes, the way a plain
    # `fields.Dict()` column never would on its own.
    agenda = fields.List(fields.Nested("AgendaItemSchema"), dump_only=True)
    speakers = fields.Nested(EventSpeakerSchema, many=True, dump_only=True)
    sponsors = fields.Nested(EventSponsorSchema, many=True, dump_only=True)
    # marshmallow-sqlalchemy's auto schema omits FK columns that back a
    # declared relationship — declared explicitly so the CMS editor can
    # always resolve/pre-select the linked Organization.
    organizer_id = fields.Integer(dump_only=True)
    organizer = fields.Nested(OrganizationSchema, dump_only=True, only=("id", "slug", "name", "logo"))
    is_past = fields.Method("get_is_past")
    is_upcoming = fields.Method("get_is_upcoming")
    is_ongoing = fields.Method("get_is_ongoing")
    is_completed = fields.Method("get_is_completed")
    is_cancelled = fields.Method("get_is_cancelled")
    is_postponed = fields.Method("get_is_postponed")
    is_free = fields.Method("get_is_free")

    class Meta:
        model = Event
        load_instance = False
        # virtual_link is a private attendee-access URL (see
        # app/services/event_registrations.py's authorization rules) —
        # excluded from this schema's dump UNCONDITIONALLY, never merely
        # hidden by the frontend, so every caller of EventSchema (public
        # list/detail, Saved Items, search, …) is safe by construction.
        # app/api/v1/events.py's EventDetailResource is the one place
        # that re-attaches it, and only after checking who's asking.
        # recording_url/recording_provider are likewise never in list or
        # card dumps: the recording is served only through the detail
        # payload's access-checked `postEvent` (app/services/event_post_content.py).
        exclude = ("virtual_link", "recording_url", "recording_provider")

    def get_is_past(self, obj):
        """Computed from the event's own date(s), not stored — an event
        never needs to be manually moved between upcoming and past.
        """
        end = obj.end_date or obj.date
        return bool(end) and end < date.today()

    def get_is_upcoming(self, obj):
        return not self.get_is_past(obj) and obj.status not in ("cancelled", "postponed")

    def get_is_ongoing(self, obj):
        """True only for a live, in-progress multi/single-day event — the
        actual current date falls within [date, end_date] — and never for
        a cancelled or postponed one, even if today falls in that range.
        """
        if obj.status in ("cancelled", "postponed") or not obj.date:
            return False
        end = obj.end_date or obj.date
        today = date.today()
        return obj.date <= today <= end

    def get_is_completed(self, obj):
        """The event's dates have fully passed and it actually happened —
        distinct from a cancelled/postponed event, which is also "past"
        its original date but never counts as completed.
        """
        return self.get_is_past(obj) and obj.status not in ("cancelled", "postponed")

    def get_is_cancelled(self, obj):
        return obj.status == "cancelled"

    def get_is_postponed(self, obj):
        return obj.status == "postponed"

    def get_is_free(self, obj):
        return not obj.ticket_price


class JobInputSchema(ma.Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    organization_id = fields.Integer(required=False, allow_none=True, data_key="organizationId")
    # Not required at the schema level — when an Organization is selected
    # the route fills this from its name, so an editor never has to type a
    # duplicate company name. Still a legitimate, DB-required field for
    # jobs posted without a linked Organization (see validate_employer
    # below).
    company_name = fields.String(required=False, allow_none=True, data_key="companyName")
    logo_media_id = fields.Integer(required=False, allow_none=True, data_key="logoMediaId")
    location = fields.String(required=False, allow_none=True)
    city = fields.String(required=False, allow_none=True)
    country_code = fields.String(required=False, allow_none=True, data_key="countryCode")
    street_address = fields.String(required=False, allow_none=True, data_key="streetAddress",
                                   validate=validate.Length(max=200))
    address_region = fields.String(required=False, allow_none=True, data_key="addressRegion",
                                   validate=validate.Length(max=120))
    postal_code = fields.String(required=False, allow_none=True, data_key="postalCode", validate=validate.Length(max=20))
    additional_locations = fields.List(fields.Dict(), required=False, data_key="additionalLocations",
                                       validate=validate.Length(max=20))
    applicant_country_codes = fields.List(fields.String(validate=validate.Length(min=2, max=10)), required=False,
                                          data_key="applicantCountryCodes", validate=validate.Length(max=60))
    work_mode = fields.String(required=False, allow_none=True, data_key="workMode", validate=validate.OneOf(WORK_MODES))
    remote_scope = fields.String(required=False, allow_none=True, data_key="remoteScope", validate=validate.OneOf(REMOTE_SCOPES))
    remote_region = fields.String(required=False, allow_none=True, data_key="remoteRegion", validate=validate.OneOf(REGIONS))
    employment_type = fields.String(
        required=False, allow_none=True, data_key="employmentType", validate=validate.OneOf(EMPLOYMENT_TYPES)
    )
    career_level = fields.String(
        required=False, allow_none=True, data_key="careerLevel", validate=validate.OneOf(CAREER_LEVELS)
    )
    industry = fields.String(required=False, allow_none=True)
    salary_min = fields.Integer(required=False, allow_none=True, data_key="salaryMin")
    salary_max = fields.Integer(required=False, allow_none=True, data_key="salaryMax")
    currency = fields.String(required=False, allow_none=True, validate=validate.Length(equal=3))
    salary_period = fields.String(required=False, allow_none=True, data_key="salaryPeriod")
    # Salary figures may still be entered for internal use even when the
    # poster doesn't want them shown publicly — the route strips
    # salary_min/max/currency/period from the public response when false.
    salary_visible = fields.Boolean(required=False, load_default=True, data_key="salaryVisible")
    short_description = fields.String(required=False, allow_none=True, data_key="shortDescription")
    # Ordered content-block list — same shape as Article.content, sanitized
    # through the same sanitize_content_blocks() service. The employer
    # writes the free-form narrative here; the explicit structured lists
    # below are separate scannable fields with their own public sections.
    description = fields.List(fields.Dict(), required=False, load_default=list)
    responsibilities = fields.List(fields.String(), required=False, load_default=list)
    requirements = fields.List(fields.String(), required=False, load_default=list)
    qualifications = fields.List(fields.String(), required=False, load_default=list)
    skills = fields.List(fields.String(), required=False, load_default=list)
    benefits = fields.List(fields.String(), required=False, load_default=list)
    application_url = fields.String(required=False, allow_none=True, data_key="applicationUrl", validate=_validate_application_url)
    application_email = fields.Email(required=False, allow_none=True, data_key="applicationEmail")
    application_instructions = fields.String(required=False, allow_none=True, data_key="applicationInstructions")
    deadline = fields.Date(required=False, allow_none=True)
    published_date = fields.Date(required=False, allow_none=True, data_key="publishedDate")
    expiry_date = fields.Date(required=False, allow_none=True, data_key="expiryDate")
    featured = fields.Boolean(required=False, load_default=False)
    sponsored = fields.Boolean(required=False, load_default=False)
    sponsor_id = fields.Integer(required=False, allow_none=True, data_key="sponsorId")
    status = fields.String(required=False, load_default="published", validate=validate.OneOf(JOB_STATUSES))
    # See JOB_ACCESS_TYPES — orthogonal to status (workflow state) and to
    # the application mechanism (always URL/email either way). Defaults to
    # "public" so a form that never sends this field keeps today's
    # behavior exactly.
    access_type = fields.String(
        required=False, load_default="public", data_key="accessType", validate=validate.OneOf(JOB_ACCESS_TYPES)
    )
    seo = fields.Dict(required=False, allow_none=True)

    @validates_schema
    def validate_employer(self, data, **kwargs):
        if not data.get("organization_id") and not data.get("company_name"):
            raise ValidationError(
                "Select an organization or enter a company name.", field_name="company_name"
            )

    @validates_schema
    def validate_salary_range(self, data, **kwargs):
        salary_min = data.get("salary_min")
        salary_max = data.get("salary_max")
        if salary_min is not None and salary_max is not None and salary_min > salary_max:
            raise ValidationError("Minimum salary cannot exceed maximum salary.", field_name="salary_min")

    @validates_schema
    def validate_dates(self, data, **kwargs):
        deadline = data.get("deadline")
        expiry_date = data.get("expiry_date")
        published_date = data.get("published_date")
        if published_date and deadline and published_date > deadline:
            raise ValidationError("The posted date must be on or before the application deadline.", field_name="published_date")
        if deadline and expiry_date and deadline > expiry_date:
            raise ValidationError("Application deadline cannot be after the listing's expiry date.", field_name="deadline")


class OpportunityInputSchema(ma.Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    organization_id = fields.Integer(required=False, allow_none=True, data_key="organizationId")
    # Not required at the schema level — when an Organization is selected
    # the route fills this from its name, so an editor never has to type a
    # duplicate provider name. Still required overall for opportunities
    # posted without a linked Organization (see validate_provider below).
    organization_name = fields.String(required=False, allow_none=True, data_key="organizationName")
    logo_media_id = fields.Integer(required=False, allow_none=True, data_key="logoMediaId")
    type = fields.String(required=False, allow_none=True, validate=validate.OneOf(OPPORTUNITY_TYPES))
    short_description = fields.String(required=False, allow_none=True, data_key="shortDescription")
    # Ordered content-block list — same shape as Job.description, sanitized
    # through the same sanitize_content_blocks() service. The editor
    # structures "About"/"What's offered"/"Eligibility"/"How to apply" etc.
    # themselves rather than the app hard-coding those headings.
    description = fields.List(fields.Dict(), required=False, load_default=list)
    eligibility = fields.String(required=False, allow_none=True)
    eligibility_notes = fields.String(required=False, allow_none=True, data_key="eligibilityNotes")
    career_stage = fields.String(required=False, allow_none=True, data_key="careerStage")
    countries_eligible = fields.List(fields.String(), required=False, load_default=list, data_key="countriesEligible")
    location = fields.String(required=False, allow_none=True)
    funding_type = fields.String(required=False, allow_none=True, data_key="fundingType", validate=validate.OneOf(FUNDING_TYPES))
    funding_min = fields.Integer(required=False, allow_none=True, data_key="fundingMin")
    funding_max = fields.Integer(required=False, allow_none=True, data_key="fundingMax")
    currency = fields.String(required=False, allow_none=True, validate=validate.Length(equal=3))
    funding_value = fields.String(required=False, allow_none=True, data_key="fundingValue")
    application_url = fields.String(required=False, allow_none=True, data_key="applicationUrl", validate=_validate_application_url)
    application_instructions = fields.String(required=False, allow_none=True, data_key="applicationInstructions")
    # See OPPORTUNITY_ACCESS_TYPES — orthogonal to status (workflow state)
    # and to the application mechanism (always external either way).
    access_type = fields.String(
        required=False, load_default="public", data_key="accessType", validate=validate.OneOf(OPPORTUNITY_ACCESS_TYPES)
    )
    opening_date = fields.Date(required=False, allow_none=True, data_key="openingDate")
    deadline = fields.Date(required=False, allow_none=True)
    published_date = fields.Date(required=False, allow_none=True, data_key="publishedDate")
    expiry_date = fields.Date(required=False, allow_none=True, data_key="expiryDate")
    topic_slugs = fields.List(fields.String(), required=False, load_default=list, data_key="topicSlugs")
    featured = fields.Boolean(required=False, load_default=False)
    sponsored = fields.Boolean(required=False, load_default=False)
    status = fields.String(required=False, load_default="published", validate=validate.OneOf(OPPORTUNITY_STATUSES))
    seo = fields.Dict(required=False, allow_none=True)

    @validates_schema
    def validate_provider(self, data, **kwargs):
        if not data.get("organization_id") and not data.get("organization_name"):
            raise ValidationError(
                "Select an organization or enter a provider name.", field_name="organization_name"
            )

    @validates_schema
    def validate_funding_range(self, data, **kwargs):
        funding_min = data.get("funding_min")
        funding_max = data.get("funding_max")
        if funding_min is not None and funding_max is not None and funding_min > funding_max:
            raise ValidationError("Minimum funding cannot exceed maximum funding.", field_name="funding_min")

    @validates_schema
    def validate_dates(self, data, **kwargs):
        opening_date = data.get("opening_date")
        deadline = data.get("deadline")
        expiry_date = data.get("expiry_date")
        if opening_date and deadline and opening_date > deadline:
            raise ValidationError("Opening date must be before the application deadline.", field_name="opening_date")
        if deadline and expiry_date and deadline > expiry_date:
            raise ValidationError("Application deadline cannot be after the listing's expiry date.", field_name="deadline")
        if opening_date and expiry_date and not deadline and opening_date > expiry_date:
            raise ValidationError("Opening date must be before the listing's expiry date.", field_name="opening_date")


class AgendaItemSchema(ma.Schema):
    # Ordered by array position, like every other structured list in this
    # app (content blocks, gallery images) — no separate "order" field.
    start_time = fields.String(required=True, data_key="startTime")
    end_time = fields.String(required=False, allow_none=True, data_key="endTime")
    title = fields.String(required=True)
    description = fields.String(required=False, allow_none=True)
    session_type = fields.String(required=False, allow_none=True, data_key="sessionType")
    speaker_names = fields.List(fields.String(), required=False, load_default=list, data_key="speakerNames")


class EventSpeakerInputSchema(ma.Schema):
    person_slug = fields.String(required=False, allow_none=True, data_key="personSlug")
    # Fallback fields for a speaker without (yet) a People profile.
    name = fields.String(required=False, allow_none=True)
    title = fields.String(required=False, allow_none=True)
    organization_name = fields.String(required=False, allow_none=True, data_key="organizationName")
    bio = fields.String(required=False, allow_none=True)
    headshot_media_id = fields.Integer(required=False, allow_none=True, data_key="headshotMediaId")

    @validates_schema
    def validate_identity(self, data, **kwargs):
        if not data.get("person_slug") and not data.get("name"):
            raise ValidationError("Each speaker needs either a linked person or a name.", field_name="name")


class EventSponsorInputSchema(ma.Schema):
    organization_id = fields.Integer(required=False, allow_none=True, data_key="organizationId")
    # Fallback fields for a sponsor without (yet) an Organization profile.
    name = fields.String(required=False, allow_none=True)
    logo_media_id = fields.Integer(required=False, allow_none=True, data_key="logoMediaId")
    url = fields.String(required=False, allow_none=True, validate=validate.URL(require_tld=True))
    tier = fields.String(required=False, allow_none=True, validate=validate.OneOf(SPONSOR_TIERS))

    @validates_schema
    def validate_identity(self, data, **kwargs):
        if not data.get("organization_id") and not data.get("name"):
            raise ValidationError("Each sponsor needs either a linked organization or a name.", field_name="name")


class EventInputSchema(ma.Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    slug = fields.String(required=False, allow_none=True, validate=validate.Length(max=220))
    short_description = fields.String(required=False, allow_none=True, data_key="shortDescription")
    # Ordered content-block list — same shape as Job.description/
    # Opportunity.description, sanitized through the same
    # sanitize_content_blocks() service. The editor structures "About",
    # "Who should attend", "Agenda", etc. themselves rather than the app
    # hard-coding those headings.
    description = fields.List(fields.Dict(), required=False, load_default=list)
    type = fields.String(required=False, allow_none=True, validate=validate.OneOf(EVENT_TYPES))
    format = fields.String(required=False, allow_none=True, validate=validate.OneOf(EVENT_FORMATS))
    date = fields.Date(required=True)
    end_date = fields.Date(required=False, allow_none=True, data_key="endDate")
    start_time = fields.Time(required=False, allow_none=True, data_key="startTime")
    end_time = fields.Time(required=False, allow_none=True, data_key="endTime")
    timezone = fields.String(required=False, allow_none=True)
    location = fields.String(required=False, allow_none=True)
    address = fields.String(required=False, allow_none=True)
    city = fields.String(required=False, allow_none=True)
    country_code = fields.String(required=False, allow_none=True, data_key="countryCode")
    venue = fields.String(required=False, allow_none=True)
    virtual_link = fields.String(required=False, allow_none=True, data_key="virtualLink")
    virtual_link_public = fields.Boolean(required=False, load_default=False, data_key="virtualLinkPublic")
    # See EVENT_ACCESS_TYPES — orthogonal to registration_mode (HOW
    # registration is collected) and ticket_price (event PRICING).
    # Defaults to "public" so a form that never sends this field keeps
    # today's behavior exactly.
    access_type = fields.String(
        required=False, load_default="public", data_key="accessType", validate=validate.OneOf(EVENT_ACCESS_TYPES)
    )
    organizer_id = fields.Integer(required=False, allow_none=True, data_key="organizerId")
    organizer_name = fields.String(required=False, allow_none=True, data_key="organizerName")
    registration_url = fields.String(
        required=False, allow_none=True, data_key="registrationUrl", validate=validate.URL(require_tld=True)
    )
    registration_required = fields.Boolean(required=False, load_default=True, data_key="registrationRequired")
    # external: today's existing registration_url flow. wsf: first-party
    # WSF-account registration (see app/services/event_registrations.py).
    # Defaults to "external" so a form that never sends this field (an
    # older admin client, say) preserves exactly today's behavior.
    registration_mode = fields.String(
        required=False, load_default="external", data_key="registrationMode", validate=validate.OneOf(EVENT_REGISTRATION_MODES)
    )
    registration_deadline = fields.Date(required=False, allow_none=True, data_key="registrationDeadline")
    registration_instructions = fields.String(required=False, allow_none=True, data_key="registrationInstructions")
    sold_out = fields.Boolean(required=False, load_default=False, data_key="soldOut")
    ticket_price = fields.Integer(required=False, allow_none=True, data_key="ticketPrice")
    currency = fields.String(required=False, allow_none=True, validate=validate.Length(equal=3))
    capacity = fields.Integer(required=False, allow_none=True)
    agenda = fields.List(fields.Nested(AgendaItemSchema), required=False, load_default=list)
    status = fields.String(required=False, load_default="published", validate=validate.OneOf(EVENT_STATUSES))
    published_date = fields.Date(required=False, allow_none=True, data_key="publishedDate")
    seo = fields.Dict(required=False, allow_none=True)
    cover_media_id = fields.Integer(required=False, allow_none=True, data_key="coverMediaId")
    featured = fields.Boolean(required=False, load_default=False)
    sponsored = fields.Boolean(required=False, load_default=False)
    speakers = fields.List(fields.Nested(EventSpeakerInputSchema), required=False, load_default=list)
    sponsors = fields.List(fields.Nested(EventSponsorInputSchema), required=False, load_default=list)
    # Post-event content (no load_default: an omitted key keeps the saved
    # value, so older clients never wipe it).
    recording_url = fields.String(required=False, allow_none=True, data_key="recordingUrl", validate=validate.Length(max=500))
    recording_provider = fields.String(required=False, allow_none=True, data_key="recordingProvider")
    post_event_resource_slug = fields.String(required=False, allow_none=True, data_key="postEventResourceSlug")
    post_event_article_slug = fields.String(required=False, allow_none=True, data_key="postEventArticleSlug")
    post_event_learning_program_slug = fields.String(required=False, allow_none=True, data_key="postEventLearningProgramSlug")

    @validates_schema
    def validate_dates(self, data, **kwargs):
        event_date = data.get("date")
        end_date = data.get("end_date")
        registration_deadline = data.get("registration_deadline")
        if end_date and event_date and end_date < event_date:
            raise ValidationError("End date cannot be before the start date.", field_name="end_date")
        if not end_date and data.get("start_time") and data.get("end_time") and data["end_time"] < data["start_time"]:
            raise ValidationError("End time cannot be before the start time.", field_name="end_time")
        deadline_limit = end_date or event_date
        if registration_deadline and deadline_limit and registration_deadline > deadline_limit:
            raise ValidationError("Registration deadline should be on or before the event date.", field_name="registration_deadline")

    @validates_schema
    def validate_pricing(self, data, **kwargs):
        price = data.get("ticket_price")
        if price is not None and price < 0:
            raise ValidationError("Ticket price cannot be negative.", field_name="ticket_price")
        if price and not data.get("currency"):
            raise ValidationError("Paid events require a currency.", field_name="currency")
        # WSF-managed registration is free-events-only for now (see task
        # spec's "PAID EVENTS" section) — a paid event must keep using
        # registration_mode=external with its own registration_url. This
        # is checked at the schema layer (not just publish time) so a
        # draft can still be saved either way, but the combination is
        # rejected the moment it's actually submitted.
        if data.get("registration_mode") == "wsf" and price:
            raise ValidationError(
                "Paid WSF-managed event registration is not available yet. Use external registration for paid events.",
                field_name="registration_mode",
            )
