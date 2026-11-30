from marshmallow import fields, validate

from app.extensions import ma
from app.models.media import Media, MediaVariant


class MediaVariantSchema(ma.SQLAlchemyAutoSchema):
    class Meta:
        model = MediaVariant
        load_instance = False


class MediaSchema(ma.SQLAlchemyAutoSchema):
    # Normalized by variant name (thumbnail/card/medium/large/hero) rather
    # than the raw list of MediaVariant rows, so a consumer can do
    # media.variants.card.url directly instead of searching an array —
    # this is the shape frontend/src/api/media.js's mapMedia() and every
    # image-rendering component key off of.
    variants = fields.Method("get_variants", dump_only=True)

    class Meta:
        model = Media
        load_instance = False

    def get_variants(self, obj):
        return {v.variant: {"url": v.public_url, "width": v.width, "height": v.height} for v in obj.variants}


# Column lengths (app/models/media.py): over-long input is a 422 field
# error, never a database error or a silent truncation.
MEDIA_TEXT_LIMITS = {"alt_text": 255, "caption": 500, "credit": 2000, "copyright_source": 255}


class MediaUpdateSchema(ma.Schema):
    alt_text = fields.String(required=False, allow_none=True, data_key="altText",
                             validate=validate.Length(max=255, error="Alt text: at most {max} characters."))
    caption = fields.String(required=False, allow_none=True,
                            validate=validate.Length(max=500, error="Caption: at most {max} characters."))
    credit = fields.String(required=False, allow_none=True,
                           validate=validate.Length(max=2000, error="Credit: at most {max} characters."))
    copyright_source = fields.String(required=False, allow_none=True, data_key="copyrightSource",
                                     validate=validate.Length(max=255, error="Copyright source: at most {max} characters."))
