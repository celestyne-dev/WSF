"""Focused technical SEO corrections (Dec 2026 production audit).

Historical article redirect backfill, the legacy /articles/<slug> hop,
system-page and landing-page first HTML, admin noindex, footer links and
empty-catalogue links. All data is fictional (example.invalid / test-only
slugs, except the three historical slugs the backfill is written for)."""
import json
import os
import re
from pathlib import Path

import pytest

from app.extensions import db

FIXTURE_INDEX_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "spa_index.html")
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

OLD_STEM = "i-love-my-stem-career-but-im-thinking-of-leaving-is-it-just-me"
OLD_ROLE = "ive-been-in-the-same-role-for-five-years-is-it-me-or-the-company"
OLD_SPONSOR = "nobody-senior-knows-my-name-how-do-i-find-a-sponsor"


@pytest.fixture(autouse=True)
def _index(app):
    app.config["SPA_INDEX_PATH"] = FIXTURE_INDEX_PATH


def _author(app):
    from app.models.people import Author

    with app.app_context():
        author = Author(name="Test Author (fictional)", slug=f"test-author-{Author.query.count() + 1}")
        db.session.add(author)
        db.session.commit()
        return author.id


def _article(app, slug, status="published", article_id=None, title="Fictional story"):
    from app.models.article import Article

    with app.app_context():
        article = Article(slug=slug, title=title, status=status, author_id=_author(app), publish_date=db.func.now(), content=[])
        if article_id is not None:
            article.id = article_id
        db.session.add(article)
        db.session.commit()
        return article.id


def _redirect(app, from_slug, to_slug):
    from app.models.article import Redirect

    with app.app_context():
        db.session.add(Redirect(from_slug=from_slug, to_slug=to_slug))
        db.session.commit()


def _redirects(app):
    from app.models.article import Redirect

    with app.app_context():
        return sorted((r.from_slug, r.to_slug, r.article_id) for r in Redirect.query.all())


def _three_destinations(app):
    return (_article(app, "why-women-leave-stem-careers", article_id=11),
            _article(app, "stuck-in-the-same-job-for-years", article_id=4),
            _article(app, "how-to-find-a-sponsor-at-work", article_id=10))


def _page(app, key, page_type="system", status="published", **extra):
    from app.models.page import Page

    with app.app_context():
        page = Page(key=key, slug=extra.pop("slug", key), page_type=page_type, title=extra.pop("title", f"{key.title()} (fictional)"),
                    status=status, subtitle=extra.pop("subtitle", "A fictional subtitle."),
                    content=extra.pop("content", [{"type": "paragraph", "text": "Fictional body text."}]), **extra)
        db.session.add(page)
        db.session.commit()
        return page.id


def _root(html):
    match = re.search(r'<div id="root">(.*?)</div>\s*(?:<script|</body>)', html, re.S)
    return match.group(1) if match else ""


def _bootstrap(html, kind="page"):
    match = re.search(rf'<script type="application/json" data-wsf-bootstrap="{kind}">(.*?)</script>', html, re.S)
    return json.loads(match.group(1)) if match else None


def _cli(app, *args):
    return app.test_cli_runner().invoke(args=["article-redirects-backfill", *args])


# --- 1. Historical redirect backfill -------------------------------------------------

