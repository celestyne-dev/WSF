"""First-paint layout consistency, batch 2 (regression): the server HTML for the Resources
listing, a People profile, WSF Circle, a Learning program and a Shop product is the matching
React page's first frame, so React's first commit no longer replaces a generic text layout
(visible flash, H1 jumping down the page, mobile images appearing above the title late).

Viewer-dependent controls (Circle plan actions, course enrolment/purchase, WSF checkout
buttons, Save, Share) are reserved as empty, inert space — never a Buy, Enroll or membership
control before the page knows the viewer. Learning curricula stay title-free. FICTIONAL data.
"""
import re

from app.services import first_paint as fp
from tests.test_first_paint import FRONTEND_SRC, needs_frontend

PLANS = [
    {"slug": "monthly", "name": "Fictional Monthly", "shortDescription": "Monthly pitch.", "billingInterval": "monthly",
     "prices": [{"currency": "USD", "formatted": "$19.00", "checkoutAvailable": True, "paymentMethods": [{"label": "Card"}]}],
     "defaultCurrency": "USD", "benefits": ["Member events"], "availability": {}},
    {"slug": "yearly", "name": "Fictional Yearly", "billingInterval": "yearly",
     "prices": [{"currency": "USD", "formatted": "$190.00", "checkoutAvailable": True}], "defaultCurrency": "USD",
     "benefits": ["Bonus vault"], "availability": {}, "checkoutUrl": "https://checkout.example.invalid/SECRET"},
]
RESOURCE = {"slug": "fictional-kit", "name": "Fictional Kit", "type": "Toolkit", "accessType": "premium", "isPremium": True,
            "prices": [{"currency": "USD", "formatted": "$15.00"}], "defaultCurrency": "USD", "downloadCount": 3}
PERSON = {
    "slug": "fictional-person", "name": "Fictional Person", "pronouns": "she/her", "title": "Chief Executive Officer",
    "organization": {"slug": "fictional-org", "name": "Fictional Org"}, "profession": "Founder", "location": "Nairobi, Kenya",
    "industry": "Fintech", "short_bio": "A short bio.", "expertise": ["Leadership"], "featured_quote": "A quote.",
    "bio": "A legacy one-paragraph biography.", "career_timeline": [{"year": "2020", "title": "Founded Fictional Org"}],
    "achievements": [{"text": "An achievement"}], "awards": [{"name": "An award", "issuer": "Fictional Body"}],
    "social": {"linkedin": "fictional"}, "website": "https://example.invalid", "series": [{"slug": "s", "name": "A Series"}],
    "photo": {"public_url": "/media/portrait.webp", "alt_text": "Portrait alt", "credit": "Fictional Studio"},
}
PROGRAM = {
    "slug": "fictional-course", "title": "Fictional Course", "subtitle": "A subtitle.", "program_type": "course",
    "difficulty_level": "beginner", "delivery_mode": "self_paced", "access_type": "product", "viewerCanAccess": False,
    "purchase": {"formatted": "$49.00", "checkoutAvailable": True, "checkoutMode": "account", "viewerOwns": False},
    "stats": {"moduleCount": 2, "lessonCount": 3, "totalMinutes": 75, "formatLabel": "Text-based"},
    "learning_outcomes": ["Outcome one"], "prerequisites": ["None"], "lifetimeIncluded": True,
    "hero_media": {"public_url": "/media/hero.webp", "caption": "A caption", "credit": "Fictional Studio"},
    "learningComponents": {"videos": 1}, "completionSummary": {"requirements": ["Complete every lesson"]},
    "finalAssessment": {"questionCount": 5, "passingScore": 70},
    "modules": [{"title": "PROTECTED-MODULE", "lessons": [{"title": "PROTECTED-LESSON", "body": "PROTECTED-BODY"}]}],
}
PRODUCT = {"slug": "workbook", "name": "Fictional Workbook", "short_description": "Pitch.", "type": "digital", "price": 15,
           "currency": "USD", "price_visible": True, "is_available": True, "status": "active",
           "cover_media": {"public_url": "/media/cover.webp"}, "images": [{"media": {"public_url": "/media/p1.webp"}}],
           "purchase": {"destination": "resource", "targetSlug": "know-your-worth", "guestCheckout": True,
                        "prices": [{"currency": "USD", "formatted": "$15.00"}], "defaultCurrency": "USD"}}
