from datetime import date

from flask import Blueprint, current_app, request
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_restful import Api, Resource
from sqlalchemy import func, or_

from app.extensions import db
from app.models.commerce import Sponsor
from app.models.opportunity import Job
from app.models.people import Organization
from app.schemas.geography import CountrySchema
from app.schemas.media import MediaSchema
from app.schemas.opportunity import JobInputSchema, JobSchema
from app.schemas.people import OrganizationSchema
from app.services.content_blocks import sanitize_editor_blocks
from app.services.entity_redirects import create_entity_redirect_for_slug_change
from app.services.indexnow import capture_public_urls, notify_public_change
from app.services.public_visibility import public_organization_preview
from app.services.listing_lifecycle import closing_info, closing_soon_clause, job_close_date, job_effective_state, live_jobs_clause
from app.services.job_access import (
    check_job_application_access,
    has_valid_application_channel,
    is_job_application_open,
    is_job_publicly_visible,
    safe_application_channel,
    viewer_can_access,
)
from app.services.slugs import generate_unique_slug, validate_explicit_slug
from app.utils.filtering import apply_country_or_region_filter, apply_equality_filters, apply_search
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

jobs_bp = Blueprint("jobs", __name__)
api = Api(jobs_bp)
job_schema = JobSchema()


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


def _viewer_for_access_check():
    """Distinct from _current_user_or_none(): this one does NOT collapse
    an authenticated-but-inactive account into anonymous — it must reach
    check_job_application_access() as itself so that function can tell
    "no account at all" (401 account_required) apart from "a real
    account that's inactive" (403 forbidden). Same unfiltered pattern as
    app/api/v1/opportunities.py's own _viewer_for_access_check().
    """
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    return current_user if current_user else None


def _can_create():
    user = _require_active_user()
    if not user.has_permission("jobs.manage", "jobs.create_own"):
        raise ApiError("You do not have permission to create jobs.", 403, code="forbidden")
    return user


def _can_edit(job):
    user = _require_active_user()
    if user.has_permission("jobs.manage"):
        return user
    if user.has_permission("jobs.create_own") and job.posted_by_id == user.id:
        return user
    raise ApiError("You do not have permission to edit this job.", 403, code="forbidden")


def _can_edit_or_none(job):
    try:
        return _can_edit(job)
    except Exception:
        return None


def _resolve_organization(organization_id):
    if not organization_id:
        return None
    org = db.session.get(Organization, organization_id)
    if org is None:
        raise ApiError("Organization not found.", 404, code="not_found")
    return org


def _resolve_sponsor(sponsor_id):
    if not sponsor_id:
        return None
    sponsor = db.session.get(Sponsor, sponsor_id)
    if sponsor is None:
        raise ApiError("Sponsor not found.", 404, code="not_found")
    return sponsor


def _dump_job_for_editor(job):
    """JobSchema always excludes application_url/application_email/
    application_instructions (see that schema's own Meta.exclude) — this
    is the one place they're explicitly re-attached, and only after the
    caller has already passed a jobs.manage, or jobs.create_own +
    ownership, check. Salary figures are always included here regardless
    of salary_visible — an editor/owner always sees their own listing's
    real numbers; salary_visible only withholds them from public
    payloads (see build_public_job_payload below). Mirrors
    app/api/v1/opportunities.py's _dump_opportunity_for_staff().
    """
    data = job_schema.dump(job)
    data["effective_state"] = job_effective_state(job)
    data["closes_on"] = job_close_date(job).isoformat() if job_close_date(job) else None
    from app.services.job_structured_data import location_advisories

    # Studio advisory only: recommended JobPosting information that is missing.
    data["structured_data_advisories"] = location_advisories(job)
    data["application_url"] = job.application_url
    data["application_email"] = job.application_email
    data["application_instructions"] = job.application_instructions
    return data


