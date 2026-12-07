"""Batch D6b: sponsored learning (see app/models/sponsorships.py and
SPONSORED_LEARNING.md).

Rules enforced here:
* Activation needs the agreement reference, approved disclosure text, a
  label that fits the model, a sponsor that isn't archived, and dates in
  order. Approved public content is frozen once active; only the end date
  and the reporting permission can still change.
* `full_access` only describes a course that is already free on WSF: it
  never makes a paid course free.
* `subsidised_access` may link an existing discount code, limited to the
  sponsored courses. That code then works only while a linked sponsorship
  is live and `sponsoredDiscounts` is on (enforced in discounts.evaluate).
* A sponsorship is shown publicly only while live. When it ends (by date
  or by staff), it disappears from public pages; its record, its report
  and every learner's access and completion stay exactly as they were.
* Reports are aggregate: counts from 1 to SMALL_GROUP - 1 are withheld.
"""
import datetime as dt

from sqlalchemy import case, func

from app.extensions import db
from app.models.commerce import Sponsor
from app.models.learning import LearningPath, LearningPathProgram, LearningProgram
from app.models.learning_enrollment import LearningEnrollment
from app.models.media import Media
from app.models.sponsorships import (LABELS_BY_MODEL, SPONSORSHIP_MODELS, SPONSORSHIP_TRANSITIONS,
                                     ProgramSponsorship)
from app.utils.responses import ApiError

SMALL_GROUP = 5
FROZEN_WHEN_ACTIVE = ("sponsorId", "target", "reference", "sponsorshipModel", "acknowledgementLabel",
                      "acknowledgementText", "disclosureText", "logoMediaId", "startsOn", "termsSummary",
                      "accessArrangement", "discountCodeId")


def _err(message, status=422, code="validation_error", **details):
    raise ApiError(message, status, code=code, errors=details or None)


def _today():
    return dt.datetime.now(dt.timezone.utc).date()


def _now():
    return dt.datetime.now(dt.timezone.utc)


# ---------------------------------------------------------------- liveness

def is_live(sponsorship, today=None):
    """Shown publicly, and its linked code usable, only while this holds."""
    today = today or _today()
    if sponsorship.status != "active":
        return False
    if sponsorship.starts_on and sponsorship.starts_on > today:
        return False
    if sponsorship.ends_on and sponsorship.ends_on < today:
        return False
    sponsor = sponsorship.sponsor
    return sponsor is not None and sponsor.status == "active"


def display_state(sponsorship, today=None):
    today = today or _today()
    if sponsorship.status != "active":
        return sponsorship.status
    if sponsorship.starts_on and sponsorship.starts_on > today:
        return "scheduled"
    if sponsorship.ends_on and sponsorship.ends_on < today:
        return "expired"
    if sponsorship.sponsor is None or sponsorship.sponsor.status != "active":
        return "sponsor_inactive"
    return "live"


# ---------------------------------------------------------------- targets

def target_programs(sponsorship):
    if sponsorship.learning_program_id:
        return [sponsorship.program] if sponsorship.program else []
    rows = LearningPathProgram.query.filter_by(learning_path_id=sponsorship.learning_path_id).all()
    ids = [r.learning_program_id for r in rows]
    return LearningProgram.query.filter(LearningProgram.id.in_(ids)).all() if ids else []


def _resolve_target(raw):
    if not isinstance(raw, dict) or raw.get("type") not in ("program", "path"):
        _err("Choose a learning programme or a learning path.", target=["Required."])
    try:
        target_id = int(raw.get("id"))
    except (TypeError, ValueError):
        _err("Choose a learning programme or a learning path.", target=["Required."])
    model = LearningProgram if raw["type"] == "program" else LearningPath
    item = db.session.get(model, target_id)
    if item is None:
        _err("That programme or path doesn't exist.", 404, "not_found")
    return raw["type"], item


# ---------------------------------------------------------------- validation

def _logo_problem(media, sponsor):
    if media is None:
        return None
    if not (media.mime_type or "").startswith("image/"):
        return "The logo must be an image."
    # WSF media, or the sponsor's own organisation's media; never another
    # organisation's private partner media.
    if media.organization_id is not None and (sponsor is None or media.organization_id != sponsor.organization_id):
        return "That image belongs to another organisation."
    return None


def _code_problem(code, sponsorship):
    """A linked code must be limited to the sponsored courses."""
    if code is None:
        return None
    if sponsorship.sponsorship_model != "subsidised_access":
        return "Only a subsidised-access sponsorship can have a discount code."
    if code.scope != "selected" or not code.targets:
        return "A sponsored code must be limited to the sponsored courses (not every item)."
    allowed = {p.id for p in target_programs(sponsorship)}
    if any(t.target_type != "course" or t.target_id not in allowed for t in code.targets):
        return "A sponsored code can only target the sponsored courses."
    return None


