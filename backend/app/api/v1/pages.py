import datetime

from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.page import PAGE_STATUSES, SYSTEM_PAGE_KEYS, Page, PageRevision
from app.schemas.page import (
    PageInputSchema,
    PagePublicSchema,
    PageReviewInputSchema,
    PageRevisionSchema,
    PageSchema,
    PageStatusUpdateSchema,
    PageUpdateSchema,
)
from app.services.audit import log_action
from app.services.content_blocks import sanitize_editor_blocks
from app.services.indexnow import capture_public_urls, notify_public_change
from app.services.flat_slugs import generate_flat_slug, validate_flat_slug
from app.utils.filtering import apply_equality_filters, apply_search
from app.utils.pagination import paginate
from app.utils.responses import ApiError, success_response

# Public read (`/public/<key>`, published-only) and admin CRUD/status/
# review/revisions (`taxonomy`-CMS-style, gated by pages.manage/
# pages.publish) live together in this one blueprint — there is no
# pre-existing public Pages contract to preserve separately, unlike
# Taxonomy's split public/admin files.
pages_bp = Blueprint("pages", __name__)
api = Api(pages_bp)

page_schema = PageSchema()
page_public_schema = PagePublicSchema()
page_revision_schema = PageRevisionSchema()


def _get_page_or_404(page_id):
    page = db.session.get(Page, page_id)
    if page is None:
        raise ApiError("Page not found.", 404, code="not_found")
    return page


def _unique_general_page_slug(base_value, current_id=None):
    """Generated Page slug: the shared flat-namespace rule
    (app/services/flat_slugs.py) steps past Articles, Pages, Article
    Redirects and reserved routes."""
    return generate_flat_slug(base_value, page_id=current_id)


def _validate_general_page_slug(raw_slug, current_id=None):
    """Explicit Page slug: refused (409 slug_taken) when an Article, another
    Page or an Article Redirect owns it; reserved routes are a 400."""
    return validate_flat_slug(raw_slug, kind="page", page_id=current_id)


def _json_safe_changes(data):
    """AuditLog.changes is a JSON column — a raw date/datetime from a
    loaded schema (effective_date, say) would otherwise blow up the
    INSERT. Everything else in Page's input schemas is already
    JSON-native.
    """
    return {
        k: (v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v)
        for k, v in data.items()
        if k != "content"
    }


def _expected_version(payload):
    """Optional optimistic-concurrency token sent by the Studio editor: the
    `updated_at` it loaded. Removed from the payload before schema loading
    so older clients (which never send it) keep working unchanged."""
    if not isinstance(payload, dict):
        return None
    raw = payload.pop("expectedUpdatedAt", None)
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError("expectedUpdatedAt must be an ISO timestamp.", 422, code="validation_error")


def _check_version(page, expected):
    """409 when the page changed since the editor loaded it, so a stale
    browser tab never silently overwrites someone else's newer save."""
    if expected is None or page.updated_at is None:
        return
    current = page.updated_at
    if expected.tzinfo is None and current.tzinfo is not None:
        expected = expected.replace(tzinfo=current.tzinfo)
    if abs((current - expected).total_seconds()) > 0.000001:
        raise ApiError(
            "This page was changed by someone else (or in another tab) after you opened it. "
            "Your changes are still in the editor and have not been saved.",
            409,
            code="edit_conflict",
            errors={"currentUpdatedAt": current.isoformat(),
                     "updatedBy": page.updated_by.full_name if page.updated_by else None},
        )


# Fields a revision can bring back. Never: key, slug (fixed routes), status
# (publishing is always an explicit action), review metadata or
# published_at. See WSF_PLATFORM_HARDENING_PROGRESS.md (Batch B).
RESTORABLE_FIELDS = ("title", "internal_name", "subtitle", "content", "hero_media_id", "seo", "effective_date")


def _restorable(data):
    data = data if isinstance(data, dict) else {}
    return {field: data.get(field) for field in RESTORABLE_FIELDS}


def _ensure_current_recorded(page, user):
    """Before a change, make sure the version about to be replaced exists in
    the history (pages seeded or edited before revisions covered every
    change had no snapshot of their current state)."""
    latest = PageRevision.query.filter_by(page_id=page.id).order_by(PageRevision.id.desc()).first()
    if latest is None or _restorable(latest.data) != _restorable(page_schema.dump(page)):
        _snapshot(page, user, note="Version before this change (recorded automatically)")
        db.session.flush()