def build_public_job_payload(job, viewer, *, detail=False):
    """The one public-safe Job representation — NEVER includes
    application_url/application_email/application_instructions by
    default (this is a security boundary, not just a publish-time rule).
    Reused by the public list, public detail, and Saved Items, so none
    of those surfaces can leak the protected application channel by
    construction.

    Only on `detail=True`, for an access_type=="public" job whose
    application is still open, are whichever of the two channel fields
    are currently safe explicitly re-attached (plus instructions) — list
    never does this regardless of access_type, and circle_only NEVER
    does this regardless of viewer entitlement (the POST /access
    endpoint is the only path to a circle_only job's application
    channel). Salary figures are independently withheld whenever the
    poster set salary_visible=False, regardless of access_type — Circle
    only ever unlocks the application channel, never salary.
    """
    salary_visible = job.salary_visible
    payload = {
        "id": job.id,
        "slug": job.slug,
        "title": job.title,
        "organization_id": job.organization_id,
        # The linked Organization preview only when it is itself published;
        # company_name (stored on the Job) stays as the public display name.
        "organization": public_organization_preview(
            job.organization, OrganizationSchema(only=("id", "slug", "name", "logo")).dump
        ),
        "company_name": job.company_name,
        "logo": MediaSchema().dump(job.logo) if job.logo else None,
        "location": job.location,
        "city": job.city,
        "country_code": job.country_code,
        "country": CountrySchema().dump(job.country) if job.country else None,
        "street_address": job.street_address,
        "address_region": job.address_region,
        "postal_code": job.postal_code,
        "additional_locations": job.additional_locations or [],
        "applicant_country_codes": job.applicant_country_codes or [],
        "applicant_countries": _country_names(job.applicant_country_codes),
        "work_mode": job.work_mode,
        "remote_scope": job.remote_scope,
        "remote_region": job.remote_region,
        "employment_type": job.employment_type,
        "career_level": job.career_level,
        "industry": job.industry,
        "salary_min": job.salary_min if salary_visible else None,
        "salary_max": job.salary_max if salary_visible else None,
        "currency": job.currency if salary_visible else None,
        "salary_period": job.salary_period if salary_visible else None,
        "salary_visible": salary_visible,
        "short_description": job.short_description,
        "description": job.description or [],
        "responsibilities": job.responsibilities or [],
        "requirements": job.requirements or [],
        "qualifications": job.qualifications or [],
        "skills": job.skills or [],
        "benefits": job.benefits or [],
        "deadline": job.deadline.isoformat() if job.deadline else None,
        "published_date": job.published_date.isoformat() if job.published_date else None,
        "expiry_date": job.expiry_date.isoformat() if job.expiry_date else None,
        "featured": job.featured,
        "sponsored": job.sponsored,
        # No linked Sponsor record in public payloads (its admin schema
        # carries the internal tier); the public disclosure only needs
        # `sponsored` + the company name. Staff dumps keep sponsor_id/sponsor.
        "status": job.status,
        "is_closed": not is_job_application_open(job),
        # One lifecycle authority (app/services/listing_lifecycle.py): the
        # effective close date (deadline or expiry, whichever is first) and,
        # while live, days left / closing soon.
        "closes_on": job_close_date(job).isoformat() if job_close_date(job) else None,
        "closing": closing_info(job_close_date(job)) if is_job_application_open(job) else None,
        "is_scheduled": job.status == "scheduled" and bool(job.published_date) and job.published_date > date.today(),
        "seo": job.seo or {},
        "access_type": job.access_type,
        "requiresCircle": job.access_type == "circle_only",
    }
    if detail:
        from app.services.job_structured_data import build_job_posting

        payload["viewerCanAccess"] = viewer_can_access(job, viewer)
        # Rendered verbatim by JobDetailPage.jsx: identical to the server-
        # rendered markup; null when the listing is closed.
        payload["structured_data"] = build_job_posting(job, current_app.config.get("PUBLIC_SITE_URL"))
        if job.access_type == "public" and is_job_application_open(job):
            channel = safe_application_channel(job)
            if channel["url"] or channel["email"]:
                payload["application_url"] = channel["url"]
                payload["application_email"] = channel["email"]
                payload["application_instructions"] = job.application_instructions
    return payload


