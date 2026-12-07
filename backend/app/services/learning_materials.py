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

Phase 5 (audio): uploaded MP3/M4A files are stored the same way and placed
by an `audio` block. A "stream" token (30 minutes, configurable) plays the
file inline with HTTP Range support; EVERY request, including each seek,
re-checks the rule above, so a retained URL stops working the moment
access ends, and always after its TTL. A "download" token for audio is
issued only when the block explicitly allows downloads.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models.learning_material import LearningMaterial, LearningMaterialToken
from app.services.learning_access import curriculum_access_state, lesson_is_open_preview, lessons_are_public, open_to_enrolled
from app.utils.responses import ApiError

MATERIAL_EXTENSIONS = ("pdf", "docx", "xlsx", "pptx")
# Phase 5: protected lesson audio. Content is checked, never trusted from
# the name or the browser's MIME type: MP3 (ID3 tag or MPEG audio frame
# sync) and M4A (an MP4 container whose major brand is an audio brand).
AUDIO_EXTENSIONS = ("mp3", "m4a")
AUDIO_MIMETYPES = {"mp3": "audio/mpeg", "m4a": "audio/mp4"}
_AUDIO_UPLOAD_MIMES = {
    "mp3": {"audio/mpeg", "audio/mp3", "audio/mpeg3", "audio/x-mpeg-3", "audio/x-mp3"},
    "m4a": {"audio/mp4", "audio/x-m4a", "audio/m4a", "audio/aac", "audio/x-aac"},
}
_NEUTRAL_MIMES = {"", "application/octet-stream", "binary/octet-stream"}
_M4A_BRANDS = {b"M4A ", b"M4B "}
_GENERIC = "This download link is invalid or has expired."