def _missing_media(data):
    """Media ids in a revision that no longer exist (deleted since)."""
    from app.models.media import Media

    wanted = {}
    if data.get("hero_media_id"):
        wanted["hero"] = data["hero_media_id"]
    seo = data.get("seo") if isinstance(data.get("seo"), dict) else {}
    if seo.get("ogImageMediaId"):
        wanted["ogImage"] = seo["ogImageMediaId"]
    blocks = []
    for index, block in enumerate(data.get("content") or []):
        media = block.get("media") if isinstance(block, dict) else None
        if isinstance(media, dict) and isinstance(media.get("id"), int):
            blocks.append((index, media["id"]))
    ids = set(wanted.values()) | {mid for _, mid in blocks}
    existing = {m.id for m in Media.query.filter(Media.id.in_(ids)).all()} if ids else set()
    return {
        "hero": "hero" in wanted and wanted["hero"] not in existing,
        "ogImage": "ogImage" in wanted and wanted["ogImage"] not in existing,
        "blocks": [index for index, mid in blocks if mid not in existing],
    }


def _snapshot(page, user, note=None):
    db.session.add(PageRevision(page_id=page.id, data=page_schema.dump(page), note=note, created_by_id=user.id if user else None))


class PublicPageResource(Resource):
    def get(self, key):
        page = Page.query.filter_by(key=key, status="published").first()
        if page is None:
            # A general Page is addressed publicly by its slug (/<slug>,
            # the URL Navigation/Footer links and "View live" use).
            page = Page.query.filter_by(slug=key, page_type="general", status="published").first()
        if page is None:
            raise ApiError("Page not found.", 404, code="not_found")
        return success_response(page_public_schema.dump(page))


class PageListResource(Resource):
    @permission_required("pages.manage")
    def get(self):
        query = Page.query
        if request.args.get("status"):
            query = query.filter(Page.status == request.args["status"])
        query = apply_equality_filters(query, Page, request.args, ["page_type"])
        query = apply_search(query, Page, request.args, ["title", "key", "slug"], param="q")
        query = query.order_by(Page.page_type, Page.title)
        result = paginate(query, page_schema)
        return success_response(result["items"], meta=result["meta"])

    @permission_required("pages.manage")
    def post(self):
        data = PageInputSchema().load(request.get_json(silent=True) or {})
        if data.get("page_type") == "system":
            raise ApiError(
                "System pages are fixed to this app's existing routes and can't be created here.",
                400,
                code="invalid_page_type",
            )

        page = Page(
            page_type="general",
            title=data["title"],
            internal_name=data.get("internal_name"),
            subtitle=data.get("subtitle"),
            content=sanitize_editor_blocks(data.get("content") or [], "Content"),
            hero_media_id=data.get("hero_media_id"),
            seo=data.get("seo"),
            status=data.get("status", "draft"),
            effective_date=data.get("effective_date"),
        )
        if page.status == "published" and not (current_user and current_user.has_permission("pages.publish", "pages.manage")):
            raise ApiError("You do not have permission to publish pages.", 403, code="forbidden")

        page.slug = _validate_general_page_slug(data["slug"], None) if data.get("slug") else _unique_general_page_slug(data["title"])
        page.key = page.slug

        if page.status == "published":
            page.published_at = db.func.now()
        page.updated_by_id = current_user.id if current_user else None

        db.session.add(page)
        db.session.flush()
        _snapshot(page, current_user, note="Created")
        db.session.commit()
        log_action(current_user, "page.create", "Page", page.id, {"key": page.key, "title": page.title})
        return success_response(page_schema.dump(page), status=201)


class PageDetailResource(Resource):
    @permission_required("pages.manage")
    def get(self, page_id):
        return success_response(page_schema.dump(_get_page_or_404(page_id)))

    @permission_required("pages.manage")
    def put(self, page_id):
        page = _get_page_or_404(page_id)
        public_before = capture_public_urls(page)
        payload = request.get_json(silent=True) or {}
        _check_version(page, _expected_version(payload))
        data = PageUpdateSchema().load(payload)
        _ensure_current_recorded(page, current_user)

        if "slug" in data and data["slug"] and page.page_type == "general" and data["slug"] != page.slug:
            page.slug = _validate_general_page_slug(data["slug"], current_id=page.id)
            page.key = page.slug
        # A system page's slug/key are fixed to its route — any slug the
        # client sends for one is silently ignored rather than erroring,
        # so a generic "save" doesn't fail over a field the UI shouldn't
        # have let them touch in the first place.

        for field in ("title", "internal_name", "subtitle", "hero_media_id", "seo", "effective_date"):
            if field in data:
                setattr(page, field, data[field])
        if "content" in data:
            page.content = sanitize_editor_blocks(data["content"], "Content")

        page.updated_by_id = current_user.id if current_user else None
        # Content and its revision snapshot are written in ONE transaction:
        # a saved change can no longer exist without its revision.
        db.session.flush()
        _snapshot(page, current_user, note="Updated")
        db.session.commit()
        log_action(current_user, "page.update", "Page", page.id, _json_safe_changes(data))
        # Only the system pages (About/Contact/Legal) have a public route —
        # see indexnow.public_urls_for; a general page notifies nothing.
        notify_public_change(public_before, page)
        return success_response(page_schema.dump(page))

    @permission_required("pages.manage")
    def delete(self, page_id):
        page = _get_page_or_404(page_id)
        if page.is_system():
            raise ApiError(
                "This is a required system page and can't be deleted. Unpublish or archive it instead.",
                409,
                code="system_page_protected",
            )
        db.session.delete(page)
        db.session.commit()
        log_action(current_user, "page.delete", "Page", page_id, {"key": page.key, "title": page.title})
        return "", 204