EXTERNAL = {**PRODUCT, "slug": "planner", "name": "Partner Planner", "type": "physical", "price": 40, "images": [],
            "purchase": {"destination": "external", "url": "https://shop.example.invalid/planner"}}


def _circle(plans=PLANS):
    return fp.render_circle(plans, "Choose Monthly for flexibility. Choose Yearly for ongoing career growth and exclusive annual-member bonuses.",
                            lambda plan: "")


def _resources():
    return fp.render_resources_index({"featured": [RESOURCE], "latest": [RESOURCE, {**RESOURCE, "slug": "b", "downloadCount": 9}],
                                      "types": ["Toolkit", "Workbook"]})


def _learning(program=PROGRAM):
    return fp.render_learning_detail(program, "<p>Overview.</p>", lifetime_on_sale=False)


def _all_renders():
    return [_circle(), _circle([]), _resources(), fp.render_resources_index({"featured": [], "latest": [], "types": []}),
            fp.render_person(PERSON), _learning(), _learning({**PROGRAM, "access_type": "free", "purchase": None, "hero_media": None}),
            fp.render_product_detail(PRODUCT, "<p>Body.</p>"), fp.render_product_detail(EXTERNAL, ""),
            fp.render_product_detail({**PRODUCT, "cover_media": None, "images": [], "is_available": False, "purchase": None}, "")]


# --- contract with the React sources -----------------------------------------------------------

@needs_frontend
def test_copied_class_strings_exist_in_the_react_pages():
    pairs = {
        "components/ui/PageHeader.jsx": (fp.PAGE_HEADER_WRAP, fp.PAGE_HEADER_H1, fp.PAGE_HEADER_DESC),
        "components/ui/FilterSelect.jsx": (fp.FILTER_SELECT_LABEL, fp.FILTER_SELECT),
        "pages/ResourcesPage.jsx": (fp.RESOURCES_GRID, fp.RESOURCES_SEARCH_INPUT, "mt-14 border-t border-taupe-200 pt-12",
                                    "flex flex-wrap items-center gap-3 border-b border-taupe-200 pb-8"),
        "pages/CirclePage.jsx": (fp.CIRCLE_BENEFIT_CARD, fp.CIRCLE_PLAN_GRID, fp.CIRCLE_H2, fp.CIRCLE_INTRO, fp.CIRCLE_PLAN_TAG),
        "components/ui/PageLoader.jsx": (fp.SECTION_LOADING_RESERVE,),
        "pages/PersonProfilePage.jsx": (fp.PERSON_HERO_GRID, fp.PERSON_PHOTO, fp.PERSON_H1, fp.PERSON_BODY_GRID,
                                        fp.PERSON_SECTION_H2, fp.PERSON_PLAIN_LIST, fp.PERSON_SOCIAL_LINK),
        "pages/LearningProgramDetailPage.jsx": (fp.LEARNING_H1, fp.LEARNING_LABEL, fp.LEARNING_BODY_GRID),
        "pages/ProductDetailPage.jsx": (fp.PRODUCT_GRID, fp.PRODUCT_H1, fp.PRODUCT_CTA),
    }
    for path, classes in pairs.items():
        source = (FRONTEND_SRC / path).read_text()
        for cls in classes:
            assert cls in source, (path, cls)
    # Same copy as the React constants.
    circle = (FRONTEND_SRC / "pages/CirclePage.jsx").read_text()
    for title, text in fp.CIRCLE_BENEFITS:
        assert title in circle and text in circle
    plans = (FRONTEND_SRC / "utils/circlePlans.js").read_text()
    assert "Choose Yearly for ongoing career growth and exclusive annual-member bonuses." in plans


@needs_frontend
def test_social_icon_paths_are_the_react_component_paths():
    source = (FRONTEND_SRC / "components/ui/SocialIcon.jsx").read_text()
    for name, path in fp.SOCIAL_ICON_PATHS.items():
        assert f"{name}:\n    '{path}'" in source, name


