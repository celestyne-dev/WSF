from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import active_user_required, permission_required
from app.extensions import db
from app.models.media import Media
from app.schemas.media import MediaSchema, MediaUpdateSchema
from app.services.media import MediaService
from app.utils.filtering import apply_equality_filters, apply_search
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

media_bp = Blueprint("media", __name__)
api = Api(media_bp)

media_schema = MediaSchema()


class MediaUploadResource(Resource):
    @permission_required("media.upload", "media.manage")
    def post(self):
        from app.schemas.media import MEDIA_TEXT_LIMITS

        labels = {"alt_text": "Alt text", "caption": "Caption", "credit": "Credit"}
        errors = {field: [f"{labels[field]}: at most {MEDIA_TEXT_LIMITS[field]} characters."]
                  for field in labels if len(request.form.get(field) or "") > MEDIA_TEXT_LIMITS[field]}
        if errors:
            raise ApiError("Please shorten the highlighted fields.", 422, code="validation_error", errors=errors)
        service = MediaService()
        media = service.save(
            request.files.get("file"),
            uploaded_by=current_user,
            alt_text=request.form.get("alt_text"),
            caption=request.form.get("caption"),
            credit=request.form.get("credit"),
        )
        return success_response(media_schema.dump(media), status=201)


class MediaListResource(Resource):
    """The CMS media library — browse/search everything already uploaded
    so an editor can reuse an image instead of re-uploading it.
    """

    @permission_required("media.upload", "media.manage")
    def get(self):
        query = Media.query.order_by(Media.created_at.desc())
        query = apply_equality_filters(query, Media, request.args, ["mime_type", "uploaded_by_id"])
        query = apply_search(query, Media, request.args, ["original_filename", "alt_text", "caption", "credit"])
        result = paginate(query, media_schema)
        return success_response(result["items"], meta=result["meta"])


class MediaDetailResource(Resource):
    @active_user_required
    def get(self, media_id):
        media = db.session.get(Media, media_id)
        if media is None:
            raise ApiError("Media not found.", 404, code="not_found")
        return success_response(media_schema.dump(media))

    @permission_required("media.manage")
    def patch(self, media_id):
        media = db.session.get(Media, media_id)
        if media is None:
            raise ApiError("Media not found.", 404, code="not_found")

        data = MediaUpdateSchema().load(request.get_json(silent=True) or {}, partial=True)
        for field, value in data.items():
            setattr(media, field, value)
        db.session.commit()
        return success_response(media_schema.dump(media))

    @permission_required("media.manage")
    def delete(self, media_id):
        media = db.session.get(Media, media_id)
        if media is None:
            raise ApiError("Media not found.", 404, code="not_found")
        MediaService().delete(media)
        return success_response(None, message="Media deleted.")


api.add_resource(MediaUploadResource, "/upload")
api.add_resource(MediaListResource, "")
api.add_resource(MediaDetailResource, "/<int:media_id>")