def _studio_state_clause(state):
    """Studio quick filters derived from status + dates (no extra stored
    statuses): open (live), expired (stored expired, or published past its
    close date and not yet swept), plus plain statuses."""
    from sqlalchemy import and_

    if state == "open":
        return live_jobs_clause(Job)
    if state == "expired":
        today = date.today()
        past = or_(Job.deadline < today, Job.expiry_date < today)
        return or_(Job.status == "expired", and_(Job.status.in_(["published", "scheduled"]), past))
    return Job.status == state


def _country_names(codes):
    from app.models.geography import Country

    rows = [db.session.get(Country, c) for c in codes or [] if isinstance(c, str)]
    return [{"code": c.code, "name": c.name} for c in rows if c is not None]


def _clean(value):
    return value.strip() or None if isinstance(value, str) else None


def _clean_country_codes(codes, field):
    from app.models.geography import Country

    cleaned = list(dict.fromkeys(c.strip().upper() for c in codes or [] if isinstance(c, str) and c.strip()))
    unknown = [c for c in cleaned if db.session.get(Country, c) is None]
    if unknown:
        raise ApiError(f'Unknown country code "{unknown[0]}".', 422, code="validation_error",
                       errors={field: [f'Unknown country code "{unknown[0]}".']})
    return cleaned


_LOCATION_KEYS = ("streetAddress", "city", "region", "postalCode", "countryCode")
_LOCATION_LIMITS = {"streetAddress": 200, "city": 120, "region": 120, "postalCode": 20, "countryCode": 10}


def _clean_locations(locations):
    """Extra physical workplaces: known keys only, trimmed, bounded; a
    location with nothing in it is dropped; country codes must exist."""
    cleaned = []
    for loc in locations or []:
        if not isinstance(loc, dict):
            raise ApiError("Each extra location must be an object.", 422, code="validation_error",
                           errors={"additionalLocations": ["Each extra location must be an object."]})
        row = {}
        for key in _LOCATION_KEYS:
            value = loc.get(key)
            if isinstance(value, str) and value.strip():
                if len(value.strip()) > _LOCATION_LIMITS[key]:
                    raise ApiError(f"{key} is too long.", 422, code="validation_error",
                                   errors={"additionalLocations": [f"{key} is too long."]})
                row[key] = value.strip()
        if "countryCode" in row:
            row["countryCode"] = _clean_country_codes([row["countryCode"]], "additionalLocations")[0]
        if row:
            cleaned.append(row)
    return cleaned


