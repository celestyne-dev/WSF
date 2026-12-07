"""Batch D3a: partner self-service authoring with staff approval.

Partners write drafts of their OWN organization's programmes through the
partner portal. They never get a global permission and never touch the
Studio endpoints. Every write here runs the same schemas, sanitiser,
curriculum checks and import validator as a Studio save
(app/api/v1/learning.py), and then re-applies the partner limits:

* the programme always belongs to the partner's organization;
* commercial and publishing settings (access type, product, checkout,
  Lifetime, certificates, featured, status, provider) are never taken from a
  partner request or import. A new partner draft is a paid-product draft with
  no product, so it can't be published until staff link one;
* media referenced in partner content must be the organization's own
  uploads (or already on the programme), so no other record can be claimed;
* editing is allowed only while the partner is approved/active, the member
  has the content role, and the programme is an unpublished draft that is
  not under review. A published programme can't be edited by the partner at
  all (conservative workflow; staff unpublish or edit it in Studio).

Review: draft -> submitted -> approved | changes_requested -> ... Approval
records the content hash (programme export, content only). Studio can only
publish a partner-authored programme whose current content hash equals the
approved one, so nothing unreviewed can go live.
"""
import hashlib
import json

from app.extensions import db
from app.models.learning import LearningProgram
from app.models.learning_material import LearningMaterial
from app.models.media import Media
from app.models.partners import LearningProgramReview
from app.services.audit import log_action
from app.utils.responses import ApiError

EDITING_PARTNER_STATUSES = ("approved", "active")
EDITABLE_REVIEW_STATES = ("draft", "changes_requested")
# Partner-editable programme details (camelCase request keys).
DETAIL_KEYS = ("title", "subtitle", "shortDescription", "programType", "difficultyLevel", "audience", "overview",
               "learningOutcomes", "skills", "prerequisites", "durationValue", "durationUnit", "deliveryMode",
               "primaryFormat", "heroMediaId", "finalAssessment", "finalAssessmentRequired",
               "finalAssessmentPassingScore", "finalAssessmentSettings", "completionRules", "sequentialUnlock")


def _err(message, status=409, code="invalid_state", **details):
    raise ApiError(message, status, code=code, errors=details or None)


# --- content version ------------------------------------------------------------------------------