def _hash(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def material_blocks(lesson):
    """Blocks that place a stored file: `material` downloads and uploaded
    `audio` (Phase 5)."""
    return [b for b in (lesson.content or []) if isinstance(b, dict) and (
        b.get("type") == "material" or (b.get("type") == "audio" and b.get("source") == "upload"))]


def placed_block(lesson, material_id, purpose=None):
    """The block placing this material for `purpose`: "stream" needs an audio
    block; "download" a material block or an audio block that allows it."""
    for block in material_blocks(lesson):
        if block.get("materialId") != material_id:
            continue
        if purpose is None:
            return block
        if purpose == "stream" and block.get("type") == "audio":
            return block
        if purpose == "download" and (block.get("type") == "material" or block.get("allowDownload") is True):
            return block
    return None


def _sniff_audio(path, ext):
    try:
        with open(path, "rb") as f:
            head = f.read(16)
            if ext == "m4a":
                return len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in _M4A_BRANDS
            if head[:3] == b"ID3" and len(head) >= 10:
                size = (head[6] & 0x7F) << 21 | (head[7] & 0x7F) << 14 | (head[8] & 0x7F) << 7 | (head[9] & 0x7F)
                f.seek(10 + size + (10 if head[5] & 0x10 else 0))
                head = f.read(4)
            # MPEG audio frame: 11 sync bits, a valid version, layer and bitrate.
            if len(head) < 3 or head[0] != 0xFF or (head[1] & 0xE0) != 0xE0:
                return False
            version, layer, bitrate = (head[1] >> 3) & 0x3, (head[1] >> 1) & 0x3, (head[2] >> 4) & 0xF
            return version != 1 and layer != 0 and bitrate not in (0, 15)
    except OSError:
        return False


def save_protected_audio(file_storage):
    """Same storage pattern as save_protected_upload (fresh server-generated
    name in PROTECTED_MEDIA_ROOT, temp file + atomic rename, content
    checked before the file becomes visible) for MP3/M4A only."""
    import os
    import uuid as uuid_lib

    from app.services.resource_downloads import _sanitize_original_filename

    name = file_storage.filename if file_storage else ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""
    if ext not in AUDIO_EXTENSIONS:
        raise ApiError("Audio must be an MP3 or M4A file.", 415, code="unsupported_media_type")
    mime = (file_storage.mimetype or "").split(";", 1)[0].strip().lower()
    if mime not in _NEUTRAL_MIMES and mime not in _AUDIO_UPLOAD_MIMES[ext]:
        raise ApiError("File content does not match its reported type.", 415, code="invalid_file")
    file_storage.stream.seek(0, os.SEEK_END)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size > current_app.config["MAX_PROTECTED_AUDIO_UPLOAD_SIZE"]:
        raise ApiError("Audio file exceeds the maximum upload size.", 413, code="file_too_large")
    root = current_app.config["PROTECTED_MEDIA_ROOT"]
    os.makedirs(root, exist_ok=True)
    file_uuid = str(uuid_lib.uuid4())
    temp_path = os.path.join(root, f".{file_uuid}.part")
    final_name = f"learning_audio_{file_uuid}.{ext}"
    try:
        file_storage.save(temp_path)
        if not _sniff_audio(temp_path, ext):
            raise ApiError("This file is not a valid MP3 or M4A audio file.", 415, code="invalid_file")
        os.replace(temp_path, os.path.join(root, final_name))
    except Exception:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except OSError:
            pass
        raise
    return {
        "protected_file_path": final_name,
        "protected_original_filename": _sanitize_original_filename(name, fallback=final_name),
        "file_format": ext.upper(),
        "file_size": os.path.getsize(os.path.join(root, final_name)),
    }


def material_in_use(material):
    """Lessons (any program, defensively) whose content places this material."""
    from app.models.learning import LearningLesson, LearningModule

    lessons = (LearningLesson.query.join(LearningModule)
               .filter(LearningModule.learning_program_id == material.learning_program_id).all())
    return [lesson for lesson in lessons if placed_block(lesson, material.id) is not None]


def _manager(user):
    return bool(user) and user.is_active and user.has_permission("learning.manage")


def viewer_may_download(lesson, material, user, purpose="download"):
    """(allowed: bool, reason: str|None). The single rule for issue and
    redemption, for downloads and (Phase 5) audio streaming alike."""
    from app.models.learning_enrollment import LearningEnrollment

    program = lesson.module.program if lesson is not None and lesson.module is not None else None
    if program is None or material is None or material.learning_program_id != program.id:
        return False, "not_found"
    block = placed_block(lesson, material.id, purpose)
    if block is None:
        return False, "not_found"
    if _manager(user):
        return True, None
    if not open_to_enrolled(program) or program.access_type == "external":
        return False, "not_found"
    # Public files only on a PUBLISHED course; under partner revision the
    # enrollment path below is the only way in.
    if program.status == "published" and block.get("public") is True and (lessons_are_public(program) or lesson_is_open_preview(lesson)):
        return True, None
    if not user or not user.is_active or user.must_change_password:
        return False, "sign_in_required"
    enrollment = LearningEnrollment.query.filter_by(learning_program_id=program.id, user_id=user.id).first()
    if enrollment is None:
        return False, "enrollment_required"
    allowed, reason = curriculum_access_state(enrollment, user)
    if not allowed:
        return False, reason or "access_denied"
    from app.services.learning_progression import lesson_lock_reason

    # Phase 7: a lesson closed by sequential unlocking keeps its files closed.
    return (False, "lesson_locked") if lesson_lock_reason(enrollment, lesson) else (True, None)


def token_ttl_minutes(purpose):
    if purpose == "stream":
        return current_app.config.get("LEARNING_AUDIO_STREAM_TOKEN_TTL_MINUTES", 30)
    return current_app.config.get("RESOURCE_DOWNLOAD_TOKEN_TTL_MINUTES", 10)


def issue_material_token(material, lesson, user, purpose="download"):
    raw = secrets.token_urlsafe(32)
    db.session.add(LearningMaterialToken(
        material_id=material.id, lesson_id=lesson.id, user_id=user.id if user else None, purpose=purpose,
        token_hash=_hash(raw), expires_at=datetime.now(timezone.utc) + timedelta(minutes=token_ttl_minutes(purpose)),
    ))
    return raw


def resolve_material_download(raw, purpose="download"):
    """(material, real_path) for a valid token of this purpose whose access
    still holds NOW (checked on every request, so each audio Range request
    re-applies refunds, withdrawals, unpublishing and membership expiry);
    the same generic 404 for every failure."""
    from app.services.resource_downloads import resolve_real_protected_path

    if not raw or not isinstance(raw, str) or len(raw) > 200:
        raise ApiError(_GENERIC, 404, code="not_found")
    token = LearningMaterialToken.query.filter_by(token_hash=_hash(raw)).first()
    if token is None or token.expires_at < datetime.now(timezone.utc) or (token.purpose or "download") != purpose:
        raise ApiError(_GENERIC, 404, code="not_found")
    allowed, _ = viewer_may_download(token.lesson, token.material, token.user, purpose)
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
    if not file_storage or not file_storage.filename:
        raise ApiError("No file provided.", 400, code="no_file")
    if ext in AUDIO_EXTENSIONS:
        meta = save_protected_audio(file_storage)
    elif ext in MATERIAL_EXTENSIONS:
        meta = save_protected_upload(file_storage)
    else:
        raise ApiError("Learning materials must be PDF, DOCX, XLSX or PPTX files, or MP3/M4A audio.", 415,
                       code="unsupported_media_type")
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