class TestBackfill:
    def test_dry_run_reports_and_writes_nothing(self, app):
        _three_destinations(app)
        result = _cli(app)
        assert result.exit_code == 0, result.output
        assert "DRY RUN" in result.output
        assert result.output.count("[create]") == 3
        assert f"/{OLD_STEM} -> /why-women-leave-stem-careers" in result.output
        assert _redirects(app) == []

    def test_apply_creates_three_and_rerun_is_a_no_op(self, app):
        _three_destinations(app)
        result = _cli(app, "--apply")
        assert result.exit_code == 0, result.output
        assert "Committed 3 change(s)." in result.output
        assert _redirects(app) == sorted([
            (OLD_STEM, "why-women-leave-stem-careers", 11),
            (OLD_ROLE, "stuck-in-the-same-job-for-years", 4),
            (OLD_SPONSOR, "how-to-find-a-sponsor-at-work", 10),
        ])
        again = _cli(app, "--apply")
        assert again.exit_code == 0
        assert again.output.count("[unchanged]") == 3
        assert "Nothing to change (already applied)." in again.output
        assert len(_redirects(app)) == 3

    def test_article_content_and_dates_untouched(self, app):
        from app.models.article import Article

        _three_destinations(app)
        with app.app_context():
            before = {a.id: (a.slug, a.title, a.publish_date, a.updated_at, a.content) for a in Article.query.all()}
        _cli(app, "--apply")
        with app.app_context():
            after = {a.id: (a.slug, a.title, a.publish_date, a.updated_at, a.content) for a in Article.query.all()}
        assert before == after

    @pytest.mark.parametrize("problem", ["missing", "draft", "wrong_id", "old_is_article", "old_is_page", "conflicting_redirect"])
    def test_any_conflict_refuses_the_whole_run(self, app, problem):
        _article(app, "stuck-in-the-same-job-for-years", article_id=4)
        _article(app, "how-to-find-a-sponsor-at-work", article_id=10)
        if problem != "missing":
            _article(app, "why-women-leave-stem-careers", status="draft" if problem == "draft" else "published",
                     article_id=99 if problem == "wrong_id" else 11)
        if problem == "old_is_article":
            _article(app, OLD_ROLE, article_id=50)
        if problem == "old_is_page":
            _page(app, "fictional-page", page_type="general", slug=OLD_SPONSOR)
        if problem == "conflicting_redirect":
            _article(app, "unrelated-fictional-story", article_id=51)
            _redirect(app, OLD_SPONSOR, "unrelated-fictional-story")
        before = _redirects(app)
        result = _cli(app, "--apply")
        assert result.exit_code == 1
        assert "[conflict]" in result.output
        assert "nothing was written" in result.output
        assert _redirects(app) == before

    def test_reserved_slug_and_loop_are_conflicts(self, app):
        from app.services.historical_redirects import plan_article_redirects

        _article(app, "fictional-destination", article_id=60)
        with app.app_context():
            plan = plan_article_redirects([("about", "fictional-destination", 60),
                                           ("fictional-destination", "fictional-destination", 60)])
        assert [e["action"] for e in plan] == ["conflict", "conflict"]
        assert "reserved" in plan[0]["detail"]
        assert "loop" in plan[1]["detail"] or "owned" in plan[1]["detail"]

    def test_redirect_from_destination_is_refused(self, app):
        from app.services.historical_redirects import plan_article_redirects

        _article(app, "fictional-destination", article_id=60)
        _redirect(app, "fictional-destination", "fictional-old")
        with app.app_context():
            plan = plan_article_redirects([("fictional-old", "fictional-destination", 60)])
        assert plan[0]["action"] == "conflict"

    def test_chained_redirect_is_repointed_to_one_hop(self, app):
        from app.services.historical_redirects import apply_article_redirects

        _article(app, "fictional-destination", article_id=60)
        _redirect(app, "fictional-older", "fictional-old")
        with app.app_context():
            plan, changed = apply_article_redirects([("fictional-old", "fictional-destination", 60)])
        assert changed and plan[0]["repoint"] == ["fictional-older"]
        assert ("fictional-older", "fictional-destination", None) in _redirects(app)

    def test_report_links_is_read_only_and_names_the_field(self, app):
        from app.models.people import Person

        _three_destinations(app)
        with app.app_context():
            db.session.add(Person(name="Fictional Person", slug="fictional-person", status="published", bio=[
                {"type": "paragraph", "text": f'Read <a href="/articles/{OLD_STEM}">this</a>.'}]))
            db.session.commit()
        result = _cli(app, "--report-links")
        assert result.exit_code == 0, result.output
        assert "people #" in result.output and "(fictional-person, status=published) field bio" in result.output
        assert _redirects(app) == []


# --- 2. Legacy /articles/<slug> routing -----------------------------------------------

