"""Resource detail first paint (regression): the server HTML for /resources/<slug> is
ResourceDetailPage.jsx's first frame — cover + preview strip, eyebrow, H1, subtitle, byline,
meta line, the authoritative price, the Circle line, the description — instead of a generic
text layout that React's first commit replaced (visible flash, cover appearing late).

Viewer-dependent controls (Save, the purchase/download CTA, Share) are reserved as empty,
inert space: the server HTML is the same anonymous page for every viewer, so it never shows
a Buy, Download or "Purchased" control. FICTIONAL data.
"""
import re
import uuid

import pytest

from app.extensions import db
from app.services import first_paint as fp
from tests.conftest import auth_headers
from tests.test_first_paint import FRONTEND_SRC, needs_frontend
from tests.test_spa_shell_structured_data_phase2a import _structured_data_json_by_attr
from tests.test_usd_only_pricing import _register, _resource, _root, protected_root, usd_only  # noqa: F401

PREMIUM_PAYLOAD = {
    "slug": "fictional-kit", "name": "Fictional Kit", "subtitle": "A fictional subtitle.", "type": "Toolkit",
    "format": {"label": "Workbook"}, "featured": True, "sponsored": True, "sponsor": {"name": "Fictional Org"},
    "author": {"slug": "fictional-author", "name": "Fictional Author"}, "accessType": "premium", "guestCheckout": True,
    "fileFormat": "PDF", "pageCount": 12, "estimatedTime": {"label": "30 min"}, "shortDescription": "Short pitch.",
    "prices": [{"currency": "USD", "amountMinor": 1500, "formatted": "$15.00", "checkoutAvailable": True}],
    "defaultCurrency": "USD",
    "coverMedia": {"public_url": "/media/cover.webp", "alt_text": "Cover alt"},
    "images": [{"id": 1, "position": 1, "media": {"public_url": "/media/p1.webp"}}],
}
BODY = [{"type": "heading", "level": 2, "text": "Inside"}, {"type": "paragraph", "text": "Lead."},
        {"type": "list", "style": "bullet", "items": ["One", "Two"]}, {"type": "list", "style": "number", "items": ["A"]}]


def _render(payload=PREMIUM_PAYLOAD, body=BODY):
    from app.services.prerender import render_content_blocks

    return fp.render_resource_detail(payload, render_content_blocks(body, variant="resource"))


# --- contract with the React sources -----------------------------------------------------------

@needs_frontend
def test_copied_class_strings_exist_in_resource_detail_page():
    page = (FRONTEND_SRC / "pages/ResourceDetailPage.jsx").read_text()
    for cls in (fp.RESOURCE_HERO_GRID, fp.RESOURCE_H1, fp.RESOURCE_SUBTITLE, fp.RESOURCE_PRICE, fp.RESOURCE_BODY_WRAP,
                fp.RESOURCE_MEMBERSHIP_NOTE, fp.RESOURCE_PREMIUM_LINE, "overflow-hidden border border-taupe-200 shadow-card",
                "mt-3 flex gap-2 overflow-x-auto scrollbar-none pb-1", "h-[100px] w-20 object-cover",
                "mt-5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-charcoal-600/70",
                "mt-8 flex items-center gap-3 border-t border-taupe-200 pt-5"):
        assert cls in page, cls
    content = (FRONTEND_SRC / "components/article/ArticleContent.jsx").read_text()
    for cls in ("mt-6 max-w-[880px] list-none divide-y divide-taupe-200",
                "flex items-start gap-3 py-2.5 font-sans text-[1.0625rem] leading-[1.7] text-charcoal"):
        assert cls in content, cls