def activation_problems(s):
    problems = []
    if not (s.reference or "").strip():
        problems.append("Enter the sponsorship agreement's reference.")
    if not (s.disclosure_text or "").strip():
        problems.append("Enter the approved disclosure text.")
    if s.acknowledgement_label not in LABELS_BY_MODEL.get(s.sponsorship_model, ()):
        problems.append(f'"{s.acknowledgement_label}" doesn\'t fit this kind of sponsorship.')
    if s.sponsor is None or s.sponsor.status == "archived":
        problems.append("The sponsor is archived.")
    if s.ends_on and s.ends_on < _today():
        problems.append("The end date has passed.")
    programs = target_programs(s)
    if not programs:
        problems.append("The sponsored path has no courses.")
    if s.sponsorship_model == "full_access" and any(p.access_type != "free" for p in programs):
        problems.append("Full sponsored access only describes a course that is already free. Change the course's "
                        "access in its own settings, or choose subsidised access.")
    logo = _logo_problem(s.logo, s.sponsor)
    if logo:
        problems.append(logo)
    code = _code_problem(s.discount_code, s)
    if code:
        problems.append(code)
    return problems


# ---------------------------------------------------------------- staff actions

def _apply(s, data, actor, creating):
    if "sponsorId" in data or creating:
        sponsor = db.session.get(Sponsor, data.get("sponsorId")) if data.get("sponsorId") else None
        if sponsor is None:
            _err("Choose a sponsor.", sponsorId=["Required."])
        s.sponsor = sponsor
    if "target" in data or creating:
        kind, item = _resolve_target(data.get("target"))
        s.learning_program_id = item.id if kind == "program" else None
        s.learning_path_id = item.id if kind == "path" else None
        s.program = item if kind == "program" else None
        s.path = item if kind == "path" else None
    for key, attr, limit in (("reference", "reference", 120), ("acknowledgementText", "acknowledgement_text", 500),
                             ("disclosureText", "disclosure_text", 1000), ("termsSummary", "terms_summary", 5000),
                             ("accessArrangement", "access_arrangement", 5000)):
        if key in data:
            value = data[key]
            if value is not None and not isinstance(value, str):
                _err(f"{key} must be text.", **{key: ["Must be text."]})
            value = (value or "").strip() or None
            if value and len(value) > limit:
                _err(f"{key} is too long (max {limit}).", **{key: [f"Max {limit} characters."]})
            setattr(s, attr, value)
    if creating and not s.reference:
        _err("Enter the sponsorship agreement's reference.", reference=["Required."])
    if "sponsorshipModel" in data or creating:
        if data.get("sponsorshipModel") not in SPONSORSHIP_MODELS:
            _err("Choose what kind of sponsorship this is.", sponsorshipModel=["Required."])
        s.sponsorship_model = data["sponsorshipModel"]
    if "acknowledgementLabel" in data or creating:
        label = data.get("acknowledgementLabel") or LABELS_BY_MODEL[s.sponsorship_model][0]
        if label not in LABELS_BY_MODEL[s.sponsorship_model]:
            _err(f'"{label}" doesn\'t fit this kind of sponsorship.', acknowledgementLabel=["Not allowed."])
        s.acknowledgement_label = label
    for key, attr in (("startsOn", "starts_on"), ("endsOn", "ends_on")):
        if key in data:
            raw = data[key]
            try:
                setattr(s, attr, dt.date.fromisoformat(raw) if raw else None)
            except (TypeError, ValueError):
                _err("Use a date like 2027-01-31.", **{key: ["Invalid date."]})
    if s.starts_on and s.ends_on and s.ends_on < s.starts_on:
        _err("The end date can't be before the start date.", endsOn=["Before the start date."])
    if "logoMediaId" in data:
        media = db.session.get(Media, data["logoMediaId"]) if data["logoMediaId"] else None
        if data["logoMediaId"] and media is None:
            _err("That image doesn't exist.", logoMediaId=["Not found."])
        problem = _logo_problem(media, s.sponsor)
        if problem:
            _err(problem, logoMediaId=[problem])
        s.logo_media_id = media.id if media else None
        s.logo = media
    if "discountCodeId" in data:
        from app.models.discounts import DiscountCode

        if data["discountCodeId"] and not actor.has_permission("finance.manage"):
            _err("Only finance staff can link a discount code.", 403, "forbidden")
        code = db.session.get(DiscountCode, data["discountCodeId"]) if data["discountCodeId"] else None
        if data["discountCodeId"] and code is None:
            _err("That discount code doesn't exist.", discountCodeId=["Not found."])
        problem = _code_problem(code, s)
        if problem:
            _err(problem, discountCodeId=[problem])
        s.discount_code_id = code.id if code else None
        s.discount_code = code
    elif s.discount_code is not None:
        problem = _code_problem(s.discount_code, s)
        if problem:
            _err(problem, discountCodeId=[problem])
    if "reportingPermitted" in data:
        if not isinstance(data["reportingPermitted"], bool):
            _err("reportingPermitted must be true or false.")
        s.reporting_permitted = data["reportingPermitted"]