def content_hash(program):
    from app.services.program_import import export_program

    doc = export_program(program, include_answers=True)
    # D3c: everything else a partner can change and a learner can see or be
    # judged by — the export leaves these out, the approval must not.
    lessons = {}
    for module in program.modules:
        for lesson in module.lessons:
            lessons[str(lesson.id)] = {"isPreview": bool(lesson.is_preview), "transcript": lesson.transcript,
                                       "captionsUrl": lesson.captions_url, "thumbnail": lesson.thumbnail_media_id,
                                       "videoProvider": lesson.video_provider}
    materials = sorted(
        ({"id": m.id, "title": m.title, "file": m.protected_file_path, "size": m.file_size, "format": m.file_format}
         for m in LearningMaterial.query.filter_by(learning_program_id=program.id).all()), key=lambda x: x["id"])
    extra = {"completionRules": program.completion_rules, "heroMediaId": program.hero_media_id,
             "lessons": lessons, "materials": materials}
    canonical = json.dumps({"program": doc["program"], "modules": doc["modules"], "extra": extra},
                           sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def record(program, partner_id, action, actor, notes=None, digest=None):
    db.session.add(LearningProgramReview(learning_program_id=program.id, partner_id=partner_id, action=action,
                                         content_hash=digest, notes=(notes or "").strip()[:5000] or None,
                                         created_by_id=actor.id if actor else None))


# --- scoping --------------------------------------------------------------------------------------

def partner_program(partner, program_id, *, lock=False):
    query = LearningProgram.query
    if lock:
        query = query.with_for_update().populate_existing()
    program = query.filter_by(id=program_id).one_or_none()
    # Only partner-authored programmes (review_status set) are visible here:
    # a course WSF built for the organization, its drafts and answer keys
    # stay in Studio. Another organization's programme is never revealed.
    if program is None or program.provider_organization_id != partner.organization_id \
            or program.review_status is None:
        raise ApiError("Not found.", 404, code="not_found")
    return program


def _require_editing_partner(partner):
    if partner.status not in EDITING_PARTNER_STATUSES:
        _err("Your organization can't edit courses while its partnership is "
             f"{partner.status}.", 403, "partner_not_editing")


def require_editable(partner, program):
    _require_editing_partner(partner)
    if program.status == "published":
        _err("A published course can't be edited here. Ask WSF to open a revision.", 409, "published_locked")
    if program.review_status not in EDITABLE_REVIEW_STATES:
        _err("This course is with WSF for review. Withdraw it to make changes.", 409, "locked_for_review")


def _media_ids(value, out, paths):
    if isinstance(value, dict):
        media = value.get("media")
        if isinstance(media, dict):
            if isinstance(media.get("id"), int):
                out.add(media["id"])
            path = media.get("mediaPath") or media.get("media_path")
            if isinstance(path, str) and path:
                paths.add(path)
        for v in value.values():
            _media_ids(v, out, paths)
    elif isinstance(value, list):
        for v in value:
            _media_ids(v, out, paths)
    return out


def program_media_ids(program):
    """Media records the programme references: by id, and by a stored path
    that is some Media record's public URL (so citing another organization's
    upload by path alone is caught too)."""
    ids, paths = set(), set()
    _media_ids(program.overview or [], ids, paths)
    if program.hero_media_id:
        ids.add(program.hero_media_id)
    for module in program.modules:
        _media_ids(module.assessment or {}, ids, paths)
        for lesson in module.lessons:
            _media_ids(lesson.content or [], ids, paths)
    if paths:
        ids |= {m.id for m in Media.query.filter(Media.public_url.in_(paths)).with_entities(Media.id)}
    return ids


def check_media_ownership(partner, program, before_ids):
    """Every media id now referenced must be the organization's own upload,
    or one the programme already used before this partner save."""
    new = program_media_ids(program) - set(before_ids)
    if not new:
        return
    owned = {m.id for m in Media.query.filter(Media.id.in_(new), Media.organization_id == partner.organization_id)}
    if new - owned:
        db.session.rollback()
        _err("Use images uploaded to your organization's media.", 422, "media_not_owned",
             mediaIds=sorted(new - owned))


def _lock_commercial_fields(program, partner):
    """Whatever the request or import said: the organization, and WSF's
    commercial and publishing settings for a partner draft."""
    program.provider_organization_id = partner.organization_id
    program.access_type = "product"
    program.product = None
    program.checkout_mode = "account"
    program.lifetime_access = "default"
    program.featured = False
    program.certificate_enabled = False
    program.external_url = None
    program.status = "draft"


# --- partner writes -------------------------------------------------------------------------------

def _apply_details(program, raw):
    """Apply only the partner-editable keys present in `raw`, validated by
    the Studio schema and sanitiser."""
    from app.api.v1 import learning as studio

    unknown = sorted(set(raw) - set(DETAIL_KEYS) - {"expectedUpdatedAt"})
    if unknown:
        _err(f"These fields are managed by WSF: {', '.join(unknown)}.", 422, "field_not_allowed", fields=unknown)
    payload = {k: raw[k] for k in DETAIL_KEYS if k in raw}
    payload.setdefault("title", program.title)
    data = studio.LearningProgramInputSchema().load(payload)
    present = set(payload)
    simple = {"title": "title", "subtitle": "subtitle", "shortDescription": "short_description",
              "programType": "program_type", "difficultyLevel": "difficulty_level", "audience": "audience",
              "prerequisites": "prerequisites", "durationValue": "duration_value", "durationUnit": "duration_unit",
              "deliveryMode": "delivery_mode", "primaryFormat": "primary_format"}
    for key, attr in simple.items():
        if key in present:
            setattr(program, attr, data.get(attr))
    if "overview" in present:
        program.overview = studio.sanitize_editor_blocks(data.get("overview", []), "Overview")
    if "learningOutcomes" in present:
        program.learning_outcomes = [o.strip() for o in data.get("learning_outcomes", []) if o and o.strip()]
    if "skills" in present:
        program.skills = [k.strip() for k in data.get("skills", []) if k and k.strip()]
    if "heroMediaId" in present:
        program.hero_media_id = studio._existing_media_id(data.get("hero_media_id"), "heroMediaId", "Cover image")
    if present & {"finalAssessment", "finalAssessmentRequired", "finalAssessmentPassingScore",
                  "finalAssessmentSettings"}:
        studio._apply_final_assessment(program, data)
    if present & {"completionRules", "sequentialUnlock"}:
        # A partner proposes rules for NEW learners only. Moving unfinished
        # learners onto changed rules can complete (and certify) them, so
        # that choice stays with WSF staff in Studio.
        data.pop("completion_rules_apply_to", None)
        studio._apply_completion_rules(program, data)


def create_draft(partner, raw, actor):
    from app.api.v1 import learning as studio
    from app.services.slugs import generate_unique_slug

    _require_editing_partner(partner)
    program = LearningProgram(title=(raw.get("title") or "").strip()[:200] if isinstance(raw.get("title"), str)
                              else "", overview=[], review_status="draft")
    if not program.title:
        _err("Give the course a title.", 422, "validation_error")
    _apply_details(program, raw)
    program.slug = generate_unique_slug(LearningProgram, program.title)
    if program.slug in studio.RESERVED_LEARNING_SLUGS:
        program.slug = generate_unique_slug(LearningProgram, f"{program.title} course")
    _lock_commercial_fields(program, partner)
    db.session.add(program)
    db.session.flush()
    check_media_ownership(partner, program, set())
    record(program, partner.id, "created", actor)
    db.session.commit()
    log_action(actor, "partner_program.created", "LearningProgram", program.id, {"partnerId": partner.id})
    return program


def update_details(partner, program_id, raw, actor):
    from app.services.edit_conflicts import check_version, pop_expected_version

    program = partner_program(partner, program_id, lock=True)
    require_editable(partner, program)
    raw = dict(raw)
    check_version(program, pop_expected_version(raw), "This course")
    before = program_media_ids(program)
    _apply_details(program, raw)
    _lock_commercial_fields(program, partner)
    check_media_ownership(partner, program, before)
    db.session.commit()
    log_action(actor, "partner_program.updated", "LearningProgram", program.id, {"partnerId": partner.id})
    return program


def save_curriculum(partner, program_id, payload, actor):
    from app.api.v1 import learning as studio
    from app.schemas.learning import LearningCurriculumInputSchema
    from app.services.curriculum_version import check_curriculum_version

    program = partner_program(partner, program_id, lock=True)
    require_editable(partner, program)
    before = program_media_ids(program)
    check_curriculum_version(program, payload)
    studio._apply_curriculum(program, LearningCurriculumInputSchema().load(payload))
    db.session.flush()
    check_media_ownership(partner, program, before)
    db.session.commit()
    log_action(actor, "partner_program.curriculum_update", "LearningProgram", program.id, {"partnerId": partner.id})
    return program


def import_draft(partner, document, actor):
    """A new draft from the WSF course JSON, through the same validator and
    builder as Studio; organization and commercial settings in the document
    are ignored."""
    from app.api.v1 import learning as studio

    _require_editing_partner(partner)
    rules = None
    if isinstance(document, dict) and isinstance(document.get("program"), dict):
        program_meta = dict(document["program"])
        # D3c: Studio import ignores completion rules (staff set them after
        # import); a partner import carries them into the draft instead of
        # dropping them — validated exactly like a details save.
        rules = program_meta.pop("completionRules", None)
        program_meta.pop("completionRulesApplyTo", None)
        for key in ("providerOrganizationSlug", "accessType", "productSlug", "checkoutMode", "lifetimeAccess",
                    "featured", "certificateEnabled", "status", "externalUrl", "registrationRequired"):
            program_meta.pop(key, None)
        document = {**document, "program": program_meta}
    result, normalized, summary = studio._validate_new_import(document)
    if result.errors:
        raise ApiError(f"{len(result.errors)} problem(s) to fix before importing; nothing was created.", 422,
                       code="import_invalid", errors=studio._result_payload(result, summary))
    program = studio._build_imported_program(normalized)
    _lock_commercial_fields(program, partner)
    program.review_status = "draft"
    if rules is not None:
        if not isinstance(rules, dict):
            db.session.rollback()
            _err('"completionRules" must be an object.', 422, "import_invalid")
        try:
            studio._apply_completion_rules(program, {"completion_rules": rules})
        except ApiError:
            db.session.rollback()
            raise
    db.session.flush()
    check_media_ownership(partner, program, set())
    record(program, partner.id, "created", actor, notes="Imported")
    db.session.commit()
    log_action(actor, "partner_program.imported", "LearningProgram", program.id, {"partnerId": partner.id})
    return program, studio._result_payload(result, summary)


def submit(partner, program_id, actor, notes=None):
    program = partner_program(partner, program_id, lock=True)
    require_editable(partner, program)
    program.review_status = "submitted"
    program.approved_content_hash = None
    record(program, partner.id, "submitted", actor, notes, content_hash(program))
    db.session.commit()
    log_action(actor, "partner_program.submitted", "LearningProgram", program.id, {"partnerId": partner.id})
    return program


def withdraw(partner, program_id, actor):
    program = partner_program(partner, program_id, lock=True)
    _require_editing_partner(partner)
    if program.review_status != "submitted":
        _err("Only a course waiting for review can be withdrawn.")
    program.review_status = "draft"
    record(program, partner.id, "withdrawn", actor)
    db.session.commit()
    return program


def upload_media(partner, file, actor, alt_text=None):
    from app.services.media import MediaService

    _require_editing_partner(partner)
    media = MediaService().save(file, uploaded_by=actor, alt_text=alt_text, strict=True)
    media.organization_id = partner.organization_id
    db.session.commit()
    log_action(actor, "partner_media.uploaded", "Media", media.id, {"partnerId": partner.id})
    return media


def upload_material(partner, program_id, file, title, actor):
    from app.services.learning_materials import save_material_upload

    program = partner_program(partner, program_id)
    require_editable(partner, program)
    material = save_material_upload(program, file, title, actor)
    db.session.commit()
    log_action(actor, "partner_material.uploaded", "learning_material", material.id, {"partnerId": partner.id})
    return material


def _partner_material(partner, program_id, material_id):
    program = partner_program(partner, program_id, lock=True)
    require_editable(partner, program)
    material = db.session.get(LearningMaterial, material_id)
    if material is None or material.learning_program_id != program.id:
        raise ApiError("Material not found.", 404, code="not_found")
    return program, material


def rename_material(partner, program_id, material_id, title, actor):
    """D3c: display title only. The id, the stored file and every lesson
    block that places it are unchanged."""
    _, material = _partner_material(partner, program_id, material_id)
    title = (title or "").strip()
    if not title:
        _err("A title is required.", 422, "validation_error")
    material.title = title[:200]
    db.session.commit()
    log_action(actor, "partner_material.renamed", "learning_material", material.id, {"partnerId": partner.id})
    return material


def delete_material(partner, program_id, material_id, actor):
    """D3c: only an unplaced material on the partner's own editable draft."""
    from app.services.learning_materials import material_in_use, remove_material_file

    _, material = _partner_material(partner, program_id, material_id)
    lessons = material_in_use(material)
    if lessons:
        db.session.rollback()
        _err("This material is still placed in: " + ", ".join(f'"{lesson.title}"' for lesson in lessons[:5])
             + ". Remove it from those lessons first.", 409, "in_use")
    path = material.protected_file_path
    db.session.delete(material)
    db.session.commit()
    log_action(actor, "partner_material.deleted", "learning_material", material_id, {"partnerId": partner.id})
    remove_material_file(path)
    return {"deleted": True}


def _partner_media(partner, media_id):
    media = db.session.get(Media, media_id)
    if media is None or media.organization_id != partner.organization_id:
        # Another organization's (or a WSF) record: indistinguishable from none.
        raise ApiError("Media not found.", 404, code="not_found")
    return media


def update_media(partner, media_id, raw, actor):
    """D3c: the descriptive fields only (alt text, caption). The record id,
    stored files and every reference to it are unchanged."""
    _require_editing_partner(partner)
    media = _partner_media(partner, media_id)
    raw = raw if isinstance(raw, dict) else {}
    unknown = set(raw) - {"altText", "alt_text", "caption"}
    if unknown:
        _err("Only the alt text and caption can be changed here.", 422, "field_not_allowed", fields=sorted(unknown))
    for key, attr, limit in (("altText", "alt_text", 255), ("alt_text", "alt_text", 255), ("caption", "caption", 500)):
        if key in raw:
            value = raw[key]
            if value is not None and not isinstance(value, str):
                _err(f"{key} must be text.", 422, "validation_error")
            value = (value or "").strip()
            if len(value) > limit:
                _err(f"{key} is too long (max {limit}).", 422, "validation_error")
            setattr(media, attr, value or None)
    db.session.commit()
    log_action(actor, "partner_media.updated", "Media", media.id, {"partnerId": partner.id})
    return media


def delete_media(partner, media_id, actor):
    """D3c: an unused upload of the partner's own organization. Reuses the
    Media Library delete (row lock, every-reference check, files removed
    only after commit). Where it is used is NOT described to the partner —
    the referencing record may be WSF's or another organization's."""
    from app.services.media import MediaService

    _require_editing_partner(partner)
    media = _partner_media(partner, media_id)
    try:
        MediaService().delete(media)
    except ApiError as exc:
        if getattr(exc, "code", None) == "media_in_use":
            _err("This image is still used in a course or page, so it can't be deleted. "
                 "Remove it from your course first, or ask WSF.", 409, "media_in_use")
        raise
    log_action(actor, "partner_media.deleted", "Media", media_id, {"partnerId": partner.id})
    return {"deleted": True}


# --- staff review ---------------------------------------------------------------------------------

def _staff_program(program_id):
    program = LearningProgram.query.with_for_update().populate_existing().filter_by(id=program_id).one_or_none()
    if program is None or program.review_status is None:
        raise ApiError("Partner course not found.", 404, code="not_found")
    return program


def _partner_id_for(program):
    from app.services.partners import partner_for_organization

    partner = partner_for_organization(program.provider_organization_id)
    return partner.id if partner else None


def approve(program_id, actor, notes=None):
    """Explicit quality approval of the CURRENT content version."""
    program = _staff_program(program_id)
    if program.review_status != "submitted":
        _err("Only a submitted course can be approved.")
    digest = content_hash(program)
    program.review_status = "approved"
    program.approved_content_hash = digest
    record(program, _partner_id_for(program), "approved", actor, notes, digest)
    db.session.commit()
    log_action(actor, "partner_program.approved", "LearningProgram", program.id, {"contentHash": digest})
    return program


def request_changes(program_id, actor, notes):
    if not (notes or "").strip():
        _err("Say what needs to change.", 422, "validation_error")
    program = _staff_program(program_id)
    if program.status == "published":
        _err("Unpublish the course first; a live course is never opened for partner edits.", 409,
             "published_locked")
    # "published" here means a course WSF has since unpublished: sending it
    # back reopens it for a partner revision, which needs review again.
    if program.review_status not in ("submitted", "approved", "published"):
        _err("Only a submitted, approved or unpublished course can be sent back.")
    program.review_status = "changes_requested"
    program.approved_content_hash = None
    record(program, _partner_id_for(program), "changes_requested", actor, notes, content_hash(program))
    db.session.commit()
    log_action(actor, "partner_program.changes_requested", "LearningProgram", program.id)
    return program


def publish_blocker(program):
    """Studio calls this when a programme is about to become published.
    None = fine. Only partner-authored programmes (review_status set) are
    gated; WSF-owned programmes keep their existing workflow."""
    if program.review_status is None:
        return None
    if program.review_status not in ("approved", "published"):
        return "A partner course must be approved by WSF before it is published."
    if program.approved_content_hash != content_hash(program):
        return "The course changed after it was approved. Review and approve the current version first."
    return None


def mark_published(program, actor):
    """Called after the Studio save applied its fields. The gate already
    matched the approved hash before the save; the Studio form round-trip
    may re-normalise content (or staff may correct it while publishing), so
    the version actually published is recorded and becomes the approved one:
    staff publishing it is WSF's sign-off on exactly that version."""
    if program.review_status in ("approved", "published"):
        digest = content_hash(program)
        program.review_status = "published"
        program.approved_content_hash = digest
        record(program, _partner_id_for(program), "published", actor, None, digest)


STAFF_ACTIONS = ("approved", "changes_requested", "published")


def review_payload(program, detail=False, for_partner=False):
    reviews = LearningProgramReview.query.filter_by(learning_program_id=program.id) \
        .order_by(LearningProgramReview.id).all()
    last_submit = next((r for r in reversed(reviews) if r.action == "submitted"), None)
    payload = {
        "id": program.id, "title": program.title, "slug": program.slug, "status": program.status,
        "reviewStatus": program.review_status, "updatedAt": program.updated_at.isoformat() if program.updated_at else None,
        "submittedAt": last_submit.created_at.isoformat() if last_submit else None,
        "submittedBy": last_submit.created_by.full_name if last_submit and last_submit.created_by else None,
        "approvedVersionIsCurrent": bool(program.approved_content_hash)
        and program.approved_content_hash == content_hash(program),
        "moduleCount": len(program.modules),
        "lessonCount": sum(len(m.lessons) for m in program.modules),
    }
    if detail:
        payload["history"] = [{
            "action": r.action, "notes": r.notes, "contentHash": r.content_hash,
            # Partners see "WSF" for staff decisions, never a staff member's name.
            "by": ("WSF" if for_partner and r.action in STAFF_ACTIONS
                   else (r.created_by.full_name if r.created_by else None)),
            "at": r.created_at.isoformat() if r.created_at else None,
        } for r in reviews]
    return payload
