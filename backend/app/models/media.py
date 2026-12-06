import uuid as uuid_lib

from app.extensions import db


class Media(db.Model):
    """Metadata + filesystem paths only — never binary image data — for
    files the Flask upload service (app/services/media.py) has written to
    MEDIA_ROOT on the Hostinger VPS. Every content type that carries
    imagery references Media by foreign key, so a single upload can be
    reused and a delete can first check for inbound references.
    """

    __tablename__ = "media"

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid_lib.uuid4()))
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    public_url = db.Column(db.String(500), nullable=False)
    mime_type = db.Column(db.String(100), nullable=False)
    original_format = db.Column(db.String(20))
    delivered_format = db.Column(db.String(20))
    width = db.Column(db.Integer)
    height = db.Column(db.Integer)
    file_size = db.Column(db.Integer)
    alt_text = db.Column(db.String(255))
    caption = db.Column(db.String(500))
    # Full professional attributions (photographer, institution, licence,
    # source URL): up to 2,000 characters, like Article.hero_image_credit.
    credit = db.Column(db.String(2000))
    copyright_source = db.Column(db.String(255))
    # `use_alter` breaks the media<->users circular FK (users.avatar_media_id
    # -> media.id) so both tables can be created in a single migration.
    uploaded_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", use_alter=True, name="fk_media_uploaded_by_id"), nullable=True
    )
    # Batch D3a: set when a learning partner uploaded it through the partner
    # portal. Partners see and reference only their own organization's media;
    # NULL = WSF media (unchanged Studio behaviour).
    # use_alter: organizations.logo_media_id -> media.id makes this a cycle.
    organization_id = db.Column(
        db.Integer, db.ForeignKey("organizations.id", use_alter=True, name="fk_media_organization_id"),
        nullable=True, index=True,
    )
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), server_default=db.func.now(), onupdate=db.func.now(), nullable=False
    )

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])
    variants = db.relationship("MediaVariant", backref="media", cascade="all, delete-orphan")

    def is_referenced(self):
        """Checked before allowing a delete: every foreign key to media.id
        and every Media id stored in structured JSON content. See
        app/services/media_usage.py (new columns are covered automatically).
        """
        from app.services.media_usage import media_is_referenced

        return media_is_referenced(self.id)

    def variant_url(self, name):
        for variant in self.variants:
            if variant.variant == name:
                return variant.public_url
        return None


class MediaVariant(db.Model):
    __tablename__ = "media_variants"

    id = db.Column(db.Integer, primary_key=True)
    media_id = db.Column(db.Integer, db.ForeignKey("media.id", ondelete="CASCADE"), nullable=False)
    variant = db.Column(db.String(20), nullable=False)  # thumbnail/card/medium/large/hero
    file_path = db.Column(db.String(500), nullable=False)
    public_url = db.Column(db.String(500), nullable=False)
    width = db.Column(db.Integer)
    height = db.Column(db.Integer)
    file_size = db.Column(db.Integer)

    __table_args__ = (db.UniqueConstraint("media_id", "variant", name="uq_media_variant"),)