def create_sponsorship(data, actor):
    if not isinstance(data, dict):
        _err("Send an object.")
    s = ProgramSponsorship(status="draft", created_by_id=actor.id)
    _apply(s, data, actor, creating=True)
    db.session.add(s)
    db.session.flush()
    return s


def update_sponsorship(s, data, actor):
    if not isinstance(data, dict):
        _err("Send an object.")
    if s.status in ("ended", "withdrawn"):
        _err("An ended sponsorship can't be changed; its record is kept as it was.", 409, "sponsorship_closed")
    if s.status == "active":
        frozen = sorted(k for k in data if k in FROZEN_WHEN_ACTIVE)
        if frozen:
            _err("An active sponsorship's approved details can't be changed. End it and create a new one.",
                 409, "sponsorship_frozen", fields=frozen)
    _apply(s, data, actor, creating=False)
    return s


def change_status(s, to, actor, reason=None):
    if to not in SPONSORSHIP_TRANSITIONS.get(s.status, ()):
        _err(f"A {s.status} sponsorship can't become {to}.", 409, "invalid_transition")
    reason = (reason or "").strip() if isinstance(reason, str) else ""
    if to == "active":
        problems = activation_problems(s)
        if problems:
            _err("This sponsorship isn't ready to activate.", 422, "sponsorship_incomplete", problems=problems)
        s.activated_by_id = actor.id
        s.activated_at = _now()
    else:
        if not reason:
            _err("Give a reason.", reason=["Required."])
        s.end_reason = reason[:500]
        s.ended_at = _now()
    s.status = to
    return s


def lock_sponsorship(sponsorship_id):
    s = db.session.query(ProgramSponsorship).filter_by(id=sponsorship_id).with_for_update().first()
    if s is None:
        _err("Sponsorship not found.", 404, "not_found")
    return s


# ---------------------------------------------------------------- discount gate

def sponsored_code_refusal(code, today=None):
    """None if `code` may be used now, else (message, error code). Codes not
    linked to any sponsorship are unaffected."""
    linked = ProgramSponsorship.query.filter_by(discount_code_id=code.id).all()
    if not linked:
        return None
    from app.services.commerce_activation import is_enabled

    if not is_enabled("sponsoredDiscounts"):
        return "Sponsored codes aren't available right now.", "sponsored_discounts_disabled"
    if not any(is_live(s, today) for s in linked):
        return "This sponsored offer isn't running now.", "sponsorship_inactive"
    return None


# ---------------------------------------------------------------- public

def _logo(s):
    media = s.logo or (s.sponsor.logo if s.sponsor else None) or (
        s.sponsor.organization.logo if s.sponsor and s.sponsor.organization else None)
    if media is None or not (media.mime_type or "").startswith("image/"):
        return None
    if media.organization_id is not None and media.organization_id != s.sponsor.organization_id:
        return None
    return {"url": media.public_url, "alt": media.alt_text or f"{s.sponsor.resolved_public_name} logo"}


def public_payload(s):
    sponsor = s.sponsor
    return {
        "label": s.acknowledgement_label,
        "sponsorName": sponsor.resolved_public_name,
        "sponsorUrl": sponsor.sponsor_url or None,
        "logo": _logo(s),
        "acknowledgement": s.acknowledgement_text,
        "disclosure": s.disclosure_text,
    }


def live_for_programs(program_ids, today=None):
    """{program_id: [public payload, ...]} for directly sponsored programmes."""
    if not program_ids:
        return {}
    rows = ProgramSponsorship.query.filter(ProgramSponsorship.learning_program_id.in_(program_ids),
                                           ProgramSponsorship.status == "active").all()
    out = {}
    for s in rows:
        if is_live(s, today):
            out.setdefault(s.learning_program_id, []).append(public_payload(s))
    return out


def live_for_path(path_id, today=None):
    rows = ProgramSponsorship.query.filter_by(learning_path_id=path_id, status="active").all()
    return [public_payload(s) for s in rows if is_live(s, today)]


# ---------------------------------------------------------------- reporting

def _withhold(n):
    n = int(n or 0)
    return None if 0 < n < SMALL_GROUP else n