class TestLegacyArticleRoute:
    def test_old_slug_goes_straight_to_canonical_article(self, app, client):
        _article(app, "fictional-new-slug")
        _redirect(app, "fictional-old-slug", "fictional-new-slug")
        resp = client.get("/articles/fictional-old-slug")
        assert resp.status_code == 301
        assert resp.headers["Location"].endswith("/fictional-new-slug")
        flat = client.get("/fictional-old-slug")
        assert flat.status_code == 301 and flat.headers["Location"].endswith("/fictional-new-slug")

    def test_live_article_and_unknown_slug_keep_the_flat_rewrite(self, app, client):
        _article(app, "fictional-live")
        assert client.get("/articles/fictional-live").headers["Location"].endswith("/fictional-live")
        unknown = client.get("/articles/fictional-unknown")
        assert unknown.status_code == 301 and unknown.headers["Location"].endswith("/fictional-unknown")
        assert client.get("/fictional-unknown").status_code == 404

    def test_redirect_to_unpublished_article_is_not_followed_early(self, app, client):
        _article(app, "fictional-draft", status="draft")
        _redirect(app, "fictional-old", "fictional-draft")
        resp = client.get("/articles/fictional-old")
        assert resp.headers["Location"].endswith("/fictional-old")

    def test_backfilled_historical_url_is_one_hop(self, app, client):
        _three_destinations(app)
        _cli(app, "--apply")
        resp = client.get(f"/articles/{OLD_SPONSOR}")
        assert resp.status_code == 301
        assert resp.headers["Location"].endswith("/how-to-find-a-sponsor-at-work")
        assert client.get("/how-to-find-a-sponsor-at-work").status_code == 200


# --- 3. System pages -------------------------------------------------------------------

LEGAL_CONTENT = [
    {"type": "paragraph", "text": "This fictional policy explains things."},
    {"type": "heading", "level": 2, "text": "Information we collect"},
    {"type": "paragraph", "text": 'See <a href="/cookies">cookies</a>.'},
    {"type": "heading", "level": 3, "text": "Cookies"},
    {"type": "list", "style": "number", "items": ["First", "Second"]},
]


class TestSystemPages:
    def test_legal_page_has_h1_content_toc_dates_and_bootstrap(self, app, client):
        from datetime import date, datetime, timezone

        _page(app, "privacy", title="Privacy Policy", content=LEGAL_CONTENT, effective_date=date(2026, 10, 1),
              last_reviewed_at=datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc),
              seo={"title": "Privacy | WSF", "description": "How we handle data."})
        html = client.get("/privacy").get_data(as_text=True)
        root = _root(html)
        assert re.search(r'<h1 id="document-top" tabindex="-1" class="[^"]*">Privacy Policy</h1>', root)
        assert 'id="information-we-collect"' in root and 'id="cookies"' in root
        assert '<a href="#information-we-collect"' in root
        assert "Effective date:" in root and "October 1, 2026" in root
        assert "Last reviewed:" in root and "November 20, 2026" in root
        assert '<a href="/cookies">cookies</a>' in root
        assert "<ol" in root and "Second" in root
        boot = _bootstrap(html)
        assert boot["key"] == "privacy" and boot["data"]["title"] == "Privacy Policy"
        assert boot["data"]["effective_date"] == "2026-10-01"
        assert "status" not in boot["data"] and "internal_name" not in boot["data"]
        head = html.split("</head>")[0]
        assert "<title>Privacy | WSF</title>" in head
        assert 'rel="canonical" href="' in head and '/privacy"' in head
        assert '"BreadcrumbList"' in head and "Privacy Policy" in head

    def test_dates_absent_when_unset(self, app, client):
        _page(app, "terms", title="Terms of Use", content=LEGAL_CONTENT)
        root = _root(client.get("/terms").get_data(as_text=True))
        assert "Terms of Use</h1>" in root and "Effective date" not in root and "Last reviewed" not in root

    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_unpublished_system_page_leaks_nothing(self, app, client, status):
        _page(app, "cookies", status=status, title="Secret fictional cookies draft", content=[
            {"type": "paragraph", "text": "DRAFT-ONLY-TEXT"}])
        resp = client.get("/cookies")
        html = resp.get_data(as_text=True)
        assert resp.status_code == 200
        assert "DRAFT-ONLY-TEXT" not in html and "Secret fictional" not in html
        assert _bootstrap(html) is None

    def test_explicit_noindex_is_kept(self, app, client):
        _page(app, "editorial-policy", title="Editorial Policy", seo={"robots": "noindex, follow"})
        head = client.get("/editorial-policy").get_data(as_text=True).split("</head>")[0]
        assert 'name="robots" content="noindex, follow"' in head

    def test_about_page_sections(self, app, client):
        _page(app, "about", title="About Women Shaping Futures", content=[
            {"type": "heading", "level": 2, "text": "Our mission"},
            {"type": "paragraph", "text": "Fictional mission text."},
            {"type": "heading", "level": 2, "text": "What we do"},
            {"type": "list", "style": "bullet", "items": ["Stories", "Learning"]},
            {"type": "heading", "level": 2, "text": "Our standards"},
            {"type": "paragraph", "text": "Fictional standards text."},
        ])
        root = _root(client.get("/about").get_data(as_text=True))
        assert root.count("<h1") == 1 and "About Women Shaping Futures</h1>" in root
        assert '<p class="eyebrow">About Us</p>' in root
        assert "Our mission</h2>" in root and "Fictional mission text." in root
        assert ">01</p>" in root and ">02</p>" in root and "Learning</p>" in root
        assert "bg-plum-700" in root and "Fictional standards text." in root

    def test_contact_page_has_routes_but_no_form_or_submissions(self, app, client):
        from app.models.contact import ContactInquiry

        _page(app, "contact", title="Contact Us", content=[{"type": "paragraph", "text": "Fictional contact intro."}])
        with app.app_context():
            columns = {c.name for c in ContactInquiry.__table__.columns}
            assert "message" in columns
        html = client.get("/contact").get_data(as_text=True)
        root = _root(html)
        assert "Contact Us</h1>" in root and "Fictional contact intro." in root
        for path in ("/partnerships", "/advertise", "/submit", "/nominate", "/mentorship"):
            assert f'href="{path}"' in root
        assert "Send us a message</h2>" in root
        assert "<form" not in root and "<input" not in root and "csrf" not in root.lower()

    def test_contact_routes_match_the_react_page(self):
        from app.services.prerender import CONTACT_SPECIALIZED_ROUTES

        jsx = (FRONTEND / "pages" / "ContactPage.jsx").read_text()
        for label, description, to in CONTACT_SPECIALIZED_ROUTES:
            assert f"{{ label: '{label}', description: '{description}', to: '{to}' }}" in jsx

    def test_general_policy_page_uses_legal_layout(self, app, client):
        from datetime import date

        _page(app, "refund-policy", page_type="general", title="Refund Policy", content=LEGAL_CONTENT,
              effective_date=date(2026, 9, 2))
        root = _root(client.get("/refund-policy").get_data(as_text=True))
        assert "data-legal-document" in root and "September 2, 2026" in root and 'id="cookies"' in root