def _apply_fields(job, data, organization, sponsor):
    job.title = data["title"]
    job.organization = organization
    job.company_name = data.get("company_name") or (organization.name if organization else job.company_name)
    if "logo_media_id" in data:  # media contract: omitted keeps, null clears
        job.logo_media_id = data["logo_media_id"]
    job.location = data.get("location")
    job.city = data.get("city")
    job.country_code = data.get("country_code")
    job.street_address = _clean(data.get("street_address"))
    job.address_region = _clean(data.get("address_region"))
    job.postal_code = _clean(data.get("postal_code"))
    if "additional_locations" in data:
        job.additional_locations = _clean_locations(data["additional_locations"])
    if "applicant_country_codes" in data:
        job.applicant_country_codes = _clean_country_codes(data["applicant_country_codes"], "applicantCountryCodes")
    job.work_mode = data.get("work_mode")
    job.remote_scope = data.get("remote_scope") if data.get("work_mode") == "Remote" else None
    job.remote_region = data.get("remote_region") if job.remote_scope == "region" else None
    job.employment_type = data.get("employment_type")
    job.career_level = data.get("career_level")
    job.industry = data.get("industry")
    job.salary_min = data.get("salary_min")
    job.salary_max = data.get("salary_max")
    job.currency = data.get("currency")
    job.salary_period = data.get("salary_period")
    job.salary_visible = data.get("salary_visible", True)
    job.short_description = data.get("short_description")
    job.description = sanitize_editor_blocks(data.get("description", []), "Description")
    job.responsibilities = [item.strip() for item in data.get("responsibilities", []) if item and item.strip()]
    job.requirements = [item.strip() for item in data.get("requirements", []) if item and item.strip()]
    job.qualifications = [item.strip() for item in data.get("qualifications", []) if item and item.strip()]
    job.skills = [item.strip() for item in data.get("skills", []) if item and item.strip()]
    job.benefits = [item.strip() for item in data.get("benefits", []) if item and item.strip()]
    job.application_url = data.get("application_url")
    job.application_email = data.get("application_email")
    job.application_instructions = data.get("application_instructions")
    job.deadline = data.get("deadline")
    job.expiry_date = data.get("expiry_date")
    job.featured = data.get("featured", False)
    job.sponsored = data.get("sponsored", False)
    job.sponsor = sponsor
    job.status = data.get("status", "published")
    job.access_type = data.get("access_type", "public")
    job.seo = data.get("seo")
    if job.status in ("published", "scheduled") and job.published_date is None:
        job.published_date = data.get("published_date") or date.today()
    elif data.get("published_date"):
        job.published_date = data["published_date"]


def _validate_for_publish(job):
    """A published (or scheduled) job needs a real description and a real
    way to apply; a draft or a job under review may stay incomplete
    indefinitely. A nonempty-but-unsafe URL or an invalid email does NOT
    satisfy the "at least one application channel" requirement — reuses
    the same channel-safety check the public payload/access endpoint
    rely on, so publish validation can never drift from what a visitor
    would actually be able to use. circle_only does not change any of
    this — the application mechanism itself is always the employer's own
    URL/email, with or without Circle gating.
    """
    errors = []
    if not job.description:
        errors.append("Add a job description before publishing.")
    if not has_valid_application_channel(job):
        errors.append(
            "Add a valid application URL or email before publishing — WSF never shows a fake Apply button."
        )
    if errors:
        raise ApiError(errors[0], 422, code="publish_validation_failed", errors=errors)


