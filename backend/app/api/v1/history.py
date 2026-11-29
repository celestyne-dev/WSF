"""Women Who Shaped History API (Phase 4).

  GET /api/v1/history            the public section (404 while hidden)
  GET /api/v1/history/stories    published section stories: q, collection,
                                 period, impact, country, continent, page
  GET/PUT /api/v1/admin/history  Studio configuration (articles.manage)
"""
from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db, limiter
from app.services import women_history as svc
from app.utils.responses import ApiError, success_response

history_bp = Blueprint("history", __name__)
api = Api(history_bp)


def _api_error(exc):
    return ApiError(str(exc), exc.status, code=exc.code, errors={exc.field: [str(exc)]} if exc.field else None)


class HistorySectionResource(Resource):
    def get(self):
        payload = svc.public_section()
        if payload is None:
            raise ApiError("Not found.", 404, code="not_found")
        return success_response(payload)


class HistoryStoriesResource(Resource):
    decorators = [limiter.limit("120 per minute")]

    def get(self):
        if not svc.is_visible():
            raise ApiError("Not found.", 404, code="not_found")
        try:
            result = svc.search_stories(request.args)
        except svc.HistoryError as exc:
            raise _api_error(exc)
        return success_response(result["items"], meta=result["meta"])


class AdminHistoryResource(Resource):
    @permission_required("articles.manage")
    def get(self):
        config = svc.get_config()
        from app.models.article import Article

        usage = {}
        for name, column in svc.ARTICLE_FIELDS.items():
            usage[name] = {e["id"]: Article.query.filter(getattr(Article, column).contains([e["id"]])).count()
                           for e in config[name]}
        stories = [{"slug": a.slug, "title": a.title, "status": a.status}
                   for a in Article.query.filter(Article.history_section.is_(True)).order_by(Article.title).all()]
        from app.models.media import Media
        from app.schemas.media import MediaSchema

        hero = db.session.get(Media, config["heroMediaId"]) if config.get("heroMediaId") else None
        return success_response({"config": config, "usage": usage, "stories": stories, "path": svc.PATH,
                                 "heroMedia": MediaSchema().dump(hero) if hero is not None else None})

    @permission_required("articles.manage")
    def put(self):
        try:
            config = svc.save_config(request.get_json(silent=True) or {}, actor=current_user)
        except svc.HistoryError as exc:
            db.session.rollback()
            raise _api_error(exc)
        db.session.commit()
        return self.get()


api.add_resource(HistorySectionResource, "/history")
api.add_resource(HistoryStoriesResource, "/history/stories")
api.add_resource(AdminHistoryResource, "/admin/history")