def sponsorship_report(s, today=None):
    """Aggregate counts for the sponsorship window, per programme and in
    total. No learner rows, names or emails; small counts withheld; nothing
    about prices, partner agreements or other WSF sales."""
    today = today or _today()
    start = dt.datetime.combine(s.starts_on or (s.activated_at.date() if s.activated_at else today),
                                dt.time.min, tzinfo=dt.timezone.utc)
    last_day = s.ends_on or today
    if s.ended_at and s.ended_at.date() < last_day:
        last_day = s.ended_at.date()
    end = dt.datetime.combine(last_day + dt.timedelta(days=1), dt.time.min, tzinfo=dt.timezone.utc)
    programs = target_programs(s)
    ids = [p.id for p in programs]
    counts = {}
    if ids:
        window = (LearningEnrollment.enrolled_at >= start) & (LearningEnrollment.enrolled_at < end)
        rows = db.session.query(
            LearningEnrollment.learning_program_id,
            func.count(LearningEnrollment.id),
            func.sum(case((LearningEnrollment.completed_at.isnot(None), 1), else_=0)),
            func.sum(case(((LearningEnrollment.status == "active") & LearningEnrollment.completed_at.is_(None), 1),
                          else_=0)),
            func.sum(case((LearningEnrollment.last_accessed_at >= start, 1), else_=0)),
        ).filter(LearningEnrollment.learning_program_id.in_(ids), window) \
            .group_by(LearningEnrollment.learning_program_id).all()
        counts = {pid: (int(a or 0), int(b or 0), int(c or 0), int(d or 0)) for pid, a, b, c, d in rows}

    def row(enrolled, completed, in_progress, engaged):
        rate = (completed * 100) // enrolled if enrolled >= SMALL_GROUP else None
        return {"enrolled": _withhold(enrolled), "completed": _withhold(completed),
                "inProgress": _withhold(in_progress), "engaged": _withhold(engaged), "completionRate": rate,
                "suppressed": any(0 < n < SMALL_GROUP for n in (enrolled, completed, in_progress, engaged))}

    per = []
    totals = [0, 0, 0, 0]
    for p in sorted(programs, key=lambda x: x.title):
        c = counts.get(p.id, (0, 0, 0, 0))
        totals = [a + b for a, b in zip(totals, c)]
        per.append({"programId": p.id, "title": p.title, **row(*c)})
    report = {
        "period": {"from": start.date().isoformat(), "to": last_day.isoformat()},
        "programs": per,
        "total": row(*totals),
        "smallGroupThreshold": SMALL_GROUP,
        "sponsoredCode": None,
    }
    if s.discount_code_id:
        from app.models.discounts import DiscountRedemption

        used = DiscountRedemption.query.filter(DiscountRedemption.discount_code_id == s.discount_code_id,
                                               DiscountRedemption.status == "redeemed").count()
        report["sponsoredCode"] = {"redemptions": _withhold(used)}
    return report


# ---------------------------------------------------------------- payloads

def admin_payload(s):
    target = ({"type": "program", "id": s.learning_program_id, "title": s.program.title if s.program else None,
               "slug": s.program.slug if s.program else None} if s.learning_program_id else
              {"type": "path", "id": s.learning_path_id, "title": s.path.title if s.path else None,
               "slug": s.path.slug if s.path else None})
    return {
        "id": s.id,
        "sponsor": {"id": s.sponsor_id, "name": s.sponsor.resolved_public_name if s.sponsor else None,
                    "campaignName": s.sponsor.campaign_name if s.sponsor else None,
                    "status": s.sponsor.status if s.sponsor else None},
        "target": target,
        "reference": s.reference,
        "status": s.status,
        "state": display_state(s),
        "sponsorshipModel": s.sponsorship_model,
        "acknowledgementLabel": s.acknowledgement_label,
        "allowedLabels": list(LABELS_BY_MODEL.get(s.sponsorship_model, ())),
        "acknowledgementText": s.acknowledgement_text,
        "disclosureText": s.disclosure_text,
        "logoMediaId": s.logo_media_id,
        "logoUrl": s.logo.public_url if s.logo else None,
        "startsOn": s.starts_on.isoformat() if s.starts_on else None,
        "endsOn": s.ends_on.isoformat() if s.ends_on else None,
        "termsSummary": s.terms_summary,
        "accessArrangement": s.access_arrangement,
        "discountCode": ({"id": s.discount_code.id, "code": s.discount_code.code, "label": s.discount_code.label}
                         if s.discount_code else None),
        "reportingPermitted": s.reporting_permitted,
        "endReason": s.end_reason,
        "activatedAt": s.activated_at.isoformat() if s.activated_at else None,
        "endedAt": s.ended_at.isoformat() if s.ended_at else None,
        "createdAt": s.created_at.isoformat() if s.created_at else None,
        "problems": activation_problems(s) if s.status == "draft" else [],
    }