class JobListResource(Resource):
    def get(self):
        user = _current_user_or_none()
        can_manage = bool(user and user.has_permission("jobs.manage"))
        can_own = bool(user and user.has_permission("jobs.create_own"))

        query = Job.query
        if request.args.get("sort") in ("deadline", "closing"):
            query = query.order_by(Job.featured.desc(), Job.deadline.is_(None), Job.deadline.asc())
        elif request.args.get("sort") == "salary":
            from sqlalchemy import case

            # Only a PUBLIC salary affects order: a hidden salary must not be
            # inferable from where its Job sorts.
            visible_salary = case((Job.salary_visible.is_(True), func.coalesce(Job.salary_max, Job.salary_min)), else_=None)
            query = query.order_by(visible_salary.desc().nullslast(), Job.published_date.desc())
        else:
            query = query.order_by(Job.featured.desc(), Job.published_date.desc())

        # The public site always asks for scope=public, so a signed-in
        # editor browsing /jobs sees exactly what visitors see; Studio omits
        # it and gets the editor view.
        public_scope = request.args.get("scope") == "public" or not (can_manage or can_own)
        if public_scope:
            can_manage = can_own = False
        if can_manage:
            if request.args.get("status"):
                query = query.filter(Job.status == request.args["status"])
            state = request.args.get("state")
            if state:
                query = query.filter(_studio_state_clause(state))
        elif can_own:
            query = query.filter(Job.posted_by_id == user.id)
            if request.args.get("status"):
                query = query.filter(Job.status == request.args["status"])
        if public_scope:
            # Live Jobs only, decided in SQL by the one lifecycle rule: a Job
            # past its deadline/expiry leaves the listing the day after, with
            # or without the maintenance command having run.
            query = query.filter(live_jobs_clause(Job))

        query = apply_country_or_region_filter(query, Job, request.args)
        query = apply_equality_filters(
            query,
            Job,
            request.args,
            ["industry", "employment_type", "career_level", "work_mode", "city", "access_type"],
        )
        query = apply_search(query, Job, request.args, ["title", "company_name"], param="query")
        if request.args.get("organization"):
            query = query.filter(Job.organization.has(slug=request.args["organization"]))
        if request.args.get("featured") == "true":
            query = query.filter(Job.featured.is_(True))
        salary_min_param = request.args.get("salaryMin") or request.args.get("salary_min")
        if salary_min_param:
            query = query.filter(or_(Job.salary_max.is_(None), Job.salary_max >= int(salary_min_param)))
        salary_max_param = request.args.get("salaryMax") or request.args.get("salary_max")
        if salary_max_param:
            query = query.filter(or_(Job.salary_min.is_(None), Job.salary_min <= int(salary_max_param)))
        # The frontend API client sends snake_case query params
        # (closing_soon); camelCase is accepted too.
        closing_within_days = request.args.get("closingWithinDays") or request.args.get("closing_within_days")
        if closing_within_days:
            query = query.filter(closing_soon_clause(Job, days=int(closing_within_days)))
        if (request.args.get("closingSoon") or request.args.get("closing_soon")) == "true":
            query = query.filter(closing_soon_clause(Job))

        result = paginate(query, schema=None)
        if can_manage or can_own:
            # Both branches above already scope the query to jobs this
            # caller may fully edit (all jobs for can_manage, only their
            # own for can_own-only) — every item here passes the editor
            # view. The public branch below never re-attaches the
            # protected application channel and deliberately skips
            # viewerCanAccess (no per-item Circle entitlement query on a
            # paginated list, unlike the single-item detail response).
            result["items"] = [_dump_job_for_editor(job) for job in result["items"]]
        else:
            result["items"] = [build_public_job_payload(job, None, detail=False) for job in result["items"]]
        return success_response(result["items"], meta=result["meta"])

    def post(self):
        user = _can_create()
        data = JobInputSchema().load(request.get_json(silent=True) or {})
        organization = _resolve_organization(data.get("organization_id"))
        sponsor = _resolve_sponsor(data.get("sponsor_id"))

        job = Job(posted_by_id=user.id)
        if data.get("slug"):
            job.slug = validate_explicit_slug(Job, data["slug"])
        else:
            job.slug = generate_unique_slug(Job, data["title"])

        _apply_fields(job, data, organization, sponsor)
        if job.status in ("published", "scheduled"):
            _validate_for_publish(job)
        db.session.add(job)
        db.session.commit()
        notify_public_change({}, job)
        return success_response(_dump_job_for_editor(job), status=201)