# --- 4. Landing pages ------------------------------------------------------------------

class TestLandingPages:
    @pytest.mark.parametrize("path,h1", [("/partnerships", "Reach Women Shaping the Future"),
                                         ("/nominate", "Nominate a Woman"), ("/submit", "Submit Your Story"),
                                         ("/directory/submit", "Submit Your Business")])
    def test_static_landing_pages_have_an_h1_and_no_form(self, client, path, h1):
        root = _root(client.get(path).get_data(as_text=True))
        assert root.count("<h1") == 1 and f"{h1}</h1>" in root
        assert "<form" not in root and "<input" not in root

    def test_landing_copy_matches_react(self):
        from app.services.prerender import PARTNERSHIP_FORMATS, PARTNERSHIPS_HEADER, SUBMISSION_PAGE_HEADERS

        partnerships = (FRONTEND / "pages" / "PartnershipsPage.jsx").read_text()
        for part in PARTNERSHIPS_HEADER:
            assert f'"{part}"' in partnerships
        for title, description in PARTNERSHIP_FORMATS:
            assert f"{{ title: '{title}', description: '{description}' }}" in partnerships
        for subpath, file in (("nominate", "NominatePage"), ("submit", "SubmitStoryPage"), ("directory/submit", "DirectorySubmitPage")):
            jsx = (FRONTEND / "pages" / f"{file}.jsx").read_text()
            for part in SUBMISSION_PAGE_HEADERS[subpath]:
                assert f'"{part}"' in jsx

    def test_advertise_and_community_render_only_when_published(self, app, client):
        from app.models.cms import AdvertiseOffering, AdvertisePage
        from app.models.community import CommunityPage

        with app.app_context():
            db.session.add(AdvertisePage(id=1, status="draft", hero_heading="Fictional ad heading",
                                         intro_content=[{"type": "paragraph", "text": "Fictional ad intro."}]))
            db.session.add(CommunityPage(id=1, status="published", hero_heading="Fictional community",
                                         benefits=[{"title": "Fictional benefit", "description": "Real words."}],
                                         faq=[{"question": "Fictional question?", "answer": "Fictional answer."}]))
            db.session.commit()
        assert "Fictional ad" not in _root(client.get("/advertise").get_data(as_text=True))
        community = _root(client.get("/community").get_data(as_text=True))
        assert "Fictional community</h1>" in community and "Fictional benefit" in community
        assert "Fictional question?" in community and "<form" not in community
        with app.app_context():
            page = db.session.get(AdvertisePage, 1)
            page.status = "published"
            db.session.add(AdvertiseOffering(name="Fictional newsletter slot", status="active", features=["One send"]))
            db.session.add(AdvertiseOffering(name="Fictional inactive slot", status="hidden"))
            db.session.commit()
        advertise = _root(client.get("/advertise").get_data(as_text=True))
        assert "Fictional ad heading</h1>" in advertise and "Fictional ad intro." in advertise
        assert "Fictional newsletter slot" in advertise and "One send" in advertise
        assert "Fictional inactive slot" not in advertise


