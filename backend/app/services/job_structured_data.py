"""JobPosting structured data (Phase B) — the single builder used by the
server-rendered job page (spa_shell) and by the public job API (whose
`structured_data` the React page renders verbatim), so the two can never
disagree.

Built only from what the listing publicly shows; nothing is invented:
  * on-site / hybrid: physical `jobLocation` PostalAddress(es) from the
    employer-provided parts that exist (street, locality, region, postal
    code, country). Hybrid is never marked TELECOMMUTE.
  * fully remote: `jobLocationType: TELECOMMUTE` + `applicantLocationRequirements`
    (Country) for the eligible countries. No physical address is emitted
    (an employer's head office is not the work location).
  * salary only when visible, with a currency and a known period.
  * no markup at all for a closed listing.
Reference: https://developers.google.com/search/docs/appearance/structured-data/job-posting
"""
import html
import re

from app.services.job_access import is_job_application_open
from app.services.listing_lifecycle import job_close_date

EMPLOYMENT_TYPE_SCHEMA = {
    "Full-time": "FULL_TIME",
    "Part-time": "PART_TIME",
    "Contract": "CONTRACTOR",
    "Temporary": "TEMPORARY",
    "Internship": "INTERN",
}
SALARY_UNITS = {"hour": "HOUR", "day": "DAY", "week": "WEEK", "month": "MONTH", "year": "YEAR"}
_TAGS = re.compile(r"<[^>]+>")


def _text(value):
    return html.unescape(_TAGS.sub(" ", value or "")).strip() if isinstance(value, str) else ""


def _country(code):
    from app.extensions import db
    from app.models.geography import Country

    return db.session.get(Country, code) if code else None


def postal_address(street=None, city=None, region=None, postal=None, country_code=None):
    address = {"@type": "PostalAddress"}
    for key, value in (("streetAddress", street), ("addressLocality", city), ("addressRegion", region),
                       ("postalCode", postal), ("addressCountry", country_code)):
        if isinstance(value, str) and value.strip():
            address[key] = value.strip()
    return address if len(address) > 1 else None


def job_addresses(job):
    """Every physical workplace the listing states, primary first."""
    addresses = []
    primary = postal_address(job.street_address, job.city or (job.location if not job.city else None),
                             job.address_region, job.postal_code, job.country_code)
    if primary:
        addresses.append(primary)
    for loc in job.additional_locations or []:
        if isinstance(loc, dict):
            extra = postal_address(loc.get("streetAddress"), loc.get("city"), loc.get("region"),
                                   loc.get("postalCode"), loc.get("countryCode"))
            if extra and extra not in addresses:
                addresses.append(extra)
    return addresses


def applicant_countries(job):
    codes = [c for c in (job.applicant_country_codes or []) if isinstance(c, str)]
    if not codes and job.remote_scope == "country" and job.country_code:
        codes = [job.country_code]
    countries = []
    for code in dict.fromkeys(codes):
        country = _country(code)
        if country is not None:
            countries.append({"@type": "Country", "name": country.name})
    return countries


def _description_html(job):
    """The listing's visible text as simple HTML (Google expects the full
    description, not a teaser)."""
    parts = []
    if job.short_description:
        parts.append(f"<p>{html.escape(job.short_description.strip())}</p>")
    for block in job.description or []:
        if isinstance(block, dict):
            text = _text(block.get("text"))
            if text:
                parts.append(f"<p>{html.escape(text)}</p>")
            items = [_text(i if isinstance(i, str) else (i or {}).get("text")) for i in block.get("items") or []]
            items = [i for i in items if i]
            if items:
                parts.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")
    for heading, values in (("Responsibilities", job.responsibilities), ("Requirements", job.requirements),
                            ("Qualifications", job.qualifications), ("Skills", job.skills), ("Benefits", job.benefits)):
        values = [v.strip() for v in values or [] if isinstance(v, str) and v.strip()]
        if values:
            parts.append(f"<h3>{heading}</h3><ul>" + "".join(f"<li>{html.escape(v)}</li>" for v in values) + "</ul>")
    return "".join(parts) or html.escape(job.title)


def build_job_posting(job, public_site_url=None):
    """JobPosting JSON-LD for a publicly visible job, or None when the
    listing is closed (never advertise a closed job)."""
    if not is_job_application_open(job):
        return None
    data = {"@context": "https://schema.org", "@type": "JobPosting", "title": job.title,
            "description": _description_html(job)}
    if job.published_date:
        data["datePosted"] = job.published_date.isoformat()
    close = job_close_date(job)
    if close:
        data["validThrough"] = close.isoformat()
    if job.employment_type in EMPLOYMENT_TYPE_SCHEMA:
        data["employmentType"] = EMPLOYMENT_TYPE_SCHEMA[job.employment_type]
    hiring_org = {"@type": "Organization", "name": job.company_name}
    from app.services.public_visibility import is_public_organization

    logo = job.organization.logo if is_public_organization(job.organization) and job.organization.logo else job.logo
    if logo is not None and logo.public_url:
        url = logo.public_url
        if url.startswith("/") and public_site_url:
            url = public_site_url.rstrip("/") + url
        if re.match(r"^https?://", url, re.IGNORECASE):
            hiring_org["logo"] = url
    data["hiringOrganization"] = hiring_org

    if job.work_mode == "Remote":
        data["jobLocationType"] = "TELECOMMUTE"
        countries = applicant_countries(job)
        if countries:
            data["applicantLocationRequirements"] = countries if len(countries) > 1 else countries[0]
    else:
        addresses = job_addresses(job)
        if addresses:
            places = [{"@type": "Place", "address": a} for a in addresses]
            data["jobLocation"] = places if len(places) > 1 else places[0]

    unit = SALARY_UNITS.get((job.salary_period or "").lower())
    if job.salary_visible and job.salary_min and job.currency and unit:
        value = {"@type": "QuantitativeValue", "minValue": job.salary_min, "unitText": unit}
        if job.salary_max and job.salary_max >= job.salary_min:
            value["maxValue"] = job.salary_max
        data["baseSalary"] = {"@type": "MonetaryAmount", "currency": job.currency, "value": value}
    return data


def location_advisories(job):
    """Studio advisories: recommended JobPosting information that is missing.
    Advisory only; never blocks publication, and never asks for an address
    that doesn't exist."""
    notes = []
    if not job.work_mode:
        notes.append("Choose the workplace type (on-site, hybrid or remote).")
    if job.work_mode == "Remote":
        if not applicant_countries(job):
            notes.append("Fully remote: list the countries applicants may live in, if the employer restricts them "
                         "(Google uses this for remote jobs).")
    elif job.work_mode in ("On-site", "Hybrid") or job.work_mode is None:
        primary = postal_address(job.street_address, job.city, job.address_region, job.postal_code, job.country_code)
        missing = [label for label, value in (("country", job.country_code), ("city", job.city),
                                              ("state/region", job.address_region), ("street address", job.street_address),
                                              ("postal code", job.postal_code)) if not value]
        if primary is None and not job.additional_locations:
            notes.append("No workplace address: add at least the country and city if the employer has given them.")
        elif missing:
            notes.append("Recommended for Google job search, if the employer has provided it: " + ", ".join(missing) + ".")
    if job.salary_visible and job.salary_min and job.currency and not SALARY_UNITS.get((job.salary_period or "").lower()):
        notes.append("Salary is shown but has no period (hour/day/week/month/year), so it isn't included in search markup.")
    return notes