class JobDetailResource(Resource):
    def get(self, slug):
        job = Job.query.filter_by(slug=slug).first()
        if job is None:
            raise ApiError("Job not found.", 404, code="not_found")
        editor = _can_edit_or_none(job)
        if not is_job_publicly_visible(job) and not editor:
            raise ApiError("Job not found.", 404, code="not_found")
        if editor:
            return success_response(_dump_job_for_editor(job))
        return success_response(build_public_job_payload(job, _current_user_or_none(), detail=True))

    def put(self, slug):
        job = Job.query.filter_by(slug=slug).first()
        if job is None:
            raise ApiError("Job not found.", 404, code="not_found")
        public_before = capture_public_urls(job)
        _can_edit(job)

        old_slug = job.slug
        was_public = is_job_publicly_visible(job)

        data = JobInputSchema().load(request.get_json(silent=True) or {})
        organization = _resolve_organization(data.get("organization_id"))
        sponsor = _resolve_sponsor(data.get("sponsor_id"))

        if data.get("slug") and data["slug"] != job.slug:
            job.slug = validate_explicit_slug(Job, data["slug"], current_id=job.id)

        _apply_fields(job, data, organization, sponsor)
        if job.status in ("published", "scheduled"):
            _validate_for_publish(job)

        # WSF SEO Phase 2B — redirect only when the slug changed and the
        # job was publicly visible both before and after this save, using
        # the same is_job_publicly_visible() rule its own public detail
        # route already uses.
        if job.slug != old_slug and was_public and is_job_publicly_visible(job):
            create_entity_redirect_for_slug_change("job", old_slug, job.slug)

        db.session.commit()
        notify_public_change(public_before, job)
        return success_response(_dump_job_for_editor(job))

    def delete(self, slug):
        job = Job.query.filter_by(slug=slug).first()
        if job is None:
            raise ApiError("Job not found.", 404, code="not_found")
        public_before = capture_public_urls(job)
        _can_edit(job)

        db.session.delete(job)
        db.session.commit()
        notify_public_change(public_before, None)
        return success_response({"deleted": True})


class JobDuplicateResource(Resource):
    def post(self, slug):
        job = Job.query.filter_by(slug=slug).first()
        if job is None:
            raise ApiError("Job not found.", 404, code="not_found")
        user = _can_edit(job)

        copy = Job(
            title=job.title,
            organization_id=job.organization_id,
            company_name=job.company_name,
            logo_media_id=job.logo_media_id,
            location=job.location,
            city=job.city,
            country_code=job.country_code,
            work_mode=job.work_mode,
            remote_scope=job.remote_scope,
            remote_region=job.remote_region,
            employment_type=job.employment_type,
            career_level=job.career_level,
            industry=job.industry,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            currency=job.currency,
            salary_period=job.salary_period,
            salary_visible=job.salary_visible,
            short_description=job.short_description,
            description=job.description,
            responsibilities=job.responsibilities,
            requirements=job.requirements,
            qualifications=job.qualifications,
            skills=job.skills,
            benefits=job.benefits,
            application_url=job.application_url,
            application_email=job.application_email,
            application_instructions=job.application_instructions,
            deadline=job.deadline,
            featured=False,
            sponsored=False,
            status="draft",
            access_type=job.access_type,
            seo=job.seo,
            posted_by_id=user.id,
        )
        copy.slug = generate_unique_slug(Job, f"{job.title} copy")
        db.session.add(copy)
        db.session.commit()
        notify_public_change({}, copy)
        return success_response(_dump_job_for_editor(copy), status=201)


class JobAccessResource(Resource):
    """The ONE access-grant endpoint for a circle_only Job's application
    channel — public jobs are allowed through too, so a frontend can use
    this endpoint uniformly for either access_type rather than branching
    client-side. Never a GET — releasing the protected application
    channel is a deliberate action, not a passive read.
    """

    def post(self, slug):
        job = Job.query.filter_by(slug=slug).first()
        # Not publicly visible (draft/review/future-scheduled/expired/
        # archived) is never discoverable through this endpoint either —
        # matches the detail endpoint's own visibility gate exactly, with
        # no special-casing of any particular status.
        if job is None or (not is_job_publicly_visible(job) and not _can_edit_or_none(job)):
            raise ApiError("Job not found.", 404, code="not_found")

        viewer = _viewer_for_access_check()
        check_job_application_access(job, viewer)

        channel = safe_application_channel(job)
        return success_response(
            {
                "application_url": channel["url"],
                "application_email": channel["email"],
                "application_instructions": job.application_instructions,
            }
        )


api.add_resource(JobListResource, "")
api.add_resource(JobDetailResource, "/<string:slug>")
api.add_resource(JobDuplicateResource, "/<string:slug>/duplicate")
api.add_resource(JobAccessResource, "/<string:slug>/access")