class PageStatusResource(Resource):
    @permission_required("pages.manage")
    def put(self, page_id):
        page = _get_page_or_404(page_id)
        public_before = capture_public_urls(page)
        payload = request.get_json(silent=True) or {}
        _check_version(page, _expected_version(payload))
        data = PageStatusUpdateSchema().load(payload)
        new_status = data["status"]

        if new_status == "published" and not current_user.has_permission("pages.publish", "pages.manage"):
            raise ApiError("You do not have permission to publish pages.", 403, code="forbidden")
        if page.is_system() and new_status == "archived":
            raise ApiError(
                "Required system pages can't be archived — set to draft to take them offline temporarily, "
                "or keep them published.",
                409,
                code="system_page_protected",
            )

        previous_status = page.status
        page.status = new_status
        if new_status == "published" and previous_status != "published":
            page.published_at = db.func.now()
        page.updated_by_id = current_user.id if current_user else None
        db.session.flush()
        _snapshot(page, current_user, note=f"Status: {previous_status} → {new_status}")
        db.session.commit()
        log_action(current_user, "page.status_change", "Page", page.id, {"from": previous_status, "to": new_status})
        notify_public_change(public_before, page)
        return success_response(page_schema.dump(page))


class PageReviewResource(Resource):
    @permission_required("pages.manage")
    def put(self, page_id):
        page = _get_page_or_404(page_id)
        payload = request.get_json(silent=True) or {}
        # Review records that the SAVED version was checked: if the page
        # changed since the reviewer loaded it, refuse rather than approve
        # content she has not seen.
        _check_version(page, _expected_version(payload))
        data = PageReviewInputSchema().load(payload)
        page.last_reviewed_at = db.func.now()
        page.last_reviewed_by_id = current_user.id if current_user else None
        db.session.commit()
        log_action(current_user, "page.reviewed", "Page", page.id, {"note": data.get("note")})
        return success_response(page_schema.dump(page))


class PageRevisionListResource(Resource):
    @permission_required("pages.manage")
    def get(self, page_id):
        _get_page_or_404(page_id)
        revisions = (
            PageRevision.query.filter_by(page_id=page_id)
            .order_by(PageRevision.created_at.desc(), PageRevision.id.desc()).limit(50).all()
        )
        items = page_revision_schema.dump(revisions, many=True)
        for item, revision in zip(items, revisions):
            data = revision.data if isinstance(revision.data, dict) else {}
            item["block_count"] = len(data.get("content") or [])
            item["status"] = data.get("status")
        return success_response(items)


class PageRevisionDetailResource(Resource):
    """Batch B: the full content of one revision of THIS page (admin only),
    for preview, comparison and restoring into the editor. Restoring is done
    by the editor and saved through the normal update (validation,
    sanitisation, conflict check, a new revision), never by changing the
    page here, and never changes its status, route or review record."""

    @permission_required("pages.manage")
    def get(self, page_id, revision_id):
        _get_page_or_404(page_id)
        revision = db.session.get(PageRevision, revision_id)
        if revision is None or revision.page_id != page_id:
            raise ApiError("Revision not found.", 404, code="not_found")
        data = revision.data if isinstance(revision.data, dict) else {}
        item = page_revision_schema.dump(revision)
        item["data"] = {**_restorable(data), "status": data.get("status")}
        item["block_count"] = len(data.get("content") or [])
        item["missing_media"] = _missing_media(data)
        return success_response(item)


api.add_resource(PublicPageResource, "/public/<string:key>")
api.add_resource(PageListResource, "")
api.add_resource(PageDetailResource, "/<int:page_id>")
api.add_resource(PageStatusResource, "/<int:page_id>/status")
api.add_resource(PageReviewResource, "/<int:page_id>/review")
api.add_resource(PageRevisionListResource, "/<int:page_id>/revisions")
api.add_resource(PageRevisionDetailResource, "/<int:page_id>/revisions/<int:revision_id>")
