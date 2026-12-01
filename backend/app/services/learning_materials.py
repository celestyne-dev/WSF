"""Learning expansion Phase 4: protected learning materials.

Storage, validation and containment are the protected-Resource pipeline,
reused rather than re-implemented (app/services/resource_downloads.py):
save_protected_upload() validates type/size/content and writes a fresh
UUID name into PROTECTED_MEDIA_ROOT; resolve_real_protected_path() is the
only way a stored name becomes a real path. Learning materials accept the
document formats only (no ZIP).

Access (who may get a download link), evaluated for a specific lesson:
  * the Program is published and the material belongs to it;
  * the lesson's content holds a `material` block for it;
  * then EITHER the block is marked public AND the lesson is open to
    anyone (a public course, or a free-preview lesson);
  * OR the viewer is signed in with an active, non-withdrawn enrollment
    whose curriculum access holds (curriculum_access_state: Circle,
    purchase or Lifetime entitlement as the course requires);
  * OR the viewer manages Learning (Studio preview).
Redemption re-checks the same rule for the token's user (and the public
flag for anonymous tokens), so a refund, withdrawal or unpublish stops an
unused link within its 10-minute life.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models.learning_material import LearningMaterial, LearningMaterialToken
from app.services.learning_access import curriculum_access_state, lesson_is_open_preview, lessons_are_public
from app.utils.responses import ApiError

MATERIAL_EXTENSIONS = ("pdf", "docx", "xlsx", "pptx")
_GENERIC = "This download link is invalid or has expired."


def _hash(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def material_blocks(lesson):
    return [b for b in (lesson.content or []) if isinstance(b, dict) and b.get("type") == "material"]


def placed_block(lesson, material_id):
    return next((b for b in material_blocks(lesson) if b.get("materialId") == material_id), None)


def material_in_use(material):
    """Lessons (any program, defensively) whose content places this material."""
    from app.models.learning import LearningLesson, LearningModule

    lessons = (LearningLesson.query.join(LearningModule)
               .filter(LearningModule.learning_program_id == material.learning_program_id).all())
    return [lesson for lesson in lessons if placed_block(lesson, material.id) is not None]


def _manager(user):
    return bool(user) and user.is_active and user.has_permission("learning.manage")


def viewer_may_download(lesson, material, user):
    """(allowed: bool, reason: str|None). The single rule for issue and redemption."""
    from app.models.learning_enrollment import LearningEnrollment

    program = lesson.module.program if lesson is not None and lesson.module is not None else None
    if program is None or material is None or material.learning_program_id != program.id:
        return False, "not_found"
    block = placed_block(lesson, material.id)
    if block is None:
        return False, "not_found"
    if _manager(user):
        return True, None
    if program.status != "published" or program.access_type == "external":
        return False, "not_found"
    if block.get("public") is True and (lessons_are_public(program) or lesson_is_open_preview(lesson)):
        return True, None
    if not user or not user.is_active or user.must_change_password:
        return False, "sign_in_required"
    enrollment = LearningEnrollment.query.filter_by(learning_program_id=program.id, user_id=user.id).first()
    if enrollment is None:
        return False, "enrollment_required"
    allowed, reason = curriculum_access_state(enrollment, user)
    return (True, None) if allowed else (False, reason or "access_denied")


def issue_material_token(material, lesson, user):
    ttl = current_app.config.get("RESOURCE_DOWNLOAD_TOKEN_TTL_MINUTES", 10)
    raw = secrets.token_urlsafe(32)
    db.session.add(LearningMaterialToken(
        material_id=material.id, lesson_id=lesson.id, user_id=user.id if user else None,
        token_hash=_hash(raw), expires_at=datetime.now(timezone.utc) + timedelta(minutes=ttl),
    ))
    return raw


def resolve_material_download(raw):
    """(material, real_path) for a valid token whose access still holds;
    the same generic 404 for every failure."""
    from app.services.resource_downloads import resolve_real_protected_path

    if not raw or not isinstance(raw, str) or len(raw) > 200:
        raise ApiError(_GENERIC, 404, code="not_found")
    token = LearningMaterialToken.query.filter_by(token_hash=_hash(raw)).first()
    if token is None or token.expires_at < datetime.now(timezone.utc):
        raise ApiError(_GENERIC, 404, code="not_found")
    allowed, _ = viewer_may_download(token.lesson, token.material, token.user)
    if token.user_id is not None and token.user is None:
        allowed = False
    if not allowed:
        raise ApiError(_GENERIC, 404, code="not_found")
    real_path = resolve_real_protected_path(token.material.protected_file_path)
    if real_path is None:
        raise ApiError(_GENERIC, 404, code="not_found")
    return token.material, real_path


def save_material_upload(program, file_storage, title, user):
    from app.services.resource_downloads import save_protected_upload

    ext = (file_storage.filename or "").rsplit(".", 1)[-1].lower() if file_storage and "." in (file_storage.filename or "") else ""
    if ext not in MATERIAL_EXTENSIONS:
        raise ApiError("Learning materials must be PDF, DOCX, XLSX or PPTX files.", 415, code="unsupported_media_type")
    meta = save_protected_upload(file_storage)
    material = LearningMaterial(
        learning_program_id=program.id,
        title=(title or "").strip()[:200] or meta["protected_original_filename"][:200],
        protected_file_path=meta["protected_file_path"],
        original_filename=meta["protected_original_filename"],
        file_format=meta["file_format"],
        file_size=meta["file_size"],
        uploaded_by_id=user.id if user else None,
    )
    db.session.add(material)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        remove_material_file(meta["protected_file_path"])
        raise
    return material


def remove_material_file(path):
    """Best-effort removal AFTER the row is gone, only if nothing else (a
    Resource or another material) references the same stored name."""
    import os

    from app.models.resource import Resource
    from app.services.resource_downloads import resolve_real_protected_path

    if not path:
        return
    if Resource.query.filter_by(protected_file_path=path).first() or LearningMaterial.query.filter_by(protected_file_path=path).first():
        return
    real = resolve_real_protected_path(path)
    if real is None:
        return
    try:
        os.remove(real)
    except OSError:
        current_app.logger.warning("Failed to remove learning material file: %s", path)