@needs_frontend
def test_every_resource_first_paint_class_token_exists_in_the_react_sources():
    corpus = " ".join(p.read_text() for p in FRONTEND_SRC.rglob("*.js*"))
    html = _render() + _render({**PREMIUM_PAYLOAD, "accessType": "email_gate", "images": [], "coverMedia": None})
    tokens = {t for value in re.findall(r'class="([^"]*)"', html) for t in value.split()}
    missing = sorted(t for t in tokens if not t.startswith("lucide")
                     and not re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", corpus))
    assert missing == []


def test_layout_pieces_and_reserved_space():
    html = _render()
    assert html.startswith('<main data-wsf-prerender="resource" class="flex-1">')
    assert html.count("<h1") == 1 and ">Fictional Kit</h1>" in html
    # Cover: the one priority image, with intrinsic dimensions (no shift when it loads).
    assert html.count('fetchpriority="high"') == 1
    assert re.search(r'<img src="/media/cover.webp"[^>]*width="800" height="1000" loading="eager" fetchpriority="high"', html)
    # Preview thumbnails are lazy (never preloaded).
    assert html.count('loading="lazy"') == 2 and "Preview inside" in html
    for text in ("Workbook", "Featured", "A fictional subtitle.", 'href="/authors/fictional-author"', "Sponsored",
                 "Estimated time: 30 min", "PDF", "12 pages", "$15.00", "Included with an active WSF Circle membership.",
                 'href="/circle"', "Short pitch.", 'aria-current="page">Fictional Kit</span>'):
        assert text in html, text
    # The standalone price appears once; the CTA slot is an empty, inert box.
    assert len(re.findall(r">\$15\.00<", html)) == 1
    assert f'<span class="{fp.RESOURCE_CTA_PLACEHOLDER}">&#8203;</span>' in html
    for control in ("Buy", "Download", "Purchased", "/checkout/", "Sign in", "<button type=\"submit\""):
        assert control not in html, control


def test_missing_cover_uses_the_shared_placeholder_at_the_same_size():
    html = _render({**PREMIUM_PAYLOAD, "coverMedia": None, "images": []})
    assert re.search(r'<img src="data:image/svg\+xml;utf8,[^"]+"[^>]*width="800" height="1000" loading="eager"', html)
    assert "Preview inside" not in html


def test_non_premium_and_circle_price_lines():
    assert '>Free</p>' in _render({**PREMIUM_PAYLOAD, "accessType": "direct_download"})
    assert '>Included with WSF Circle</p>' in _render({**PREMIUM_PAYLOAD, "accessType": "circle_only"})
    yearly = _render({**PREMIUM_PAYLOAD, "accessType": "circle_only", "circleAccessLevel": "yearly_members"})
    assert '>Included with Yearly &amp; Lifetime WSF Circle</p>' in yearly
    assert "Included with an active WSF Circle membership." not in yearly


# --- hard-loaded page ------------------------------------------------------------------------------

def _with_media(app, slug, cover=True, previews=2):
    from app.models.media import Media
    from app.models.resource import Resource, ResourceImage

    with app.app_context():
        r = Resource.query.filter_by(slug=slug).one()
        r.description = BODY
        r.page_count, r.file_format = 32, "PDF"

        def media(name):
            m = Media(original_filename=name, stored_filename=name, file_path=f"/media/{name}",
                      public_url=f"/media/{name}", mime_type="image/png", width=800, height=1000)
            db.session.add(m)
            db.session.flush()
            return m

        if cover:
            r.cover_media = media(f"cover-{uuid.uuid4().hex[:6]}.png")
        for i in range(previews):
            db.session.add(ResourceImage(resource_id=r.id, media_id=media(f"p{i}-{uuid.uuid4().hex[:6]}.png").id, position=i))
        db.session.commit()


def test_hard_load_premium_page_is_the_react_layout_with_authoritative_usd_price(client, app, usd_only):
    slug = _resource(app, usd_only, name="Know Your Worth")
    _with_media(app, slug)
    html = client.get(f"/resources/{slug}").get_data(as_text=True)
    root = _root(html)
    assert root.count('data-wsf-prerender="resource"') == 1 and root.count("<h1") == 1
    assert ">$15.00</p>" in root and "KES" not in root
    assert root.count('fetchpriority="high"') == 1 and "Preview inside" in root
    # Body headings render as ArticleContent variant="resource".
    assert 'class="mt-16 font-serif font-semibold text-charcoal' in root
    # Structured data agrees with the page's authoritative price.
    offer = _structured_data_json_by_attr(html, "data-resource-structured-data").get("offers") or {}
    offers = offer if isinstance(offer, list) else [offer]
    assert any(o.get("price") in ("15.00", "15", 15, 15.0) and o.get("priceCurrency") == "USD" for o in offers), offers


def test_server_html_is_never_viewer_specific_and_never_leaks_protected_data(client, app, usd_only):
    from app.models.resource import Resource, ResourcePurchase
    from app.models.user import User

    slug = _resource(app, usd_only)
    _with_media(app, slug, cover=False, previews=0)
    payload = {"email": "fp-owner@example.invalid", "password": "supersecret1", "first_name": "Fictional",
               "last_name": "Owner", "country_code": "US"}
    token = _register(client, app, payload)
    with app.app_context():
        resource = Resource.query.filter_by(slug=slug).one()
        user = User.query.filter_by(email=payload["email"]).one()
        reference = f"fp-ref-{uuid.uuid4().hex[:8]}"
        db.session.add(ResourcePurchase(user_id=user.id, resource_id=resource.id, status="active",
                                        payment_reference=reference))
        db.session.commit()
        protected = resource.protected_file_path
    anonymous = _root(client.get(f"/resources/{slug}").get_data(as_text=True))
    owner = _root(client.get(f"/resources/{slug}", headers=auth_headers(token)).get_data(as_text=True))
    assert anonymous == owner  # same anonymous first paint; React resolves the viewer
    for secret in (protected, "toolkit.pdf", reference, "Purchased", "Download", "Buy now", "viewerCanAccess"):
        assert secret not in owner, secret
    assert re.search(r'<img src="data:image/svg\+xml;utf8,[^"]+"[^>]*width="800" height="1000"', owner)