@needs_frontend
def test_every_batch_two_class_token_exists_in_the_react_sources():
    corpus = " ".join(p.read_text() for p in FRONTEND_SRC.rglob("*.js*"))
    tokens = {t for html in _all_renders() for value in re.findall(r'class="([^"]*)"', html) for t in value.split()}
    missing = sorted(t for t in tokens if not t.startswith("lucide")
                     and not re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", corpus))
    assert missing == []


def test_every_render_has_one_h1_and_no_hidden_text():
    for html in _all_renders():
        assert html.count("<h1") == 1
        visible = re.sub(r"<svg\b.*?</svg>", "", html, flags=re.S).lower()
        for hidden in (" hidden", "display:none", "visibility:hidden", 'aria-hidden="true"', "<noscript"):
            # aria-hidden only ever on decorative icons (stripped) and the "→" glyph.
            assert hidden not in visible.replace('<span aria-hidden="true">→</span>', ""), hidden


# --- Circle --------------------------------------------------------------------------------------

def test_circle_is_the_react_layout_with_usd_prices_and_reserved_actions():
    html = _circle()
    assert html.startswith('<main data-wsf-prerender="circle" class="flex-1">')
    assert '$19.00<span class="ml-1 text-sm font-normal text-charcoal-600/70">/ month</span>' in html
    assert '$190.00<span class="ml-1 text-sm font-normal text-charcoal-600/70">/ year</span>' in html
    assert "Payment options: Card" in html and "Member events" in html and "Yearly member extras" in html
    assert html.count(f'<span class="{fp.CONTROL_RESERVE}">&#8203;</span>') == 2
    for text in ("Why WSF Circle", "Explore what&#x27;s inside WSF Circle", "Yearly Member Bonus Vault"):
        assert text in html
    # No viewer-specific state, no action before the viewer is known, no checkout URL.
    for absent in ("Choose this plan", "Pay securely", "Sign in", "Manage membership", "You're a WSF Circle member",
                   "SECRET", "/register", "KES"):
        assert absent not in html, absent


def test_full_plan_shows_its_public_status_instead_of_an_action():
    html = _circle([{**PLANS[0], "availability": {"limited": True, "full": True}}])
    assert "This plan is currently full" in html and fp.CONTROL_RESERVE not in html


# --- Resources listing ---------------------------------------------------------------------------

def test_resources_listing_bands_filters_and_no_duplicates():
    html = _resources()
    assert html.startswith('<main data-wsf-prerender="resources-index" class="flex-1">')
    assert [h for h in re.findall(r"<h2[^>]*>([^<]+)</h2>", html)] == [
        "Featured", "Most downloaded", "Latest resources", "Get new guides and toolkits in your inbox"]
    # Most downloaded = the latest batch sorted by downloads, as the page does.
    popular = html.split(">Most downloaded<")[1].split("</section>")[0]
    assert popular.index('href="/resources/b"') < popular.index('href="/resources/fictional-kit"')
    assert '<option value="Toolkit">Toolkit</option>' in html and '<option value="circle_yearly">Yearly Member Bonuses</option>' in html
    assert "Recover your purchases" in html and ">$15.00<" in html and "KES" not in html
    empty = fp.render_resources_index({"featured": [], "latest": [], "types": []})
    assert "No resources published yet" in empty and "<section class=\"mt-12\">" not in empty


# --- People profile ------------------------------------------------------------------------------

def test_person_profile_is_the_react_hero_and_body():
    html = fp.render_person(PERSON)
    assert html.startswith('<main data-wsf-prerender="person" class="flex-1">')
    assert re.search(r'<img src="/media/portrait.webp"[^>]*alt="Portrait alt" width="440" height="550"', html)
    assert f'class="{fp.PERSON_PHOTO}"' in html
    assert '>Fictional Person <span class="text-xl font-normal text-charcoal-600/60">(she/her)</span></h1>' in html
    assert 'Chief Executive Officer at <a href="/organizations/fictional-org"' in html
    for text in ("Founder", "Nairobi, Kenya · Fintech", "A short bio.", "Leadership", "A quote.", "About",
                 "A legacy one-paragraph biography.", "Career Timeline", "An achievement", "An award — Fictional Body",
                 'href="https://linkedin.com/in/fictional"', "Featured in", 'href="/series/s"'):
        assert text in html, text
    # Biography paragraphs use the person variant.
    assert '<p class="mt-5 font-sans text-lg leading-[1.8] text-charcoal' in html


# --- Learning program ----------------------------------------------------------------------------

def test_learning_detail_never_contains_curriculum_titles_or_purchase_controls():
    html = _learning()
    assert html.startswith('<main data-wsf-prerender="learning" class="flex-1">')
    for secret in ("PROTECTED-MODULE", "PROTECTED-LESSON", "PROTECTED-BODY", "Buy course", "$49.00", "Sign in", "/checkout/",
                   "Enroll", "Start course"):
        assert secret not in html, secret
    assert html.count('<li><div class="rounded-card border border-taupe-200 bg-white px-5 py-4">') == 2 and "Module" not in html
    assert "Lessons open once you have access to this course." in html
    # Hero image first on mobile, beside the text on desktop, with its caption and credit.
    assert '<div class="order-first lg:order-none"><figure class="w-full"><img src="/media/hero.webp"' in html
    assert 'A caption <span class="text-charcoal-600/80">— Fictional Studio</span>' in html
    for text in ("Self-paced · Text-based · Beginner", "2 modules · 3 lessons · Approx. 1 hr 15 min", "Premium course",
                 "What you&#x27;ll learn", "Outcome one", "1 video", "5 questions · pass mark 70%", "Before you start"):
        assert text in html, text
    # The signed-out CTA shape (button + helper line) is reserved.
    assert f'<span class="{fp.CONTROL_RESERVE}">&#8203;</span><p class="mt-2 text-sm">&#8203;</p>' in html


def test_free_and_circle_learning_access_lines():
    free = _learning({**PROGRAM, "access_type": "free", "purchase": None, "registrationRequired": True})
    assert ">Free · account required</p>" in free and '<p class="mt-2 max-w-md text-xs">&#8203;</p>' in free
    circle = _learning({**PROGRAM, "access_type": "circle_only", "purchase": None,
                        "circleInclusion": {"included": True, "label": "Included with WSF Circle Monthly and Yearly"}})
    assert ">Included with WSF Circle</p>" in circle and "Included with WSF Circle Monthly and Yearly" in circle
    assert "Lessons open once you start the course as a WSF Circle member." in circle


# --- Shop product --------------------------------------------------------------------------------

def test_product_internal_destination_is_reserved_external_is_preserved():
    internal = fp.render_product_detail(PRODUCT, "<p>Body.</p>")
    assert '<span class="font-serif text-2xl font-semibold text-charcoal">$15.00</span>' in internal
    assert re.search(r'<img src="/media/cover.webp"[^>]*width="900" height="900" loading="eager" fetchpriority="high"', internal)
    assert f'<span class="{fp.CONTROL_RESERVE} mt-5">&#8203;</span>' in internal
    for absent in ("Buy now", "/checkout/", 'href="/resources/know-your-worth"'):
        assert absent not in internal, absent
    external = fp.render_product_detail(EXTERNAL, "")
    assert '<a href="https://shop.example.invalid/planner" target="_blank" rel="noreferrer" class="btn-primary mt-5 inline-flex">' in external
    assert "Buy now</a>" in external and "$40.00" in external
    unavailable = fp.render_product_detail({**PRODUCT, "cover_media": None, "images": [], "is_available": False, "purchase": None}, "")
    assert "No image" in unavailable and "Currently unavailable" in unavailable and fp.CONTROL_RESERVE not in unavailable


def test_hard_loaded_pages_use_the_new_renderers(client, app):
    from app.extensions import db
    from app.models.learning import LearningModule, LearningProgram

    with app.app_context():
        program = LearningProgram(slug="fp-course", title="FP Course", status="published", access_type="circle_only",
                                  learning_outcomes=["An outcome"])
        db.session.add(program)
        db.session.flush()
        db.session.add(LearningModule(learning_program_id=program.id, title="SECRET-MODULE-TITLE", sort_order=0))
        db.session.commit()
    root = client.get("/learning/fp-course").get_data(as_text=True)
    assert 'data-wsf-prerender="learning" class="flex-1"' in root and "An outcome" in root
    assert "SECRET-MODULE-TITLE" not in root
    resources = client.get("/resources").get_data(as_text=True)
    assert 'data-wsf-prerender="resources-index" class="flex-1"' in resources and "Recover your purchases" in resources
    circle = client.get("/circle").get_data(as_text=True)
    assert 'data-wsf-prerender="circle" class="flex-1"' in circle and "Why WSF Circle" in circle
