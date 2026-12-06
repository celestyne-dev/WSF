"""Hardening Batch C6a/C6c: Markdown import and export for the Studio
editors (pages, articles, lessons). Conversion only: nothing is read from
or written to the database, so the editor applies the result to its
unsaved draft and the normal save path still validates it."""
from flask import Blueprint, request
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_restful import Api, Resource

from app.services.content_markdown import TARGET_TYPES, blocks_to_markdown, import_markdown
from app.utils.responses import ApiError, success_response

studio_bp = Blueprint("studio", __name__)
api = Api(studio_bp)

# Who may convert content for which editor: the same permissions that open
# that editor.
TARGET_PERMISSIONS = {
    "page": ("pages.manage",),
    "article": ("articles.manage", "articles.create", "articles.edit_own"),
    "lesson": ("learning.manage",),
}


def _require_target(target):
    if target not in TARGET_TYPES:
        raise ApiError('target must be "page", "article" or "lesson".', 400, code="validation_error")
    verify_jwt_in_request()
    user = current_user
    if user is None or not getattr(user, "is_active", False):
        raise ApiError("Sign in to continue.", 401, code="unauthorized")
    if not any(user.has_permission(p) for p in TARGET_PERMISSIONS[target]):
        raise ApiError("You do not have permission to edit this content.", 403, code="forbidden")
    return user


class MarkdownImportResource(Resource):
    def post(self):
        payload = request.get_json(silent=True) or {}
        target = payload.get("target")
        _require_target(target)
        markdown = payload.get("markdown")
        if markdown is not None and not isinstance(markdown, str):
            raise ApiError("markdown must be text.", 400, code="validation_error")
        return success_response(import_markdown(markdown or "", target))


class MarkdownExportResource(Resource):
    def post(self):
        payload = request.get_json(silent=True) or {}
        target = payload.get("target")
        _require_target(target)
        blocks = payload.get("blocks")
        if not isinstance(blocks, list) or len(blocks) > 2000:
            raise ApiError("blocks must be a list (at most 2,000).", 400, code="validation_error")
        include_answers = payload.get("includeAnswers") is True and target == "lesson"
        return success_response(blocks_to_markdown(blocks, include_answers=include_answers))


api.add_resource(MarkdownImportResource, "/markdown/import")
api.add_resource(MarkdownExportResource, "/markdown/export")
