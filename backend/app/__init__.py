from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from config import config_by_name, require_production_settings
from app.extensions import cors, db, jwt, limiter, ma, migrate


def create_app(config_name="development"):
    """Application factory. Each versioned API namespace registers its own
    Blueprint (app/api/v1/*.py) with its url_prefix here once implemented.
    """
    try:
        config_class = config_by_name[config_name]
    except KeyError:
        valid = ", ".join(sorted(config_by_name))
        # An unrecognized FLASK_CONFIG must never be swallowed into some
        # other config by accident — config_by_name[...] would already
        # raise a bare KeyError here, which is loud but unhelpful. This is
        # the same fail-loud behavior with a clear, actionable message. It
        # deliberately does NOT change run.py's own "development" default
        # for when FLASK_CONFIG is unset entirely — that stays a normal,
        # safe local-dev convenience; this only guards against a value that
        # IS supplied but doesn't match any known config.
        raise RuntimeError(
            f"Unknown FLASK_CONFIG {config_name!r} — must be one of: {valid}. "
            "Refusing to silently fall back to a different configuration."
        ) from None

    app = Flask(__name__)
    app.config.from_object(config_class)
    # Lets a deployment PROVE which config actually loaded, rather than
    # inferring it from the absence of a startup error — see `flask
    # production-check`, which echoes this back explicitly.
    app.config["CONFIG_NAME"] = config_name

    # Flask-RESTful's Api intercepts every exception raised inside one of
    # its own Resource methods before Flask's own error handlers ever see
    # it (see its error_router()/handle_error() in flask_restful/__init__.py).
    # For anything that isn't a werkzeug HTTPException — which includes our
    # ApiError, MarshmallowValidationError, and IntegrityError, all handled
    # below by register_error_handlers() — it builds its own bare
    # {"message": "Internal Server Error"} 500 response instead, UNLESS
    # Flask's PROPAGATE_EXCEPTIONS resolves true, in which case it re-raises
    # and lets our handlers run as designed. That resolves true by default
    # under pytest (TestingConfig.TESTING=True) — which is why the test
    # suite never caught this — but resolves false for `flask run` without
    # FLASK_DEBUG=1 and for a real Gunicorn deployment (ProductionConfig.
    # DEBUG=False), so a real request hitting any ApiError (403/404/409/422)
    # was silently downgraded to an opaque 500 with no envelope. Setting
    # this explicitly makes that propagation unconditional, independent of
    # debug/testing flags, matching how the suite already (accidentally)
    # verified it.
    app.config["PROPAGATE_EXCEPTIONS"] = True

    if config_name == "production":
        # Fail fast rather than silently serving with a guessable secret,
        # a missing database, or a wide-open CORS policy — see
        # config.require_production_settings()'s own docstring.
        require_production_settings(app)

    from app.logging_config import configure_logging
    from app.request_id import register_request_id

    configure_logging(app)
    register_request_id(app)

    # Nginx (documented deployment architecture — see DEPLOYMENT.md) is the
    # only reverse proxy in front of Gunicorn, so exactly one hop of each
    # forwarded header is trusted. This is what makes request.remote_addr,
    # request.is_secure, and url_for(..., _external=True) reflect the real
    # client IP and the original https:// scheme instead of Gunicorn's
    # local, plain-HTTP view of the connection. TRUSTED_PROXY_COUNT is 0
    # in development/testing (no proxy sits in front of `flask run`).
    proxy_count = app.config.get("TRUSTED_PROXY_COUNT", 0)
    if proxy_count > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_count, x_proto=proxy_count, x_host=proxy_count)

    db.init_app(app)
    from app.services.media_usage import register_media_reference_guard

    register_media_reference_guard()
    migrate.init_app(app, db)
    jwt.init_app(app)
    # supports_credentials: the HttpOnly refresh cookie is only ever sent to
    # /api/v1/auth/refresh (its Path); allowed origins stay the explicit
    # CORS_ORIGINS list (never "*"), and that endpoint is CSRF-checked.
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)
    ma.init_app(app)
    limiter.init_app(app)

    from app import models  # noqa: F401  registers all models before migrations/queries run

    from app.auth.jwt_callbacks import register_jwt_callbacks
    from app.cli import register_cli
    from app.utils.responses import register_error_handlers, success_response

    register_jwt_callbacks(app)
    register_error_handlers(app)
    register_cli(app)

    from app.api.v1.admin import admin_bp
    from app.api.v1.admin_audit import admin_audit_bp
    from app.api.v1.admin_taxonomy import admin_taxonomy_bp
    from app.api.v1.admin_users import admin_users_bp
    from app.api.v1.analytics import analytics_bp
    from app.api.v1.articles import articles_bp
    from app.api.v1.authors import authors_bp
    from app.api.v1.auth import auth_bp
    from app.api.v1.events import events_bp
    from app.api.v1.event_registrations import event_registrations_bp
    from app.api.v1.jobs import jobs_bp
    from app.api.v1.learning import learning_bp
    from app.api.v1.career_hub import career_hub_bp
    from app.api.v1.certificates import certificates_bp
    from app.api.v1.history import history_bp
    from app.api.v1.career_outcomes import career_outcomes_bp
    from app.api.v1.learning_enrollments import learning_enrollments_bp
    from app.api.v1.learning_paths import learning_paths_bp
    from app.api.v1.media import media_bp
    from app.api.v1.newsletter import newsletter_bp
    from app.api.v1.nominations import nominations_bp
    from app.api.v1.notifications import notifications_bp
    from app.api.v1.advertise import advertise_bp
    from app.api.v1.circle import circle_bp
    from app.api.v1.payments import payments_bp
    from app.api.v1.community import community_bp
    from app.api.v1.consent import consent_bp
    from app.api.v1.contact import contact_bp
    from app.api.v1.directory import directory_bp
    from app.api.v1.mentorship import mentorship_bp
    from app.api.v1.opportunities import opportunities_bp
    from app.api.v1.orders import orders_bp
    from app.api.v1.organizations import organizations_bp
    from app.api.v1.pages import pages_bp
    from app.api.v1.studio import studio_bp
    from app.api.v1.partnerships import partnerships_bp
    from app.api.v1.people import people_bp
    from app.api.v1.products import products_bp
    from app.api.v1.public import public_bp
    from app.api.v1.ads import ads_bp
    from app.api.v1.redirects import redirects_bp
    from app.api.v1.resources import resources_bp
    from app.api.v1.checkout import checkout_bp, purchases_bp
    from app.api.v1.admin_purchases import admin_purchases_bp
    from app.api.v1.admin_discounts import admin_discounts_bp
    from app.api.v1.affiliates import admin_affiliates_bp, affiliate_portal_bp, affiliates_public_bp
    from app.api.v1.admin_sponsorships import admin_sponsorships_bp
    from app.api.v1.admin_partners import admin_partners_bp
    from app.api.v1.admin_finance import admin_finance_bp
    from app.api.v1.partner_portal import partner_portal_bp
    from app.api.v1.saved import saved_bp
    from app.api.v1.security import security_bp
    from app.api.v1.two_factor import admin_two_factor_bp, two_factor_bp
    from app.api.v1.comments import admin_comments_bp, comments_bp
    from app.api.v1.account_privacy import account_privacy_bp, admin_privacy_bp
    from app.api.v1.search import search_bp
    from app.api.v1.sponsors import sponsors_bp
    from app.api.v1.submissions import submissions_bp
    from app.api.v1.taxonomy import categories_bp, series_bp, topics_bp
    from app.api.v1.webhooks import webhooks_bp

    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(admin_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(admin_users_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(admin_audit_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(media_bp, url_prefix="/api/v1/media")
    app.register_blueprint(public_bp, url_prefix="/api/v1/public")
    app.register_blueprint(articles_bp, url_prefix="/api/v1/articles")
    app.register_blueprint(topics_bp, url_prefix="/api/v1/topics")
    app.register_blueprint(categories_bp, url_prefix="/api/v1/categories")
    app.register_blueprint(series_bp, url_prefix="/api/v1/series")
    app.register_blueprint(authors_bp, url_prefix="/api/v1/authors")
    app.register_blueprint(people_bp, url_prefix="/api/v1/people")
    app.register_blueprint(redirects_bp, url_prefix="/api/v1/redirects")
    app.register_blueprint(jobs_bp, url_prefix="/api/v1/jobs")
    app.register_blueprint(opportunities_bp, url_prefix="/api/v1/opportunities")
    app.register_blueprint(events_bp, url_prefix="/api/v1/events")
    app.register_blueprint(event_registrations_bp, url_prefix="/api/v1/event-registrations")
    app.register_blueprint(resources_bp, url_prefix="/api/v1/resources")
    app.register_blueprint(checkout_bp, url_prefix="/api/v1/checkout")
    app.register_blueprint(purchases_bp, url_prefix="/api/v1/purchases")
    app.register_blueprint(admin_purchases_bp, url_prefix="/api/v1/admin/commerce")
    app.register_blueprint(admin_discounts_bp, url_prefix="/api/v1/admin/commerce")
    app.register_blueprint(affiliates_public_bp, url_prefix="/api/v1/referrals")
    app.register_blueprint(affiliate_portal_bp, url_prefix="/api/v1/affiliate")
    app.register_blueprint(admin_affiliates_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(admin_sponsorships_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(admin_partners_bp, url_prefix="/api/v1/admin/commerce")
    app.register_blueprint(admin_finance_bp, url_prefix="/api/v1/admin/finance")
    app.register_blueprint(partner_portal_bp, url_prefix="/api/v1/partner")
    app.register_blueprint(newsletter_bp, url_prefix="/api/v1/newsletter")
    app.register_blueprint(submissions_bp, url_prefix="/api/v1/submissions")
    app.register_blueprint(nominations_bp, url_prefix="/api/v1/nominations")
    app.register_blueprint(partnerships_bp, url_prefix="/api/v1/partnerships")
    app.register_blueprint(organizations_bp, url_prefix="/api/v1/organizations")
    app.register_blueprint(products_bp, url_prefix="/api/v1/products")
    app.register_blueprint(orders_bp, url_prefix="/api/v1/orders")
    app.register_blueprint(search_bp, url_prefix="/api/v1/search")
    app.register_blueprint(analytics_bp, url_prefix="/api/v1/analytics")
    app.register_blueprint(sponsors_bp, url_prefix="/api/v1/sponsors")
    app.register_blueprint(advertise_bp, url_prefix="/api/v1/advertise")
    app.register_blueprint(ads_bp, url_prefix="/api/v1/ads")
    app.register_blueprint(community_bp, url_prefix="/api/v1/community")
    app.register_blueprint(circle_bp, url_prefix="/api/v1/circle")
    app.register_blueprint(contact_bp, url_prefix="/api/v1/contact")
    app.register_blueprint(directory_bp, url_prefix="/api/v1/directory")
    app.register_blueprint(mentorship_bp, url_prefix="/api/v1/mentorship")
    app.register_blueprint(admin_taxonomy_bp, url_prefix="/api/v1/admin/taxonomy")
    app.register_blueprint(pages_bp, url_prefix="/api/v1/pages")
    app.register_blueprint(studio_bp, url_prefix="/api/v1/studio")
    app.register_blueprint(learning_bp, url_prefix="/api/v1/learning")
    app.register_blueprint(career_hub_bp, url_prefix="/api/v1/career-hub")
    app.register_blueprint(certificates_bp, url_prefix="/api/v1/certificates")
    app.register_blueprint(history_bp, url_prefix="/api/v1")
    app.register_blueprint(career_outcomes_bp, url_prefix="/api/v1/career-outcomes")
    app.register_blueprint(learning_enrollments_bp, url_prefix="/api/v1/learning-enrollments")
    app.register_blueprint(learning_paths_bp, url_prefix="/api/v1/learning-paths")
    app.register_blueprint(notifications_bp, url_prefix="/api/v1/admin/notifications")
    app.register_blueprint(saved_bp, url_prefix="/api/v1/saved")
    app.register_blueprint(consent_bp, url_prefix="/api/v1/consent")
    app.register_blueprint(security_bp, url_prefix="/api/v1/security")
    app.register_blueprint(two_factor_bp, url_prefix="/api/v1/auth/2fa")
    app.register_blueprint(admin_two_factor_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(comments_bp, url_prefix="/api/v1/comments")
    app.register_blueprint(admin_comments_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(account_privacy_bp, url_prefix="/api/v1/account")
    app.register_blueprint(admin_privacy_bp, url_prefix="/api/v1/admin")
    app.register_blueprint(webhooks_bp, url_prefix="/api/v1/webhooks")
    app.register_blueprint(payments_bp, url_prefix="/api/v1/payments")

    @app.get("/api/v1/health")
    def health():
        # Deliberately shallow and unauthenticated (see task spec's HEALTH
        # RESPONSE section): a process-liveness check for a load balancer/
        # uptime monitor, not a readiness probe. It must stay cheap (no DB
        # query) and must never leak environment, dependency versions, or
        # any count derived from user data.
        return success_response({"status": "ok"})

    @app.get("/sitemap.xml")
    def sitemap():
        # Deliberately NOT under /api/v1 — the sitemap protocol restricts
        # a sitemap file to only listing URLs at or below its own path, so
        # nested under /api/v1 it could never validly list a page like
        # /jobs/some-slug. See deploy/nginx/*.conf.example's dedicated
        # `location = /sitemap.xml` block, which is what actually routes
        # this bare path to Gunicorn in production (the SPA fallback would
        # otherwise swallow it, same reasoning as the /media/ exception).
        from flask import Response

        from app.services.sitemap import build_sitemap_xml

        xml_bytes = build_sitemap_xml(app.config["PUBLIC_SITE_URL"])
        return Response(xml_bytes, mimetype="application/xml")

    @app.get("/robots.txt")
    def robots():
        # Same reasoning and same nginx exact-match pattern as /sitemap.xml
        # above — this is what lets the Sitemap: directive read the real
        # configured PUBLIC_SITE_URL instead of a value hard-coded into a
        # static file (see frontend/public/robots.txt's own comment: that
        # file deliberately has no Sitemap: line any more).
        from flask import Response

        from app.services.sitemap import build_robots_txt

        return Response(build_robots_txt(app.config["PUBLIC_SITE_URL"]), mimetype="text/plain")

    @app.get("/ads.txt")
    def ads_txt():
        # Google AdSense authorised-seller file, generated from the publisher
        # ID saved in Studio -> Settings -> Advertising
        # (app/services/advertising_settings.py). A plain 404 until one is
        # saved. Like the IndexNow key below, production reaches this
        # through Nginx's @spa_shell fallback (no ads.txt exists on disk).
        from flask import Response, abort

        from app.services.advertising_settings import ads_txt_body

        body = ads_txt_body()
        if body is None:
            abort(404)
        response = Response(body, mimetype="text/plain")
        response.headers["Cache-Control"] = "public, max-age=3600"
        return response

    @app.get("/<string:key>.txt")
    def indexnow_key_file(key):
        # AI Search / GEO Phase 2 — IndexNow ownership verification
        # ({PUBLIC_SITE_URL}/{INDEXNOW_KEY}.txt). Only ever answers with
        # the configured key, as bare text, when IndexNow is enabled with a
        # valid key AND the requested name matches it exactly; every other
        # *.txt name is a plain 404 (never a diagnostic, never another
        # key). /robots.txt above is a more specific static rule, so it
        # always wins over this one; this rule in turn wins over the SPA
        # catch-all below, so a .txt name never reaches the Article-slug
        # lookup. In production Nginx's `location /` try_files misses
        # (no such file on disk) and proxies here via @spa_shell.
        import hmac

        from flask import Response, abort

        from app.services.indexnow import active_indexnow_key

        configured = active_indexnow_key()
        if configured is None or not hmac.compare_digest(key.encode(), configured.encode()):
            abort(404)
        response = Response(configured, mimetype="text/plain")
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    def spa_shell_root():
        # Module 12B / SEO Phase 1: the homepage gets its own real
        # server-rendered metadata now (title/description/canonical/OG/
        # Twitter/robots/site-wide WebSite+Organization JSON-LD) — see
        # app/services/spa_shell.py's render_homepage_shell(). Still the
        # same fresh-read-of-the-built-index.html path every other route
        # uses, not a separately maintained copy.
        from app.services.spa_shell import render_homepage_shell

        return render_homepage_shell()

    @app.get("/<path:subpath>")
    def spa_shell_fallback(subpath):
        # Module 12B: in production this is only ever reached via Nginx's
        # `@spa_shell` named location (see deploy/nginx/*.conf.example),
        # i.e. only for a request that already missed every real static
        # file/asset. Here in Flask directly (as in tests, or a dev
        # server with no Nginx in front of it) Werkzeug still always
        # prefers a more specific registered route — a blueprint's
        # /api/v1/... prefix, /sitemap.xml, /robots.txt — over this
        # catch-all regardless of registration order, but resolve_spa_
        # response() still re-checks reserved prefixes itself so a path
        # with no dedicated route (bare /media/..., /assets/... when not
        # in debug mode) 404s instead of incorrectly getting an HTML
        # page back.
        from app.services.spa_shell import resolve_spa_response

        return resolve_spa_response(subpath)

    @app.after_request
    def set_security_headers(response):
        # nosniff, Referrer-Policy, X-Frame-Options, Permissions-Policy on
        # every response; HSTS in production over HTTPS; the CSP
        # (Report-Only unless CSP_MODE=enforce) on HTML documents. See
        # app/services/security_headers.py.
        from app.services.security_headers import apply_security_headers

        return apply_security_headers(response)

    if app.debug:
        # Convenience only: in local development Flask can serve MEDIA_URL
        # straight from MEDIA_ROOT so there's no need to run Nginx just to
        # preview uploads. In production, Nginx serves MEDIA_URL directly
        # from the filesystem and this route is never reached.
        from flask import send_from_directory

        @app.get(f"{app.config['MEDIA_URL']}<path:filename>")
        def media(filename):
            return send_from_directory(app.config["MEDIA_ROOT"], filename)

    return app