# --- 5. Admin noindex and robots.txt ---------------------------------------------------

class TestAdminNoindex:
    @pytest.mark.parametrize("path", ["/admin", "/admin/", "/admin/articles", "/admin/pages/3"])
    def test_admin_routes_are_noindex_nofollow(self, client, path):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers["X-Robots-Tag"] == "noindex, nofollow"
        head = resp.get_data(as_text=True).split("</head>")[0]
        assert head.count('name="robots"') == 1 and 'content="noindex, nofollow"' in head
        assert '<div id="root"></div>' in resp.get_data(as_text=True)

    def test_public_pages_have_no_x_robots_header(self, client):
        assert "X-Robots-Tag" not in client.get("/events").headers

    def test_robots_txt_lets_crawlers_see_the_noindex_and_sitemap_has_no_admin(self, client):
        robots = client.get("/robots.txt").get_data(as_text=True)
        assert "Disallow: /admin" not in robots
        assert "/admin" not in client.get("/sitemap.xml").get_data(as_text=True)


# --- 6. Footer links and empty catalogues ---------------------------------------------

class TestDiscoverability:
    def test_footer_links_are_in_the_first_html(self, app, client):
        from app.services.footer import heal_footer_defaults

        _page(app, "privacy", title="Privacy Policy")
        with app.app_context():
            heal_footer_defaults()
        root = _root(client.get("/privacy").get_data(as_text=True))
        footer = root.split("data-wsf-prerender-footer", 1)[1]
        assert '<nav aria-label="Footer">' in footer
        assert re.search(r'<a href="/[a-z]', footer)

    @pytest.mark.parametrize("path,kind", [("/events", "events"), ("/opportunities", "opportunities"), ("/shop", "shop"),
                                           ("/directory", "directory"), ("/organizations", "organizations")])
    def test_empty_catalogues_link_to_related_sections(self, client, path, kind):
        from app.services.prerender import CATALOGUE_EMPTY_LINKS

        root = _root(client.get(path).get_data(as_text=True))
        for to, _label in CATALOGUE_EMPTY_LINKS[kind]:
            assert f'href="{to}"' in root

    def test_empty_links_match_react(self):
        from app.services.prerender import CATALOGUE_EMPTY_LINKS

        js = (FRONTEND / "constants" / "catalogueEmptyLinks.js").read_text()
        for kind, links in CATALOGUE_EMPTY_LINKS.items():
            block = js.split(f"  {kind}: [", 1)[1].split("],", 1)[0]
            assert re.findall(r"to: '([^']+)', label: '([^']+)'", block) == list(links)


# --- 7. Plain-text fields are escaped once (pre-existing double escape) ---------------

def test_heading_ampersand_is_escaped_once_and_anchor_matches_react(app, client):
    _page(app, "privacy", title="Privacy Policy", content=[
        {"type": "heading", "level": 2, "text": "Sourcing & fact-checking"},
        {"type": "paragraph", "text": "Fictional text."},
        {"type": "blockquote", "text": "A quote", "attribution": "Ada & Grace"},
    ])
    root = _root(client.get("/privacy").get_data(as_text=True))
    assert "&amp;amp;" not in root
    # utils/headingToc.js slugifyHeading("Sourcing & fact-checking") === "sourcing-fact-checking"
    assert 'id="sourcing-fact-checking"' in root and 'href="#sourcing-fact-checking"' in root
    assert ">Sourcing &amp; fact-checking</h2>" in root and "Ada &amp; Grace" in root
