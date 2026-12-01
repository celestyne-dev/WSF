"""Learning expansion Phase 4: protected learning materials.

A LearningMaterial is a file (PDF, DOCX, XLSX or PPTX) uploaded for ONE
Learning program and stored in PROTECTED_MEDIA_ROOT exactly like a premium
Resource's protected file (app/services/resource_downloads.py
save_protected_upload): a fresh server-generated file name,
never a public /media URL. Lessons place it with a `material` block
({"type": "material", "materialId": ...}); the file itself is only ever
streamed through a short-lived token issued after the lesson's access
rule passed (app/services/learning_materials.py).

LearningMaterialToken mirrors ResourceDownloadToken: only a SHA-256 digest
of the raw token is stored; it is bound to (material, lesson, user) and
redemption RE-CHECKS that lesson access still holds, so a refund recorded
after issue stops an unused link.
"""
from app.extensions import db

# Phase 5: protected lesson audio shares this table and storage.
AUDIO_FORMATS = ("MP3", "M4A")


class LearningMaterial(db.Model):
    __tablename__ = "learning_materials"

    id = db.Column(db.Integer, primary_key=True)
    learning_program_id = db.Column(db.Integer, db.ForeignKey("learning_programs.id", ondelete="RESTRICT"),
                                    nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    protected_file_path = db.Column(db.String(255), nullable=False, unique=True)
    original_filename = db.Column(db.String(255), nullable=True)
    file_format = db.Column(db.String(10), nullable=False)
    file_size = db.Column(db.BigInteger, nullable=False)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False)

    learning_program = db.relationship("LearningProgram", foreign_keys=[learning_program_id])

    @property
    def is_audio(self):
        return (self.file_format or "").upper() in AUDIO_FORMATS

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "fileFormat": self.file_format,
            "fileSize": self.file_size,
            "originalFilename": self.original_filename,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "isAudio": self.is_audio,
        }


class LearningMaterialToken(db.Model):
    __tablename__ = "learning_material_tokens"

    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey("learning_materials.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey("learning_lessons.id", ondelete="CASCADE"), nullable=False)
    # NULL only for a material its block explicitly marks public on an
    # open lesson (a public course or a free-preview lesson).
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    # Phase 5: "download" (attachment) or "stream" (inline audio playback,
    # Range requests). A stream token never downloads and vice versa.
    purpose = db.Column(db.String(10), nullable=False, default="download", server_default="download")
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)

    material = db.relationship("LearningMaterial", foreign_keys=[material_id])
    lesson = db.relationship("LearningLesson", foreign_keys=[lesson_id])
    user = db.relationship("User", foreign_keys=[user_id])
