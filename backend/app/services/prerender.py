"""AI Search / GEO Phase 1B — visible, semantic HTML for a published
Article's or Person's own public content, placed INSIDE the SPA's
`<div id="root">` (see spa_shell.py's `_set_root_prerender`).

Why inside #root: main.jsx mounts with `createRoot(...).render(...)` (no
hydration), and React replaces the root's existing children on its first
commit — so this markup is the page's real first paint and no-JS reading
experience, then React takes over; there is never a second, permanent
copy of the content anywhere in the document. Every visitor gets the
same HTML (no User-Agent branch anywhere), and nothing here is hidden.

Content comes only from the same records React displays (Article.content
/ Person.bio plus the visible header fields). Block HTML is re-sanitized
through content_blocks.sanitize_content_blocks() — the SAME sanitizer
every save already runs (defense in depth, never a second, looser
allow-list) — and every plain-text field is HTML-escaped here.

CSS classes are copied verbatim from existing React source
(ArticleContent.jsx / PersonProfilePage.jsx) so Tailwind has already
generated them; a class only ever written in this Python file would not
exist in the build.
"""
import re
from datetime import datetime
from html import escape, unescape

from app.services.content_blocks import _PLAIN_TEXT_FIELDS, resolve_list_starts, visible_text
from app.services.content_blocks import sanitize_content_blocks as _sanitize_blocks


def sanitize_content_blocks(blocks):
    """content_blocks.sanitize_content_blocks, with its plain-text fields
    (heading text, image alt/caption/credit, quote attribution) turned back
    into text. The sanitizer returns them HTML-escaped ("A &amp; B") and
    every renderer here escapes text itself, so without this a heading
    "A & B" showed as "A &amp; B" and its anchor id ("a-amp-b") differed
    from React's ("a-b"), which reads the stored text."""
    clean = _sanitize_blocks(blocks)
    for block in clean:
        for field in _PLAIN_TEXT_FIELDS.get(block.get("type"), ()):
            if isinstance(block.get(field), str):
                block[field] = unescape(block[field])
    return clean

# --- class names (each one already present in the React source) ---------
_MAIN_CLASS = "container-editorial py-10"
_ARTICLE_CLASS = "max-w-reading"
_H1_CLASS = "font-serif text-4xl font-semibold text-charcoal sm:text-5xl"
_DECK_CLASS = "mt-2 text-lg text-charcoal-600"
_META_CLASS = "mt-1 text-sm text-charcoal-600"
_HEADING_CLASSES = {
    2: "mt-10 font-serif font-semibold text-charcoal text-2xl sm:text-3xl",
    3: "mt-10 font-serif font-semibold text-charcoal text-xl sm:text-2xl",
    4: "mt-10 font-serif font-semibold text-charcoal text-lg sm:text-xl",
}
_PARAGRAPH_CLASS = "mt-5 font-sans text-lg leading-[1.85] text-charcoal-600"
_LIST_CLASS = "mt-5 space-y-2 pl-5 font-sans text-lg leading-relaxed text-charcoal-600"
_QUOTE_CLASS = "my-8 border-l-2 border-burgundy-500 pl-6"
_QUOTE_TEXT_CLASS = "font-serif text-xl italic leading-snug text-charcoal"
_CITE_CLASS = "mt-2 block font-sans text-sm not-italic text-charcoal-600"
_CALLOUT_CLASS = "my-8 border border-taupe-200 bg-cream p-6"
_CALLOUT_TEXT_CLASS = "font-serif text-lg leading-relaxed text-charcoal"
_CALLOUT_LIST_CLASS = "mt-3 space-y-1.5 pl-5 font-sans text-base leading-relaxed text-charcoal"
_HR_CLASS = "my-10 border-t border-taupe-300"
_FIGURE_CLASS = "my-10"
_FIGCAPTION_CLASS = "mt-2 text-sm text-charcoal-600 [overflow-wrap:anywhere]"
_TABLE_WRAP_CLASS = "my-8 overflow-x-auto"
_TABLE_CLASS = "w-full border-collapse text-left text-sm"
_TH_CLASS = "py-2 pr-4 font-semibold text-charcoal"
_TD_CLASS = "py-2 pr-4 text-charcoal-600"
_FAQ_CLASS = "my-8 space-y-5"
_FAQ_Q_CLASS = "font-serif text-lg font-semibold text-charcoal"
_FAQ_A_CLASS = "mt-1 text-base text-charcoal-600"
_SECTION_H2_CLASS = "mt-10 font-serif text-2xl font-semibold text-charcoal"
_SHORT_BIO_CLASS = "mt-4 max-w-2xl font-serif text-lg leading-relaxed text-charcoal sm:text-xl"
_PROFESSION_CLASS = "mt-1 text-sm font-semibold uppercase tracking-wide text-charcoal-600/80"
_CHIPS_CLASS = "mt-4 flex flex-wrap gap-2"
_CHIP_CLASS = "bg-taupe-100 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-charcoal-600"
_FEATURED_QUOTE_CLASS = "border-y border-taupe-200 py-8 text-center"
_FEATURED_QUOTE_TEXT_CLASS = "font-serif text-2xl font-medium italic text-charcoal"
_PLAIN_LIST_CLASS = "mt-4 list-disc space-y-2 pl-5 text-base text-charcoal-600"
_TIMELINE_CLASS = "mt-5 space-y-5 border-l border-taupe-300 pl-6"
_TIMELINE_YEAR_CLASS = "text-sm font-semibold uppercase tracking-wide text-burgundy-600"
_TIMELINE_TITLE_CLASS = "mt-0.5 text-base text-charcoal"
_LINK_CLASS = "font-medium text-burgundy-600 hover:underline"
_SOURCES_SECTION_CLASS = "mt-12 border-t border-taupe-200 pt-8"
_SOURCES_H2_CLASS = "font-serif text-xl font-semibold text-charcoal"
_SOURCES_LIST_CLASS = "mt-4 list-decimal space-y-3 pl-5 text-sm leading-relaxed text-charcoal-600"


def _text(value):
    """A plain-text field: always escaped, never trusted as markup."""
    return escape(str(value), quote=True) if value not in (None, "") else ""


def _attr(value):
    return escape(str(value), quote=True)


def _is_nonblank(value):
    return isinstance(value, str) and value.strip() != ""


def _inline(value):
    """An inline-HTML field that sanitize_content_blocks() has just
    re-cleaned (b/strong/i/em/u/a/br only, http/https/mailto links only).
    Non-strings are never emitted.
    """
    return value if isinstance(value, str) else ""


def _list_html(tag, items, list_class, start=None):
    # Same visible-item rule as numbering (content_blocks.visible_text), so
    # a markup-only item is skipped here and in React alike.
    rows = "".join(f"<li>{_inline(item)}</li>" for item in items if visible_text(item))
    if not rows:
        return ""
    marker = "list-decimal" if tag == "ol" else "list-disc"
    # Same derived start as React (utils/listNumbering.js): `start` is only
    # written when a list does not begin at 1, exactly like <ol start> there.
    start_attr = f' start="{int(start)}"' if tag == "ol" and isinstance(start, int) and start != 1 else ""
    return f'<{tag}{start_attr} class="{list_class} {marker}">{rows}</{tag}>'


def _safe_media_url(media, fallback_path=None):
    """Only a public media URL (Media.public_url's own "/media/..." shape,
    or an absolute http(s) URL) — never a filesystem path."""
    candidates = []
    if isinstance(media, dict):
        candidates += [media.get("mediaPath"), media.get("public_url"), media.get("url")]
    candidates.append(fallback_path)
    for value in candidates:
        if isinstance(value, str) and (value.startswith("/media/") or value.startswith("https://") or value.startswith("http://")):
            return value
    return None


def _internal_or_http(url):
    return isinstance(url, str) and (url.startswith("/") or url.startswith("https://") or url.startswith("http://"))


def _cta_link_attrs(url):
    """CTA/button links (already passed through content_blocks.safe_link_url):
    internal paths as-is; external links get rel="noopener noreferrer" and
    never an automatic new tab, matching ArticleContent.jsx."""
    if url.startswith("/"):
        return f'href="{_attr(url)}"'
    return f'href="{_attr(url)}" rel="noopener noreferrer"'


_CTA_BOX_CLASSES = {
    "soft": "wsf-cta my-10 rounded-card border border-taupe-200 bg-cream p-6 sm:p-8",
    "outline": "wsf-cta my-10 rounded-card border-2 border-burgundy-600 bg-ivory p-6 sm:p-8",
    "strong": "wsf-cta my-10 rounded-card bg-plum-700 p-6 text-ivory sm:p-8",
}


def _render_cta(block):
    title, text, label, url = block.get("title"), block.get("text"), block.get("buttonLabel"), block.get("buttonUrl")
    if not (_is_nonblank(title) or _is_nonblank(text)):
        return ""
    style = block.get("style") if block.get("style") in _CTA_BOX_CLASSES else "soft"
    strong = style == "strong"
    center = " text-center" if block.get("align") == "center" else ""
    parts = []
    if _is_nonblank(block.get("eyebrow")):
        parts.append(f'<p class="{"text-xs font-semibold uppercase tracking-[0.14em] text-ivory/80" if strong else "eyebrow"}">{_text(block["eyebrow"])}</p>')
    if _is_nonblank(title):
        parts.append(f'<p class="mt-2 font-serif text-2xl font-semibold leading-snug {"text-ivory" if strong else "text-charcoal"}">{_text(title)}</p>')
    if _is_nonblank(text):
        parts.append(f'<p class="mt-2 text-base leading-relaxed {"text-ivory/90" if strong else "text-charcoal-600"}">{_text(text)}</p>')
    if _is_nonblank(label) and _internal_or_http(url):
        button_class = "btn-light" if strong else "btn-primary"
        parts.append(f'<p class="mt-5"><a {_cta_link_attrs(url)} class="{button_class}">{_text(label)}</a></p>')
    return f'<aside class="{_CTA_BOX_CLASSES[style]}{center}">{"".join(parts)}</aside>'


def _render_block(block, list_start=None, heading_id=None):
    kind = block.get("type")
    if kind == "heading":
        if not _is_nonblank(block.get("text")):
            return ""
        level = block.get("level") if block.get("level") in (2, 3, 4) else 2
        if heading_id:
            # ArticleContent's Heading with a headingId (LegalPageLayout).
            return f'<h{level} id="{_attr(heading_id)}" class="{_HEADING_CLASSES[level]} scroll-mt-28">{_text(block["text"])}</h{level}>'
        return f'<h{level} class="{_HEADING_CLASSES[level]}">{_text(block["text"])}</h{level}>'
    if kind == "paragraph":
        return f'<p class="{_PARAGRAPH_CLASS}">{_inline(block.get("text"))}</p>' if _is_nonblank(block.get("text")) else ""
    if kind == "list":
        items = block.get("items") if isinstance(block.get("items"), list) else []
        return _list_html("ol" if block.get("style") == "number" else "ul", items, _LIST_CLASS, start=list_start)
    if kind in ("blockquote", "pullquote"):
        if not _is_nonblank(block.get("text")):
            return ""
        cite = f'<cite class="{_CITE_CLASS}">{_text(block["attribution"])}</cite>' if _is_nonblank(block.get("attribution")) else ""
        return f'<blockquote class="{_QUOTE_CLASS}"><p class="{_QUOTE_TEXT_CLASS}">{_inline(block["text"])}</p>{cite}</blockquote>'
    if kind == "highlight":
        parts = []
        if _is_nonblank(block.get("title")):
            parts.append(f'<p class="eyebrow mb-2">{_text(block["title"])}</p>')
        if _is_nonblank(block.get("text")):
            parts.append(f'<p class="{_CALLOUT_TEXT_CLASS}">{_inline(block["text"])}</p>')
        style = block.get("listStyle")
        if style in ("bullet", "number") and isinstance(block.get("items"), list):
            parts.append(_list_html("ol" if style == "number" else "ul", block["items"], _CALLOUT_LIST_CLASS))
        body = "".join(parts)
        return f'<aside class="{_CALLOUT_CLASS}">{body}</aside>' if body else ""
    if kind == "divider":
        return f'<hr class="{_HR_CLASS}">'
    if kind == "image":
        url = _safe_media_url(block.get("media"), block.get("mediaPath"))
        if not url:
            return ""
        alt = "" if block.get("decorative") is True else (block.get("alt") or "")
        caption_parts = []
        if _is_nonblank(block.get("caption")):
            caption_parts.append(_text(block["caption"]))
        if _is_nonblank(block.get("credit")):
            caption_parts.append(f"— {_text(block['credit'])}")
        caption = f'<figcaption class="{_FIGCAPTION_CLASS}">{" ".join(caption_parts)}</figcaption>' if caption_parts else ""
        return (
            f'<figure class="{_FIGURE_CLASS}"><img src="{_attr(url)}" alt="{_attr(alt)}" loading="lazy" '
            f'decoding="async" class="w-full">{caption}</figure>'
        )
    if kind == "table":
        headers = block.get("headers") if isinstance(block.get("headers"), list) else []
        rows = block.get("rows") if isinstance(block.get("rows"), list) else []
        head = "".join(f'<th class="{_TH_CLASS}">{_text(h)}</th>' for h in headers)
        body = "".join(
            "<tr>" + "".join(f'<td class="{_TD_CLASS}">{_text(cell)}</td>' for cell in row) + "</tr>"
            for row in rows
            if isinstance(row, list)
        )
        if not head and not body:
            return ""
        thead = f"<thead><tr>{head}</tr></thead>" if head else ""
        return f'<div class="{_TABLE_WRAP_CLASS}"><table class="{_TABLE_CLASS}">{thead}<tbody>{body}</tbody></table></div>'
    if kind == "faq":
        items = block.get("items") if isinstance(block.get("items"), list) else []
        entries = "".join(
            f'<div><h3 class="{_FAQ_Q_CLASS}">{_text(item.get("q"))}</h3><p class="{_FAQ_A_CLASS}">{_text(item.get("a"))}</p></div>'
            for item in items
            if isinstance(item, dict) and _is_nonblank(item.get("q"))
        )
        return f'<section class="{_FAQ_CLASS}">{entries}</section>' if entries else ""
    if kind == "cta":
        return _render_cta(block)
    if kind == "button":
        # Simple CTA: the sanitizer (safe_link_url(..., allow_mailto=True))
        # has already reduced the URL to an internal path, an http(s) URL,
        # a well-formed mailto: or "" — the same set ArticleContent's
        # ButtonBlock renders. The rich "cta" block above never allows mailto.
        url = block.get("url")
        renderable = _internal_or_http(url) or (isinstance(url, str) and url.lower().startswith("mailto:"))
        if not (_is_nonblank(block.get("label")) and renderable):
            return ""
        return f'<p class="my-8"><a {_cta_link_attrs(url)} class="btn-primary">{_text(block["label"])}</a></p>'
    # newsletterCta / ad / sponsorBlock / relatedBlock /
    # articleCard / footerNote / anything unknown: application or
    # interactive blocks React alone renders — never guessed at here.
    return ""


def render_content_blocks(blocks, variant=None):
    """`variant="article"` mirrors ArticleContent variant="article" for the
    blocks that set an article's reading rhythm (headings with their
    anchor ids, the lead and body paragraphs); every other block renders
    the shared way."""
    clean = sanitize_content_blocks(blocks)
    starts = resolve_list_starts(clean)
    if variant == "legal":
        # LegalPageLayout: every heading carries its buildHeadingToc anchor,
        # so a deep link (/privacy#cookies) works on the first paint too.
        from app.services.first_paint import article_heading_ids

        ids = article_heading_ids(clean)
        return "".join(_render_block(b, list_start=st, heading_id=ids.get(i)) for i, (b, st) in enumerate(zip(clean, starts)))
    if variant != "article":
        return "".join(_render_block(block, list_start=start) for block, start in zip(clean, starts))
    from app.services.first_paint import article_heading_ids, render_article_heading, render_article_paragraph

    ids = article_heading_ids(clean)
    lead = next((i for i, b in enumerate(clean) if b.get("type") == "paragraph"), -1)
    out = []
    for i, (block, start) in enumerate(zip(clean, starts)):
        if block.get("type") == "heading" and _is_nonblank(block.get("text")):
            out.append(render_article_heading(block, ids.get(i)))
        elif block.get("type") == "paragraph" and _is_nonblank(block.get("text")):
            out.append(render_article_paragraph(_inline(block["text"]), lead=i == lead))
        else:
            out.append(_render_block(block, list_start=start))
    return "".join(out)


def _format_date(value):
    """formatDate()'s en-US "Month D, YYYY" (utils/format.js)."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None, None
    if not isinstance(value, datetime):
        return None, None
    return value.isoformat(), f"{value.strftime('%B')} {value.day}, {value.year}"


def _author_link(author):
    if not isinstance(author, dict) or not _is_nonblank(author.get("name")):
        return ""
    if _is_nonblank(author.get("slug")):
        return f'<a href="/authors/{_attr(author["slug"])}" class="{_LINK_CLASS}">{_text(author["name"])}</a>'
    return _text(author["name"])


def _sponsor_disclosure(payload):
    """Same disclosure ArticlePage.jsx shows above the byline for a
    sponsored article — never omitted from the no-JS reading view."""
    if not payload.get("is_sponsored"):
        return ""
    record = payload.get("sponsorRecord")
    sponsor = payload.get("sponsor") if isinstance(payload.get("sponsor"), dict) else None
    if isinstance(record, dict):
        label = record.get("disclosure_label") or "Sponsored"
        name = record.get("publicName") or (record.get("organization") or {}).get("name")
    elif sponsor:
        label, name = "Sponsored", sponsor.get("disclosure")
    else:
        return ""
    return f'<p class="{_META_CLASS}">{_text(label)} {_text(name or "")}</p>'


def _safe_source_url(value):
    """Sources are validated as http(s) on save; re-checked here anyway."""
    return value if isinstance(value, str) and (value.startswith("https://") or value.startswith("http://")) else None


def render_article_sources(sources):
    """AI Search / GEO Phase 3A — the article's editor-entered sources as
    a visible "Sources & references" list (same data/order React shows)."""
    return render_source_references(sources, "article-sources")


def render_source_references(sources, section_id):
    """Shared by Article (3A) and Person/Author profiles (4A) — the same
    markup React's SourceReferences component renders, with that page's
    own section id. Every field is escaped plain text; links are ordinary
    crawlable anchors (editorial citations: no nofollow/sponsored/ugc)."""
    items = []
    for source in sources or []:
        if not isinstance(source, dict) or not _is_nonblank(source.get("title")):
            continue
        url = _safe_source_url(source.get("url"))
        title = _text(source["title"])
        parts = [
            f'<a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" class="{_LINK_CLASS}">{title}</a>' if url else title
        ]
        meta = [_text(source[k]) for k in ("author", "publisher") if _is_nonblank(source.get(k))]
        iso, label = _format_date(source.get("publishedDate")) if _is_nonblank(source.get("publishedDate")) else (None, None)
        if iso:
            meta.append(f'<time datetime="{_attr(source["publishedDate"])}">{_text(label)}</time>')
        if meta:
            parts.append(f'<span class="block">{" · ".join(meta)}</span>')
        if _is_nonblank(source.get("note")):
            parts.append(f'<span class="block">{_text(source["note"])}</span>')
        items.append(f"<li>{''.join(parts)}</li>")
    if not items:
        return ""
    return (
        f'<section aria-labelledby="{_attr(section_id)}" class="{_SOURCES_SECTION_CLASS}">'
        f'<h2 id="{_attr(section_id)}" class="{_SOURCES_H2_CLASS}">Sources &amp; references</h2>'
        f'<ol class="{_SOURCES_LIST_CLASS}">{"".join(items)}</ol></section>'
    )


_CREDENTIALS_LIST_CLASS = "mt-4 space-y-4"
_CREDENTIAL_NAME_CLASS = "text-base font-semibold text-charcoal"
_CREDENTIAL_NOTE_CLASS = "mt-1 text-sm text-charcoal-600/80"


def render_credentials(credentials, section_id, compact=False):
    """AI Search / GEO Phase 4B — a profile's editor-entered credentials &
    qualifications, the same markup React's CredentialsList renders (same
    order, same section id). Escaped plain text; a credential link only
    for an http(s) URL, as an ordinary crawlable anchor (no nofollow/
    sponsored/ugc). Never any verification wording: an entry records what
    the profile states, nothing more. `compact` = CredentialsList.jsx's
    sidebar style (used beside the Author About section)."""
    items = []
    for credential in credentials or []:
        if not isinstance(credential, dict) or not _is_nonblank(credential.get("name")):
            continue
        parts = [f'<p class="{_CREDENTIAL_NAME_CLASS}">{_text(credential["name"])}</p>']
        meta = [_text(credential[k]) for k in ("category", "issuer") if _is_nonblank(credential.get(k))]
        if meta:
            parts.append(f'<p class="{_META_CLASS}">{" · ".join(meta)}</p>')
        url = _safe_source_url(credential.get("url"))
        if url:
            parts.append(
                f'<p class="mt-1 text-sm"><a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" '
                f'class="{_LINK_CLASS}">Credential details</a></p>'
            )
        if _is_nonblank(credential.get("note")):
            parts.append(f'<p class="{_CREDENTIAL_NOTE_CLASS}">{_text(credential["note"])}</p>')
        li_open = '<li class="py-3">' if compact else "<li>"
        items.append(f"{li_open}{''.join(parts)}</li>")
    if not items:
        return ""
    heading_class = "text-xs font-semibold uppercase tracking-widest2 text-burgundy-600" if compact else _SECTION_H2_CLASS
    list_class = "mt-4 divide-y divide-taupe-200 border-y border-taupe-200" if compact else _CREDENTIALS_LIST_CLASS
    return (
        f'<section aria-labelledby="{_attr(section_id)}">'
        f'<h2 id="{_attr(section_id)}" class="{heading_class}">Credentials &amp; qualifications</h2>'
        f'<ul class="{list_class}">{"".join(items)}</ul></section>'
    )


def render_article_prerender(payload, recommendations=None):
    """`payload` is the same public_article_schema() dump the Article
    bootstrap embeds — so the prerender can only ever show what the
    public Article API already exposes. Layout: ArticlePage.jsx's first
    frame (services/first_paint.render_article)."""
    from app.services.first_paint import render_article

    body = render_content_blocks(payload.get("content") or [], variant="article")
    sources = render_article_sources(payload.get("sources") or [])
    return render_article(payload, body + sources, sponsor_html=_sponsor_disclosure(payload), recommendations=recommendations)


def _normalize_label(value):
    return " ".join((value or "").split()).lower()


_EVIDENCE_META_CLASS = "text-sm text-charcoal-600"
_EVIDENCE_LINK_CLASS = "ml-2 text-sm font-medium text-burgundy-600 hover:underline"


def _award_line(award):
    """ "Award Name — Issuer, 2024" (only the parts that exist)."""
    detail = ", ".join(x for x in (award.get("issuer"), award.get("date")) if x)
    return f"{award['name']} — {detail}" if detail else award["name"]


def _evidence_link(entry):
    """A claim's own source, kept visually secondary ("Source →"). External
    sources open in a new tab with rel="noopener noreferrer"."""
    url = entry.get("sourceUrl")
    if not url:
        return ""
    label = entry.get("sourceLabel") or "Source"
    return (
        f' <a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" class="{_EVIDENCE_LINK_CLASS}" '
        f'aria-label="{_attr("Source: " + label + " (opens in a new tab)")}">Source →</a>'
    )


def render_person_prerender(person):
    """`person` is the published Person ORM row; only fields
    PersonProfilePage.jsx shows publicly are read, and its Organization
    only when that Organization is itself published (the same rule as
    PersonSchema.get_organization)."""
    org = person.organization if person.organization is not None and person.organization.status == "published" else None
    header = [f'<h1 class="{_H1_CLASS}">{_text(person.name)}'
              + (f' <span class="text-xl font-normal text-charcoal-600/60">({_text(person.pronouns)})</span>' if _is_nonblank(person.pronouns) else "")
              + "</h1>"]
    role_parts = []
    if _is_nonblank(person.title):
        role_parts.append(_text(person.title))
    if org is not None:
        org_html = f'<a href="/organizations/{_attr(org.slug)}" class="{_LINK_CLASS}">{_text(org.name)}</a>'
        role_parts.append(("at " if role_parts else "") + org_html)
    if role_parts:
        header.append(f'<p class="{_DECK_CLASS}">{" ".join(role_parts)}</p>')
    if _is_nonblank(person.profession) and _normalize_label(person.profession) != _normalize_label(person.title):
        header.append(f'<p class="{_PROFESSION_CLASS}">{_text(person.profession)}</p>')
    place = " · ".join(_text(v) for v in (person.location, person.industry) if _is_nonblank(v))
    if place:
        header.append(f'<p class="{_META_CLASS}">{place}</p>')
    if _is_nonblank(person.short_bio):
        header.append(f'<p class="{_SHORT_BIO_CLASS}">{_text(person.short_bio)}</p>')
    expertise = [e for e in (person.expertise or []) if _is_nonblank(e)]
    if expertise:
        chips = "".join(f'<li class="{_CHIP_CLASS}">{_text(e)}</li>' for e in expertise)
        header.append(f'<ul class="{_CHIPS_CLASS}" aria-label="Expertise">{chips}</ul>')

    sections = []
    if _is_nonblank(person.featured_quote):
        sections.append(
            f'<blockquote class="{_FEATURED_QUOTE_CLASS}"><p class="{_FEATURED_QUOTE_TEXT_CLASS}">{_text(person.featured_quote)}</p></blockquote>'
        )
    bio = render_content_blocks(person.bio or [])
    if bio:
        sections.append(f'<section><h2 class="{_SECTION_H2_CLASS}">About</h2>{bio}</section>')
    from app.services.person_evidence import public_entries

    timeline = public_entries("career_timeline", person.career_timeline)
    if timeline:
        rows = "".join(
            f'<li><p class="{_TIMELINE_YEAR_CLASS}">{_text(t["year"])}</p><p class="{_TIMELINE_TITLE_CLASS}">{_text(t["title"])}</p>'
            f'{_paragraph(t["organization"], _EVIDENCE_META_CLASS)}{_evidence_link(t)}</li>'
            for t in timeline
        )
        sections.append(f'<section><h2 class="{_SECTION_H2_CLASS}">Career Timeline</h2><ol class="{_TIMELINE_CLASS}">{rows}</ol></section>')
    # GEO Phase 4B — after the Career Timeline, before Achievements/Awards.
    sections.append(render_credentials(person.credentials or [], "person-credentials"))
    achievements = public_entries("achievements", person.achievements)
    if achievements:
        rows = "".join(f"<li>{_text(a['text'])}{_evidence_link(a)}</li>" for a in achievements)
        sections.append(f'<section><h2 class="{_SECTION_H2_CLASS}">Achievements</h2><ul class="{_PLAIN_LIST_CLASS}">{rows}</ul></section>')
    awards = public_entries("awards", person.awards)
    if awards:
        rows = "".join(f"<li>{_text(_award_line(a))}{_evidence_link(a)}</li>" for a in awards)
        sections.append(f'<section><h2 class="{_SECTION_H2_CLASS}">Awards</h2><ul class="{_PLAIN_LIST_CLASS}">{rows}</ul></section>')
    # GEO Phase 4A — after the biography/achievements/awards, as on the page.
    sections.append(render_source_references(person.sources or [], "person-sources"))

    return (
        f'<main data-wsf-prerender="person" class="{_MAIN_CLASS}"><article class="{_ARTICLE_CLASS}">'
        f'<header>{"".join(header)}</header>{"".join(sections)}</article></main>'
    )


# --- AI Search / GEO Phase 3B1: public entity detail pages -------------------
#
# Each renderer below takes the SAME anonymous public payload the matching
# public API detail endpoint returns to a signed-out visitor (built in
# spa_shell.py from that endpoint's own public builder with viewer=None) —
# so nothing can appear here that an anonymous API caller can't already
# read. Learning is the one exception: its public payload can carry the
# curriculum, so render_learning_prerender reads explicit catalog columns
# only and never touches modules/lessons. Plain-text fields are escaped;
# content-block fields go through render_content_blocks (re-sanitized);
# links are emitted only for http(s) URLs the public payload itself
# carries (a job's mailto only when the payload carries that email).

_SECTION_LIST_CLASS = "mt-4 list-disc space-y-2 pl-5 text-base text-charcoal-600"


def _humanize(value):
    """Stored enums are either display labels already ("Full-time",
    "On-site", "Fellowship") or snake_case ("self_paced") — only the
    latter needs touching: underscores -> spaces, first letter upper."""
    if not _is_nonblank(value):
        return ""
    text = value.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _http_url(value):
    return value if isinstance(value, str) and (value.startswith("https://") or value.startswith("http://")) else None


def _section(heading, inner):
    if not inner:
        return ""
    return f'<section><h2 class="{_SECTION_H2_CLASS}">{_text(heading)}</h2>{inner}</section>'


def _string_list(values):
    items = [v for v in (values or []) if _is_nonblank(v)]
    if not items:
        return ""
    return f'<ul class="{_SECTION_LIST_CLASS}">{"".join(f"<li>{_text(v)}</li>" for v in items)}</ul>'


def _facts(pairs):
    """A short <dl> of label/value facts (already-escaped values)."""
    rows = "".join(f"<dt class=\"font-semibold text-charcoal\">{_text(label)}</dt><dd>{value}</dd>" for label, value in pairs if value)
    return f'<dl class="{_META_CLASS}">{rows}</dl>' if rows else ""


def _date_html(value):
    iso, label = _format_date(value) if _is_nonblank(value) else (None, None)
    return f'<time datetime="{_attr(value)}">{_text(label)}</time>' if iso else ""


def _external_link(url, label):
    url = _http_url(url)
    if not url:
        return ""
    return f'<p class="mt-4"><a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" class="{_LINK_CLASS}">{_text(label)}</a></p>'


def _org_link(org):
    if not isinstance(org, dict) or not _is_nonblank(org.get("name")):
        return ""
    if _is_nonblank(org.get("slug")):
        return f'<a href="/organizations/{_attr(org["slug"])}" class="{_LINK_CLASS}">{_text(org["name"])}</a>'
    return _text(org["name"])


def _paragraph(value, cls=None):
    return f'<p class="{cls or _DECK_CLASS}">{_text(value)}</p>' if _is_nonblank(value) else ""


def _main(kind, header, body):
    return (
        f'<main data-wsf-prerender="{kind}" class="{_MAIN_CLASS}"><article class="{_ARTICLE_CLASS}">'
        f'<header>{"".join(header)}</header>{"".join(body)}</article></main>'
    )


def _h1(title):
    return f'<h1 class="{_H1_CLASS}">{_text(title)}</h1>'


def _salary(payload):
    low, high, currency = payload.get("salary_min"), payload.get("salary_max"), payload.get("currency") or ""
    if low is None and high is None:
        return ""
    amounts = " – ".join(f"{v:,}" for v in (low, high) if isinstance(v, int))
    period = f" per {_humanize(payload.get('salary_period')).lower()}" if _is_nonblank(payload.get("salary_period")) else ""
    return _text(f"{currency} {amounts}{period}".strip())


def render_job_prerender(payload):
    """`payload` = build_public_job_payload(job, None, detail=True)."""
    company = _org_link(payload.get("organization")) or _text(payload.get("company_name"))
    header = [_h1(payload.get("title"))]
    if company:
        header.append(f'<p class="{_DECK_CLASS}">{company}</p>')
    header.append(_facts([
        ("Location", _text(payload.get("location"))),
        ("Work mode", _text(_humanize(payload.get("work_mode")))),
        ("Employment type", _text(_humanize(payload.get("employment_type")))),
        ("Career level", _text(_humanize(payload.get("career_level")))),
        ("Industry", _text(payload.get("industry"))),
        ("Salary", _salary(payload) if payload.get("salary_visible") else ""),
        ("Posted", _date_html(payload.get("published_date"))),
        ("Applications closed" if payload.get("is_closed") else "Application deadline", _date_html(payload.get("closes_on"))),
    ]))
    if payload.get("is_closed"):
        header.append(_paragraph("Applications closed. This role is no longer accepting applications.", _PARAGRAPH_CLASS))
    body = [
        _paragraph(payload.get("short_description"), _PARAGRAPH_CLASS),
        render_content_blocks(payload.get("description") or []),
        _section("Responsibilities", _string_list(payload.get("responsibilities"))),
        _section("Requirements", _string_list(payload.get("requirements"))),
        _section("Qualifications", _string_list(payload.get("qualifications"))),
        _section("Skills", _string_list(payload.get("skills"))),
        _section("Benefits", _string_list(payload.get("benefits"))),
    ]
    # Only present when the public builder itself attached it (public,
    # open, safe channel) — never for circle_only or closed jobs.
    if _http_url(payload.get("application_url")):
        body.append(_external_link(payload["application_url"], "Apply for this role"))
    elif _is_nonblank(payload.get("application_email")):
        email = payload["application_email"]
        body.append(f'<p class="mt-4"><a href="mailto:{_attr(email)}" class="{_LINK_CLASS}">Email your application</a></p>')
    return _main("job", header, body)


def render_opportunity_prerender(payload):
    """`payload` = build_public_opportunity_payload(opp, None, detail=True)."""
    provider = _org_link(payload.get("organization")) or _text(payload.get("organization_name"))
    header = [_h1(payload.get("title"))]
    if provider:
        header.append(f'<p class="{_DECK_CLASS}">{provider}</p>')
    funding = _text(payload.get("funding_value")) if _is_nonblank(payload.get("funding_value")) else ""
    header.append(_facts([
        ("Type", _text(_humanize(payload.get("type")))),
        ("Location", _text(payload.get("location"))),
        ("Career stage", _text(_humanize(payload.get("career_stage")))),
        ("Funding", funding),
        ("Applications open", _date_html(payload.get("opening_date"))),
        ("Applications closed" if payload.get("state") == "closed" else "Applications close", _date_html(payload.get("closes_on"))),
        ("Status", _text({"open": "Open", "upcoming": "Opening soon", "closed": "Closed"}.get(payload.get("state"), ""))),
    ]))
    if payload.get("state") == "closed":
        header.append(_paragraph("Applications closed. This opportunity is no longer accepting applications.", _PARAGRAPH_CLASS))
    eligibility = _paragraph(payload.get("eligibility"), _PARAGRAPH_CLASS) + _paragraph(payload.get("eligibility_notes"), _PARAGRAPH_CLASS)
    body = [
        _paragraph(payload.get("short_description"), _PARAGRAPH_CLASS),
        render_content_blocks(payload.get("description") or []),
        _section("Eligibility", eligibility),
        _external_link(payload.get("application_url"), "Apply now"),
    ]
    return _main("opportunity", header, body)


def render_event_prerender(payload):
    """`payload` = serialize_event_for_viewer(event, None) — virtual_link
    is withheld there for anonymous viewers and never read here anyway."""
    organizer = _org_link(payload.get("organizer")) or _text(payload.get("organizer_name"))
    header = [_h1(payload.get("title"))]
    if organizer:
        header.append(f'<p class="{_DECK_CLASS}">Hosted by {organizer}</p>')
    when = _date_html(payload.get("date"))
    if when and _is_nonblank(payload.get("end_date")) and payload.get("end_date") != payload.get("date"):
        when += f" – {_date_html(payload['end_date'])}"
    times = " – ".join(_text(str(t)[:5]) for t in (payload.get("start_time"), payload.get("end_time")) if t)
    place_parts = [_text(v) for v in (payload.get("venue"), payload.get("address"), payload.get("city")) if _is_nonblank(v)]
    place = f"<address class=\"not-italic\">{', '.join(place_parts)}</address>" if place_parts else ""
    if not place and payload.get("format") in ("virtual", "hybrid"):
        place = "Online"
    header.append(_facts([
        ("Date", when),
        ("Time", f"{times} {_text(payload.get('timezone') or '')}".strip() if times else ""),
        ("Format", _text(_humanize(payload.get("format")))),
        ("Where", place),
        ("Register by", _date_html(payload.get("registration_deadline"))),
    ]))
    agenda = "".join(
        f"<li>{_text(item.get('time') or '')}{' — ' if item.get('time') else ''}{_text(item.get('title') or '')}</li>"
        for item in (payload.get("agenda") or [])
        if isinstance(item, dict) and _is_nonblank(item.get("title"))
    )
    speakers = "".join(_speaker_item(s) for s in (payload.get("speakers") or []) if isinstance(s, dict))
    body = [
        _paragraph(payload.get("short_description"), _PARAGRAPH_CLASS),
        render_content_blocks(payload.get("description") or []),
        _section("Agenda", f'<ul class="{_SECTION_LIST_CLASS}">{agenda}</ul>' if agenda else ""),
        _section("Speakers", f'<ul class="{_SECTION_LIST_CLASS}">{speakers}</ul>' if speakers else ""),
    ]
    if not payload.get("is_past") and payload.get("status") not in ("cancelled", "postponed"):
        body.append(_external_link(payload.get("registration_url"), "Register"))
    return _main("event", header, body)


def _speaker_item(speaker):
    """Same fallbacks as frontend/src/api/events.js's mapSpeaker()."""
    person = speaker.get("person") if isinstance(speaker.get("person"), dict) else {}
    name = person.get("name") or speaker.get("name")
    if not _is_nonblank(name):
        return ""
    detail = [v for v in (person.get("title") or speaker.get("title"), speaker.get("organization_name")) if _is_nonblank(v)]
    return f"<li>{_text(name)}{' — ' + ' · '.join(_text(v) for v in detail) if detail else ''}</li>"


_RESOURCE_ACCESS_LABELS = {
    "direct_download": "Free download",
    "email_gate": "Free with email",
    "external_link": "Free",
    "member_only": "Free for members",
    "circle_only": "WSF Circle members",
    "premium": "Premium",
}


def render_resource_prerender(payload):
    """`payload` = build_public_resource_payload(resource, None) — never
    carries file_url/external_url/protected paths; only the catalog/
    marketing description an anonymous visitor already sees."""
    header = [_h1(payload.get("name"))]
    header.append(_paragraph(payload.get("subtitle")))
    author = payload.get("author") if isinstance(payload.get("author"), dict) else None
    by = (
        f'<a href="/authors/{_attr(author["slug"])}" class="{_LINK_CLASS}">{_text(author["name"])}</a>'
        if author and _is_nonblank(author.get("slug")) and _is_nonblank(author.get("name"))
        else _text(payload.get("authorName"))
    )
    price = _resource_price_text(payload)
    topics = ", ".join(_text(t.get("name")) for t in (payload.get("topics") or []) if isinstance(t, dict) and _is_nonblank(t.get("name")))
    header.append(_facts([
        ("Type", _text(payload.get("type"))),
        ("By", by),
        ("Access", _text(_RESOURCE_ACCESS_LABELS.get(payload.get("accessType"), ""))),
        ("Price", price),
        ("Topics", topics),
    ]))
    body = [
        _paragraph(payload.get("shortDescription"), _PARAGRAPH_CLASS),
        render_content_blocks(payload.get("description") or []),
    ]
    return _main("resource", header, body)


def _minutes_label(minutes):
    if not minutes:
        return ""
    hours, mins = divmod(int(minutes), 60)
    if not hours:
        return f"{mins} min"
    return f"{hours} hr {mins} min" if mins else f"{hours} hr"


def _program_meta_line(program, stats):
    """"Self-paced · Text-based · Intermediate" + "5 modules · 18 lessons ·
    Approx. 2 hr 30 min" — derived facts only (learning_catalog)."""
    first = [
        "Self-paced" if program.delivery_mode == "self_paced" else _humanize(program.delivery_mode),
        stats.get("formatLabel") or "",
        _humanize(program.difficulty_level),
    ]
    second = []
    if stats.get("moduleCount"):
        second.append(f"{stats['moduleCount']} module{'s' if stats['moduleCount'] != 1 else ''}")
    if stats.get("lessonCount"):
        second.append(f"{stats['lessonCount']} lesson{'s' if stats['lessonCount'] != 1 else ''}")
    if stats.get("totalMinutes"):
        second.append(f"Approx. {_minutes_label(stats['totalMinutes'])}")
    return [" · ".join(x for x in first if x), " · ".join(second)]


def render_learning_prerender(program):
    """`program` is the published LearningProgram row. Public CATALOG
    columns and derived counts ("3 modules · 9 lessons · Approx. 1 hr")
    only — module/lesson titles, lesson content, assessments, enrollment
    and the external/product delivery targets are never written into the
    server HTML (a long-standing rule, see tests/test_spa_shell_geo_phase3b1.py)."""
    from app.services.learning_catalog import program_stats

    stats = program_stats(program)
    header = [_h1(program.title), _paragraph(program.subtitle)]
    for line in _program_meta_line(program, stats):
        header.append(_paragraph(line, _META_CLASS))
    instructor = program.primary_instructor
    by = (
        f'<a href="/authors/{_attr(instructor.slug)}" class="{_LINK_CLASS}">{_text(instructor.name)}</a>'
        if instructor is not None and instructor.status == "active"
        else ""
    )
    provider = program.provider_organization
    provider_html = _text(provider.name) if provider is not None and provider.status == "published" else ""
    duration = _text(f"{program.duration_value} {program.duration_unit or ''}".strip()) if program.duration_value else ""
    # product: "Premium" only, never the linked Product's price (a Product
    # purchase does not unlock Learning; see learning_access.py).
    access = {"free": "Free", "circle_only": "WSF Circle members", "product": "Premium"}.get(program.access_type, "")
    header.append(_facts([
        ("Type", _text(_humanize(program.program_type))),
        ("Level", _text(_humanize(program.difficulty_level))),
        ("Instructor", by),
        ("Provided by", provider_html),
        ("Duration", duration),
        ("Format", _text(_humanize(program.delivery_mode))),
        ("Access", _text(access)),
    ]))
    body = [
        _paragraph(program.short_description, _PARAGRAPH_CLASS),
        render_content_blocks(program.overview or []),
        _section("What you'll learn", _string_list(program.learning_outcomes)),
        _section("Skills you'll build", _string_list(program.skills)),

        _section("Prerequisites", _string_list(program.prerequisites)),
    ]
    return _main("learning", header, body)


def render_learning_path_prerender(path, programs):
    """A published Learning Path: its copy and its published courses in
    order (title, link, short description) — catalog facts only."""
    from app.services.learning_paths import path_facts

    facts = path_facts(path)
    meta = [f"{facts['courseCount']} course{'s' if facts['courseCount'] != 1 else ''}"]
    if facts.get("totalMinutes"):
        meta.append(f"Approx. {_minutes_label(facts['totalMinutes'])}")
    header = ['<p class="eyebrow">Learning Path</p>', _h1(path.title), _paragraph(path.subtitle), _paragraph(" · ".join(meta), _META_CLASS)]
    courses = "".join(
        f'<li><h3 class="{_FAQ_Q_CLASS}"><a href="/learning/{_attr(p.slug)}" class="{_LINK_CLASS}">{_text(p.title)}</a></h3>'
        f"{_paragraph(p.short_description or p.subtitle)}</li>"
        for p in programs
    )
    body = [
        _paragraph(path.short_description, _PARAGRAPH_CLASS),
        render_content_blocks(path.description or []),
        _section("Courses in this path", f"<ol>{courses}</ol>"),
    ]
    return _main("learning-path", header, body)


def render_organization_prerender(payload):
    """`payload` = OrganizationSchema().dump(org) — the same public dump
    the Organization detail API returns."""
    header = [_h1(payload.get("name")), _paragraph(payload.get("short_description"))]
    country = payload.get("country") if isinstance(payload.get("country"), dict) else {}
    location = ", ".join(_text(v) for v in (payload.get("location"), country.get("name")) if _is_nonblank(v))
    website = _http_url(payload.get("website"))
    header.append(_facts([
        ("Type", _text(_humanize(payload.get("org_type")))),
        ("Industry", _text(payload.get("industry"))),
        ("Location", location),
        ("Founded", _text(payload.get("founded_year")) if payload.get("founded_year") else ""),
        ("Website", f'<a href="{_attr(website)}" target="_blank" rel="noopener noreferrer" class="{_LINK_CLASS}">{_text(website)}</a>' if website else ""),
    ]))
    body = [render_content_blocks(payload.get("description") or [])]
    return _main("organization", header, body)


# --- AI Search / GEO Phase 3B2: secondary public detail pages ----------------
#
# Same contract as Phase 3B1: each renderer reads the anonymous public
# representation the matching public API returns (AuthorSchema,
# TopicSchema, SeriesSchema, DirectoryListingPublicSchema, the product
# API's _dump_product(..., can_view_all=False), NewsletterIssuePublicSchema)
# and shows only what that page visibly renders. No article/job grids —
# collections are Phase 3B3.


def _social_links(social):
    """Same handle -> URL patterns as AuthorProfilePage/PersonProfilePage."""
    social = social if isinstance(social, dict) else {}
    patterns = (("linkedin", "LinkedIn", "https://linkedin.com/in/{}"), ("twitter", "Twitter", "https://twitter.com/{}"),
                ("instagram", "Instagram", "https://instagram.com/{}"))
    return [(label, pattern.format(social[key])) for key, label, pattern in patterns if _is_nonblank(social.get(key))]


def _link_list(links):
    items = "".join(
        f'<li><a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" class="{_LINK_CLASS}">{_text(label)}</a></li>'
        for label, url in links
        if _http_url(url)
    )
    return f'<ul class="{_CHIPS_CLASS}">{items}</ul>' if items else ""


# --- General Page ----------------------------------------------------------------
# A published Studio Page at /<slug>: the same layout React renders
# (GeneralPage.jsx = InstitutionalPageHero + InstitutionalPageShell +
# ArticleContent). Class strings are copied from those components, so they
# exist in the built CSS and the first paint has the final geometry.
_PAGE_HERO_BAND = "border-b border-taupe-200 bg-cream"
_PAGE_HERO_INNER = "container-editorial py-16 sm:py-20 lg:py-24"
_PAGE_H1 = "mt-3 font-serif text-4xl font-semibold leading-[1.1] text-charcoal sm:text-5xl lg:text-6xl"
_PAGE_DECK = "mt-5 max-w-2xl text-lg leading-relaxed text-charcoal-600 sm:text-xl"
_PAGE_SHELL = "container-editorial py-14 sm:py-16 lg:py-20"
_PAGE_FIGURE = "mb-14 border border-taupe-200 bg-cream lg:mb-16"
_PAGE_HERO_IMG = "aspect-[7/4] w-full object-cover"
_PAGE_COLUMN = "mx-auto max-w-reading lg:max-w-3xl xl:max-w-4xl"


def render_page_prerender(payload, hero=None):
    """`payload` = PagePublicSchema dump of a PUBLISHED general Page (the
    same object the one-shot bootstrap carries). `hero` = {src, srcset,
    sizes, alt} for its hero media (same file React's MediaImage asks for),
    or None. Content goes through render_content_blocks, i.e. the shared
    sanitizer."""
    title = payload.get("title") or ""
    header = f'<h1 class="{_PAGE_H1}">{_text(title)}</h1>'
    if _is_nonblank(payload.get("subtitle")):
        header += f'<p class="{_PAGE_DECK}">{_text(payload["subtitle"])}</p>'
    figure = ""
    if hero and _is_nonblank(hero.get("src")):
        srcset = f' srcset="{_attr(hero["srcset"])}" sizes="{_attr(hero.get("sizes") or "100vw")}"' if hero.get("srcset") else ""
        figure = (
            f'<figure class="{_PAGE_FIGURE}"><img src="{_attr(hero["src"])}"{srcset} alt="{_attr(hero.get("alt") or "")}" '
            f'width="1400" height="800" fetchpriority="high" class="{_PAGE_HERO_IMG}"></figure>'
        )
    body = render_content_blocks(payload.get("content") or [])
    return (
        f'<main data-wsf-prerender="page"><div class="{_PAGE_HERO_BAND}"><div class="{_PAGE_HERO_INNER}">'
        f'<div class="max-w-3xl">{header}</div></div></div>'
        f'<div class="{_PAGE_SHELL}">{figure}<div class="{_PAGE_COLUMN}">{body}</div></div></main>'
    )


# --- System pages: About, Contact, legal documents ----------------------------------
# Mirrors AboutPage.jsx (+ AboutEditorialSections.jsx), ContactPage.jsx and
# LegalPage.jsx / GeneralPage.jsx (policy documents, LegalPageLayout.jsx).
# `payload` is always the PagePublicSchema dump of a PUBLISHED Page (the
# same object GET /pages/public/<key> returns and the one-shot bootstrap
# carries), so React's first commit shows the same content. Class strings
# are copied from those components.

def _wrap(cls, inner, tag="div"):
    return f'<{tag} class="{cls}">{inner}</{tag}>' if inner else ""


def _institutional_hero(title, subtitle, eyebrow=None, title_id=None):
    """InstitutionalPageHero.jsx."""
    eyebrow_html = f'<p class="eyebrow">{_text(eyebrow)}</p>' if _is_nonblank(eyebrow) else ""
    ident = f' id="{_attr(title_id)}" tabindex="-1"' if title_id else ""
    cls = ("scroll-mt-28 focus:outline-none " if title_id else "") + _PAGE_H1
    deck = f'<p class="{_PAGE_DECK}">{_text(subtitle)}</p>' if _is_nonblank(subtitle) else ""
    return (f'<div class="{_PAGE_HERO_BAND}"><div class="{_PAGE_HERO_INNER}"><div class="max-w-3xl">'
            f'{eyebrow_html}<h1{ident} class="{cls}">{_text(title)}</h1>{deck}</div></div></div>')


_TOC_LINK = ("block border-l-2 pl-3 transition-colors hover:text-burgundy-600 focus-visible:outline focus-visible:outline-2 "
             "focus-visible:outline-offset-2 focus-visible:outline-burgundy-600 border-transparent text-charcoal-600")


def render_legal_page_prerender(payload):
    """LegalPage.jsx: hero (H1 = page title, the "Back to top" target), then
    LegalPageLayout: "On this page" (H2/H3), Effective date / Last reviewed
    (only when set, never invented), and the document with heading anchors."""
    from app.services.first_paint import article_heading_ids

    clean = sanitize_content_blocks(payload.get("content") or [])
    ids = article_heading_ids(clean)
    entries = [(ids[i], b["text"], b.get("level") or 2) for i, b in enumerate(clean)
               if i in ids and (b.get("level") or 2) in (2, 3)]
    parts = []
    if entries:
        rows = "".join(
            f'<li><a href="#{_attr(hid)}" class="{_TOC_LINK} {"ml-3 text-[13px]" if level >= 3 else ""}">{_text(text)}</a></li>'
            for hid, text, level in entries
        )
        toc = f'<ol class="space-y-2.5 text-sm">{rows}</ol>'
        parts.append(
            '<div class="mb-8 border border-taupe-200 lg:hidden" data-print-hide>'
            '<p class="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-semibold text-charcoal">'
            f'On this page <span class="sr-only">({len(entries)} sections)</span></p></div>'
            '<aside class="hidden lg:block" data-print-hide><nav aria-label="On this page" '
            f'class="sticky top-28 max-h-[calc(100vh-8rem)] overflow-y-auto pr-2"><p class="eyebrow mb-4">On this page</p>{toc}</nav></aside>'
        )
    dates = []
    for label, value in (("Effective date", payload.get("effective_date")), ("Last reviewed", payload.get("last_reviewed_on"))):
        iso, shown = _format_date(value) if _is_nonblank(value) else (None, None)
        if shown:
            dates.append(f'<div class="flex gap-1.5"><dt>{label}:</dt><dd class="font-medium text-charcoal"><time datetime="{_attr(value)}">{shown}</time></dd></div>')
    column = ""
    if dates:
        column += ('<dl class="mb-8 flex flex-wrap gap-x-8 gap-y-1 border-b border-taupe-200 pb-6 text-sm text-charcoal-600" '
                   f'data-legal-dates>{"".join(dates)}</dl>')
    column += render_content_blocks(clean, variant="legal")
    if entries:
        column += ('<p class="mt-12 border-t border-taupe-200 pt-6" data-print-hide><a href="#document-top" '
                   'class="inline-flex items-center gap-1.5 text-sm font-semibold text-burgundy-600 hover:underline">Back to top</a></p>')
    parts.append(f'<div class="max-w-[760px] min-w-0">{column}</div>')
    grid = "lg:grid lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-14" if entries else ""
    return (
        f'<main data-wsf-prerender="page">{_institutional_hero(payload.get("title") or "", payload.get("subtitle"), title_id="document-top")}'
        f'<div class="{_PAGE_SHELL}"><div class=""><div data-legal-document class="{grid}">{"".join(parts)}</div></div></div></main>'
    )


def _about_sections(blocks):
    """AboutPage.jsx groupContentByHeading + tagSections, verbatim rules."""
    sections, current = [], None
    for block in blocks:
        if block.get("type") == "heading":
            current = {"heading": block, "blocks": []}
            sections.append(current)
        else:
            if current is None:
                current = {"heading": None, "blocks": []}
                sections.append(current)
            current["blocks"].append(block)
    list_index = next((i for i, s in enumerate(sections) if any(b.get("type") == "list" for b in s["blocks"])), -1)
    paragraph_indices = [i for i, s in enumerate(sections) if not any(b.get("type") == "list" for b in s["blocks"])]
    mission = paragraph_indices[0] if paragraph_indices else -1
    standards = paragraph_indices[-1] if len(paragraph_indices) > 1 else -1
    return [(s, "list" if i == list_index else "mission" if i == mission else "standards" if i == standards else "generic")
            for i, s in enumerate(sections)]


def _about_heading(section, cls):
    heading = section["heading"]
    return f'<h2 class="{cls}">{_text(heading["text"])}</h2>' if heading and _is_nonblank(heading.get("text")) else ""


def _about_section_html(section, kind):
    paragraphs = [b for b in section["blocks"] if b.get("type") == "paragraph"]
    if kind == "mission":
        other = render_content_blocks([b for b in section["blocks"] if b.get("type") != "paragraph"])
        paras = "".join(f'<p class="font-serif text-xl leading-[1.7] text-charcoal sm:text-2xl {"mt-6" if i else ""}">{_inline(b.get("text"))}</p>'
                        for i, b in enumerate(paragraphs) if _is_nonblank(b.get("text")))
        return ('<div class="container-editorial py-14 sm:py-16 lg:py-20"><div class="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:gap-12">'
                f'<div class="lg:col-span-4">{_about_heading(section, "font-serif text-2xl font-semibold leading-tight text-charcoal sm:text-3xl")}'
                '<div class="mt-5 h-px w-12 bg-burgundy-500"></div></div>'
                f'<div class="border-t border-taupe-200 pt-8 lg:col-span-8 lg:border-l lg:border-t-0 lg:pl-12 lg:pt-0">{paras}'
                f'{_wrap("mt-6", other)}</div></div></div>')
    if kind == "list":
        intro = "".join(f'<p class="mt-4 text-lg leading-relaxed text-charcoal-600">{_inline(b.get("text"))}</p>'
                        for b in paragraphs if _is_nonblank(b.get("text")))
        lists = ""
        for block in (b for b in section["blocks"] if b.get("type") == "list"):
            items = [i for i in (block.get("items") or []) if isinstance(i, str)]
            rows = "".join(
                f'<li class="p-6 sm:p-8 {"bg-ivory" if i % 2 == 0 else "bg-cream"} {"sm:col-span-2" if len(items) % 2 == 1 and i == len(items) - 1 else ""}">'
                f'<p aria-hidden="true" class="font-serif text-sm text-burgundy-600">{i + 1:02d}</p>'
                f'<p class="mt-3 font-serif text-lg leading-snug text-charcoal">{_inline(item)}</p></li>'
                for i, item in enumerate(items)
            )
            lists += f'<ul class="mt-10 grid grid-cols-1 gap-px border border-taupe-200 bg-taupe-200 sm:grid-cols-2">{rows}</ul>'
        other = render_content_blocks([b for b in section["blocks"] if b.get("type") not in ("paragraph", "list")])
        return ('<div class="border-t border-taupe-200 bg-ivory"><div class="container-editorial py-14 sm:py-16 lg:py-20">'
                f'<div class="max-w-2xl">{_about_heading(section, "font-serif text-2xl font-semibold text-charcoal sm:text-3xl")}{intro}</div>'
                f'{lists}{_wrap("mt-10 max-w-2xl", other)}</div></div>')
    if kind == "standards":
        other = render_content_blocks([b for b in section["blocks"] if b.get("type") != "paragraph"])
        paras = "".join(
            f'<p class="font-sans text-lg leading-relaxed text-ivory/85 [&_a]:text-ivory [&_a]:underline {"mt-5" if i else ""}">{_inline(b.get("text"))}</p>'
            for i, b in enumerate(paragraphs) if _is_nonblank(b.get("text")))
        return ('<div class="border-y border-taupe-200 bg-plum-700"><div class="container-editorial py-14 sm:py-16 lg:py-20">'
                '<div class="grid grid-cols-1 gap-6 lg:grid-cols-12 lg:gap-12"><div class="lg:col-span-4">'
                '<p class="font-sans text-xs font-semibold uppercase tracking-widest2 text-ivory/60">Our standards</p>'
                f'{_about_heading(section, "mt-2 font-serif text-2xl font-semibold text-ivory sm:text-3xl")}</div>'
                f'<div class="lg:col-span-8">{paras}{_wrap("mt-5 text-ivory/85", other)}</div></div></div></div>')
    return ('<div class="container-editorial py-10"><div class="mx-auto max-w-reading">'
            f'{_about_heading(section, "font-serif text-2xl font-semibold text-charcoal sm:text-3xl")}'
            f'{render_content_blocks(section["blocks"])}</div></div>')


_ABOUT_DECORATION = (
    '<div aria-hidden="true" class="hidden lg:col-span-5 lg:block"><div class="border-l-2 border-burgundy-500 pl-10">'
    '<p class="font-serif text-3xl italic leading-tight text-plum-700">Women</p>'
    '<p class="mt-2 font-serif text-3xl italic leading-tight text-charcoal/60">Stories</p>'
    '<p class="mt-2 font-serif text-3xl italic leading-tight text-plum-700">Opportunity</p>'
    '<p class="mt-2 font-serif text-3xl italic leading-tight text-charcoal/60">Growth</p>'
    '<div class="mt-8 h-px w-16 bg-taupe-300"></div>'
    '<p class="mt-6 font-sans text-xs font-semibold uppercase tracking-widest2 text-charcoal-600/60">Stories &bull; Opportunity &bull; Growth</p>'
    '</div></div>'
)


def render_about_page_prerender(payload, hero=None):
    """AboutPage.jsx: cream hero (eyebrow, H1, subtitle, decorative words),
    optional hero image band, then the CMS content grouped into the same
    mission / capabilities / standards / generic sections."""
    clean = sanitize_content_blocks(payload.get("content") or [])
    deck = (f'<p class="mt-5 max-w-xl text-lg leading-relaxed text-charcoal-600 sm:text-xl">{_text(payload["subtitle"])}</p>'
            if _is_nonblank(payload.get("subtitle")) else "")
    head = ('<div class="border-b border-taupe-200 bg-cream"><div class="container-editorial grid grid-cols-1 gap-10 py-12 sm:py-16 '
            'lg:grid-cols-12 lg:items-center lg:gap-16 lg:py-20"><div class="lg:col-span-7"><p class="eyebrow">About Us</p>'
            '<h1 class="mt-3 font-serif text-4xl font-semibold leading-[1.08] text-charcoal sm:text-5xl lg:text-[3.25rem]">'
            f'{_text(payload.get("title") or "")}</h1>{deck}</div>{_ABOUT_DECORATION}</div></div>')
    figure = ""
    if hero and _is_nonblank(hero.get("src")):
        srcset = f' srcset="{_attr(hero["srcset"])}" sizes="{_attr(hero.get("sizes") or "100vw")}"' if hero.get("srcset") else ""
        figure = ('<div class="container-editorial pt-14 sm:pt-16 lg:pt-20"><figure class="border border-taupe-200 bg-cream lg:ml-[10%]">'
                  f'<img src="{_attr(hero["src"])}"{srcset} alt="{_attr(hero.get("alt") or "")}" width="1400" height="700" '
                  'fetchpriority="high" class="aspect-[2/1] w-full object-cover"></figure></div>')
    body = "".join(_about_section_html(section, kind) for section, kind in _about_sections(clean))
    return f'<main data-wsf-prerender="page"><div>{head}<div>{figure}{body}</div></div></main>'


# ContactPage.jsx SPECIALIZED_ROUTES, verbatim (test_seo_corrections checks
# the two stay identical).
CONTACT_SPECIALIZED_ROUTES = (
    ("Partnership or sponsorship inquiry", "Sponsored content, events, or brand collaborations.", "/partnerships"),
    ("Advertising inquiry", "Media kit, rates, and ad placements.", "/advertise"),
    ("Share your story", "Submit a personal or career story for editorial review.", "/submit"),
    ("Nominate someone", "Nominate a woman for recognition.", "/nominate"),
    ("Mentorship", "Apply as a mentor or mentee.", "/mentorship"),
)


def render_contact_page_prerender(payload, contact_email=None):
    """ContactPage.jsx without its form (an interactive form, rendered by
    React only): hero, CMS content, the dedicated routes and the public
    Site Settings contact email. Never any submission data."""
    hero = _institutional_hero(payload.get("title") or "", payload.get("subtitle"), eyebrow="Contact")
    content = render_content_blocks(payload.get("content") or [])
    shell = (f'<div class="{_PAGE_SHELL}"><div class="mx-auto max-w-reading">{content}</div></div>' if content else "")
    routes = "".join(
        f'<a href="{_attr(to)}" class="group flex items-start justify-between gap-4 py-5 transition-colors hover:bg-ivory/60"><div>'
        f'<p class="font-serif text-lg font-medium text-charcoal group-hover:text-burgundy-600">{_text(label)}</p>'
        f'<p class="mt-1 text-sm text-charcoal-600">{_text(description)}</p></div></a>'
        for label, description, to in CONTACT_SPECIALIZED_ROUTES
    )
    email = ""
    if _is_nonblank(contact_email) and re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+", contact_email.strip()):
        address = contact_email.strip()
        email = ('<div class="mt-8 border border-taupe-200 bg-ivory p-6"><p class="eyebrow flex items-center gap-2">Prefer email?</p>'
                 f'<p class="mt-3 text-sm leading-relaxed text-charcoal-600">Reach us directly at <a href="mailto:{_attr(address)}" '
                 f'class="font-medium text-burgundy-600 hover:underline">{_text(address)}</a>.</p></div>')
    return (
        f'<main data-wsf-prerender="page">{hero}{shell}'
        '<div class="border-t border-taupe-200 bg-cream/50"><div class="container-editorial py-14 sm:py-16 lg:py-20">'
        '<div class="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:gap-16"><div class="lg:col-span-5">'
        '<p class="eyebrow">Looking for something specific?</p>'
        '<h2 class="mt-2 font-serif text-2xl font-semibold text-charcoal sm:text-3xl">A dedicated route for common requests</h2>'
        '<p class="mt-3 text-sm leading-relaxed text-charcoal-600">These have their own process — you&rsquo;ll get a faster, more '
        'relevant response there than through the general form.</p>'
        f'<div class="mt-8 divide-y divide-taupe-200 border-y border-taupe-200">{routes}</div>{email}</div>'
        '<div class="lg:col-span-7"><div class="border border-taupe-200 bg-ivory p-6 sm:p-10"><p class="eyebrow">General inquiry</p>'
        '<h2 class="mt-2 font-serif text-2xl font-semibold text-charcoal sm:text-3xl">Send us a message</h2>'
        '<p class="mt-3 text-sm leading-relaxed text-charcoal-600">For everything else — feedback, technical issues, media requests, '
        'speaking inquiries, or anything not listed here.</p></div></div></div></div></div></main>'
    )


# --- Public landing pages (PageHeader.jsx layout) -----------------------------------
# Advertise / Community (their published CMS singleton), Partnerships and the
# Submit / Nominate / Directory-submit entry pages. Only copy those React
# pages already show; never the forms, never member data or counts.
_LANDING_BAND = "border-b border-taupe-200 bg-cream py-12 sm:py-16"
_LANDING_H1 = "mt-2 font-serif text-4xl font-semibold text-charcoal sm:text-5xl"
_LANDING_DECK = "mt-3 max-w-2xl text-base text-charcoal-600 sm:text-lg"
_LANDING_H2 = "font-serif text-3xl font-semibold text-charcoal"
_LANDING_H3 = "font-serif text-lg font-semibold text-charcoal"
_LANDING_CARD = "border border-taupe-200 bg-white p-5"


def render_landing_prerender(marker, eyebrow, title, description, sections=(), header_extra=""):
    header = (f'<div class="{_LANDING_BAND}"><div class="container-editorial">'
              f'{_wrap("eyebrow", _text(eyebrow) if _is_nonblank(eyebrow) else "", "p")}'
              f'<h1 class="{_LANDING_H1}">{_text(title)}</h1>'
              f'{_wrap(_LANDING_DECK, _text(description) if _is_nonblank(description) else "", "p")}'
              f'{header_extra}</div></div>')
    body = "".join(s for s in sections if s)
    return f'<main data-wsf-prerender="{_attr(marker)}"><div>{header}{_wrap("container-editorial py-14", body)}</div></main>'


def _landing_cards(heading, cards):
    cards = [c for c in cards if c]
    if not cards:
        return ""
    return (f'<div class="border-b border-taupe-200 py-14"><h2 class="{_LANDING_H2}">{heading}</h2>'
            f'<div class="mt-8 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">{"".join(cards)}</div></div>')


def _landing_card(title, description=None, extra=""):
    if not _is_nonblank(title):
        return ""
    return (f'<div class="{_LANDING_CARD}"><h3 class="{_LANDING_H3}">{_text(title)}</h3>'
            f'{_wrap("mt-2 text-sm text-charcoal-600", _text(description) if _is_nonblank(description) else "", "p")}{extra}</div>')


def _landing_blocks(blocks, first=False):
    html = render_content_blocks(blocks or [])
    return f'<div class="mx-auto max-w-3xl border-b border-taupe-200 {"pb-14" if first else "py-14"}">{html}</div>' if html else ""


def _landing_faq(faq):
    rows = "".join(
        f'<div><h3 class="{_LANDING_H3}">{_text(f.get("question"))}</h3><p class="mt-1 text-sm text-charcoal-600">{_text(f.get("answer") or "")}</p></div>'
        for f in faq or [] if isinstance(f, dict) and _is_nonblank(f.get("question"))
    )
    return (f'<div class="border-b border-taupe-200 py-14"><h2 class="{_LANDING_H2}">Frequently Asked Questions</h2>'
            f'<div class="mt-8 space-y-6">{rows}</div></div>') if rows else ""


def _landing_cta(heading, description, extra=""):
    return ('<div class="grid grid-cols-1 gap-10 border-t border-taupe-200 py-14 lg:grid-cols-2"><div>'
            f'<h2 class="font-serif text-2xl font-semibold text-charcoal">{_text(heading)}</h2>'
            f'<p class="mt-3 text-base text-charcoal-600">{_text(description)}</p>{extra}</div></div>')


def _hero_image(media):
    url = _safe_media_url(media)
    if not url:
        return ""
    return (f'<div class="mb-14"><img src="{_attr(url)}" alt="{_attr((media or {}).get("alt_text") or "")}" width="1200" height="600" '
            'class="w-full object-cover"></div>')


def render_advertise_prerender(page, metrics=(), offerings=()):
    """AdvertisePage.jsx for its published CMS page (build_public_advertise_
    page), public metrics and active offerings — the GET /advertise/public
    payload. No form, no prices (React formats those)."""
    hero = page.get("hero") or {}
    kit = page.get("mediaKit") or {}
    kit_link = (f'<a href="{_attr(kit["url"])}" class="btn-primary mt-6 inline-flex">{_text(kit.get("title") or "Download media kit")}</a>'
                if _internal_or_http(kit.get("url")) else "")
    metric_html = "".join(
        f'<div class="text-center"><p class="font-serif text-3xl font-semibold text-burgundy-600 sm:text-4xl">{_text(m.get("value"))} {_text(m.get("unit") or "")}</p>'
        f'<p class="mt-1 text-xs uppercase tracking-wide text-charcoal-600">{_text(m.get("label") or "")}</p></div>'
        for m in metrics if _is_nonblank(str(m.get("value") or ""))
    )
    audience = ""
    overview = _text(page["audienceOverview"]) if _is_nonblank(page.get("audienceOverview")) else ""
    if overview or metric_html:
        audience = ('<div class="border-b border-taupe-200 py-14">'
                    f'{_wrap("mx-auto max-w-3xl text-base text-charcoal-600", overview, "p")}'
                    f'{_wrap("mt-8 grid grid-cols-2 gap-6 sm:grid-cols-4", metric_html)}</div>')
    cards = []
    for o in offerings:
        features = [f for f in o.get("features") or [] if _is_nonblank(f)]
        rows = "".join("<li>&bull; " + _text(f) + "</li>" for f in features)
        extra = f'<ul class="mt-3 space-y-1 text-sm text-charcoal-600">{rows}</ul>' if features else ""
        cards.append(_landing_card(o.get("name"), o.get("shortDescription"), extra))
    contact = page.get("contact") or {}
    contact_html = ""
    email = contact.get("email")
    if _is_nonblank(email) or _is_nonblank(contact.get("note")):
        email_html = (f'<p>Email us directly: <a href="mailto:{_attr(email.strip())}" class="font-semibold text-burgundy-600 hover:underline">{_text(email.strip())}</a></p>'
                      if _is_nonblank(email) else "")
        note = f'<p class="mt-2">{_text(contact["note"])}</p>' if _is_nonblank(contact.get("note")) else ""
        contact_html = f'<div class="mt-6 border border-taupe-200 bg-white p-5 text-sm text-charcoal-600">{email_html}{note}</div>'
    cta = page.get("cta") or {}
    return render_landing_prerender(
        "advertise", "Advertise", hero.get("heading") or "Advertise With Women Shaping Futures", hero.get("description"),
        [
            _hero_image(hero.get("media")),
            _landing_blocks(page.get("introContent"), first=True),
            audience,
            _landing_blocks(page.get("whyContent")),
            _landing_cards("Advertising &amp; Partnership Offerings", cards),
            _landing_faq(page.get("faq")),
            '<p class="py-10 text-center text-xs text-charcoal-600/60">Advertising and sponsored content on Women Shaping Futures is always '
            'clearly disclosed and never presented as independent editorial coverage.</p>',
            _landing_cta(cta.get("heading") or "Let's talk", cta.get("description") or "Tell us about your goals and our team will follow up.", contact_html),
        ],
        header_extra=kit_link,
    )


def render_community_prerender(page):
    """CommunityPage.jsx for its published CMS page (build_public_community_
    page). Member counts and the join form are React-only."""
    hero = page.get("hero") or {}
    who = page.get("whoForText")
    how = page.get("howToJoinText")
    who_how = ""
    if _is_nonblank(who) or _is_nonblank(how):
        cols = "".join(
            f'<div><h3 class="{_LANDING_H3}">{label}</h3><p class="mt-2 text-sm text-charcoal-600">{_text(value)}</p></div>'
            for label, value in (("Who it&#x27;s for", who), ("How to join", how)) if _is_nonblank(value)
        )
        who_how = f'<div class="grid grid-cols-1 gap-10 border-b border-taupe-200 py-14 sm:grid-cols-2">{cols}</div>'
    cta = page.get("cta") or {}
    return render_landing_prerender(
        "community", "Community", hero.get("heading") or "The WSF Community", hero.get("description"),
        [
            _hero_image(hero.get("media")),
            _landing_blocks(page.get("introContent"), first=True),
            _landing_cards("Why join", [_landing_card(b.get("title"), b.get("description")) for b in page.get("benefits") or [] if isinstance(b, dict)]),
            who_how,
            _landing_faq(page.get("faq")),
            _landing_cta(cta.get("heading") or "Join the community", cta.get("description") or "Tell us a bit about yourself and we will be in touch."),
        ],
    )


# PartnershipsPage.jsx: its fixed header copy and the partnership formats
# whose wording does not depend on live audience numbers (the two that do
# are added by React once those numbers load; nothing is estimated here).
PARTNERSHIPS_HEADER = (
    "Partnerships", "Reach Women Shaping the Future",
    "Partner with a trusted editorial platform read by ambitious, career-driven women around the world, with particularly strong readership in the United States.",
)
PARTNERSHIP_FORMATS = (
    ("Sponsored Editorial", "A commissioned story or profile, clearly labeled, written in our editorial voice."),
    ("Sponsored Series", "Co-brand an ongoing series like Founder Stories with your organization."),
    ("Employer Branding", "Featured job placements and employer profile pages for talent attraction."),
    ("Event Sponsorship", "Brand presence at the Women in Leadership Summit and WSF webinars."),
    ("Sponsored Resources", "Co-branded guides, templates, and worksheets in our resource library."),
    ("Research Partnerships", "Co-commissioned reports and original research on women in business."),
)


def render_partnerships_prerender():
    eyebrow, title, description = PARTNERSHIPS_HEADER
    cards = "".join(_landing_card(t, d) for t, d in PARTNERSHIP_FORMATS)
    return render_landing_prerender(
        "partnerships", eyebrow, title, description,
        [
            f'<div class="py-14"><h2 class="{_LANDING_H2}">Available Partnership Formats</h2>'
            f'<div class="mt-8 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">{cards}</div></div>',
            '<div id="media-kit" class="grid grid-cols-1 gap-10 border-t border-taupe-200 py-14 lg:grid-cols-8"><div class="lg:col-span-3">'
            '<h2 class="font-serif text-2xl font-semibold text-charcoal">Let&#x27;s talk</h2><p class="mt-3 text-base text-charcoal-600">'
            'Tell us about your organization and what you have in mind. Our team reviews every partnership inquiry and will follow up from there.'
            '</p></div></div>',
        ],
        header_extra='<a href="#media-kit" class="btn-primary mt-6 inline-flex">Request our media kit</a>',
    )


# Submission entry pages: PageHeader copy of NominatePage.jsx,
# SubmitStoryPage.jsx and DirectorySubmitPage.jsx, verbatim. Their forms are
# React-only.
SUBMISSION_PAGE_HEADERS = {
    "nominate": ("Nominate", "Nominate a Woman",
                 "Women Shaping Futures features women making meaningful impact worldwide — in leadership, business, careers, workplaces, entrepreneurship, community, education, and beyond. Nomination doesn't guarantee recognition, but our editorial team reviews every nomination."),
    "submit": ("Submit", "Submit Your Story",
               "Women Shaping Futures publishes stories from women around the world — career journeys, leadership stories, founder stories, workplace stories, reinvention, and more. Submission doesn't guarantee publication, but our editorial team reviews every story we receive."),
    "directory/submit": ("Directory", "Submit Your Business",
                         "Tell us about your women-owned, women-led, or women-founded business or professional organization. Every submission is reviewed by WSF staff before anything is published — nothing goes live automatically."),
}


def render_submission_page_prerender(subpath):
    eyebrow, title, description = SUBMISSION_PAGE_HEADERS[subpath]
    return render_landing_prerender(subpath.replace("/", "-"), eyebrow, title, description)


# --- Site footer links (Footer.jsx link groups) -------------------------------------
def render_footer_links(footer):
    """The configured public footer groups (GET /public/footer, already
    filtered to visible, public-eligible links), so every page's first HTML
    carries the same crawlable footer links React then renders. Inside #root:
    React's first commit replaces it with the real Footer."""
    groups = []
    for group in (footer or {}).get("groups") or []:
        links = []
        for item in group.get("items") or []:
            url, label = item.get("url"), item.get("label")
            if not (_is_nonblank(label) and _internal_or_http(url)) or url.startswith("//"):
                continue
            ext = ' target="_blank" rel="noopener noreferrer"' if item.get("openNewTab") and not url.startswith("/") else ""
            links.append(f'<li><a href="{_attr(url)}"{ext} class="text-sm text-ivory/85 transition-colors hover:text-blush-200">{_text(label)}</a></li>')
        if links:
            heading = f'<h3 class="text-xs font-semibold uppercase tracking-widest2 text-ivory/60">{_text(group.get("heading") or "")}</h3>'
            groups.append(f'<div>{heading}<ul class="mt-4 space-y-2.5">{"".join(links)}</ul></div>')
    if not groups:
        return ""
    return ('<footer data-wsf-prerender-footer class="bg-charcoal-800 text-ivory"><nav aria-label="Footer">'
            f'<div class="container-editorial grid grid-cols-1 gap-10 py-14 sm:grid-cols-2 lg:grid-cols-5">{"".join(groups)}</div></nav></footer>')


# --- Author authority profile -------------------------------------------------------
# A dedicated first paint that mirrors frontend/src/pages/AuthorProfilePage.jsx
# (cream hero band: 4:5 portrait left, name, subtitle, short intro, facts and
# links right; then About, Credentials, Learn with, Career tools, the article
# archive and Sources), so React's first commit replaces it with a
# near-identical page. Every class string below is copied from that React
# source (or Breadcrumb.jsx / CredentialsList.jsx), so it exists in the built
# Tailwind CSS.
_AUTHOR_HERO_BAND = "border-b border-taupe-200 bg-cream"
_AUTHOR_HERO_INNER = "container-editorial max-w-[1240px] pb-10 pt-5 lg:pb-14"
_AUTHOR_HERO_GRID = (
    "mt-6 grid grid-cols-1 gap-6 sm:grid-cols-[200px_minmax(0,1fr)] sm:gap-10 lg:mt-8 "
    "lg:grid-cols-[300px_minmax(0,1fr)] lg:gap-16"
)
_AUTHOR_PORTRAIT = "aspect-[4/5] w-[160px] rounded-media border border-taupe-200 object-cover sm:w-full"
_AUTHOR_INITIALS = (
    "flex aspect-[4/5] w-[160px] items-center justify-center rounded-media border border-taupe-200 bg-ivory-200 "
    "font-serif text-5xl text-burgundy-600 sm:w-full lg:text-7xl"
)
_AUTHOR_IDENTITY = "min-w-0 self-center"
_AUTHOR_H1 = "font-serif text-[36px] font-semibold leading-[1.05] text-charcoal sm:text-5xl lg:text-[60px]"
_AUTHOR_SUBTITLE_LINE = "mt-3 font-serif text-lg leading-snug text-burgundy-700 sm:text-xl"
_AUTHOR_INTRO = "mt-5 max-w-reading text-base leading-relaxed text-charcoal-700 sm:text-[17px]"
_AUTHOR_FACTS = "mt-6 grid max-w-reading grid-cols-1 gap-x-8 gap-y-4 border-t border-taupe-200 pt-5 sm:grid-cols-2"
_AUTHOR_FACT_LABEL = "text-[11px] font-semibold uppercase tracking-widest2 text-charcoal-600"
_AUTHOR_FACT_VALUE = "mt-1 text-sm text-charcoal-700"
_AUTHOR_TOPIC_LINK = (
    "font-medium text-charcoal underline decoration-taupe-300 underline-offset-4 "
    "hover:text-burgundy-600 hover:decoration-burgundy-600"
)
_AUTHOR_LINK = (
    "inline-flex items-center gap-1.5 border-b border-taupe-300 pb-0.5 font-semibold text-charcoal "
    "transition-colors hover:border-burgundy-600 hover:text-burgundy-600"
)
_AUTHOR_SECTION = "border-t border-taupe-200 py-14 lg:py-16"
_AUTHOR_H2 = "font-serif text-2xl font-semibold text-charcoal sm:text-3xl"
_AUTHOR_SUBTITLE = "mt-2 text-sm text-charcoal-600"
_AUTHOR_SOCIAL_LABELS = {"Twitter": "X (Twitter)"}
_AUTHOR_BIO = "mt-6 text-[17px] leading-[1.75] text-charcoal-700 sm:text-lg [&_li_a]:text-burgundy-600 [&_li_a]:underline [&_li_a]:underline-offset-2 [&_p_a]:text-burgundy-600 [&_p_a]:underline [&_p_a]:underline-offset-2"

# Education facts derived from credentials (no separate field). Same rule as
# authorEducation() in utils/authorAuthority.js; both are tested against
# tests/fixtures/author_education_cases.json.
_EDUCATION_CATEGORY = re.compile(r"\b(degree|education|academic|diploma)\b", re.I)
_EDUCATION_NAME = re.compile(r"^(b\.?a\b|b\.?sc|ba\b|bsc|ma\b|msc|mba|phd|ph\.d|llb|llm|bachelor|master|doctor|doctorate)", re.I)


def author_education(credentials):
    out = []
    for c in credentials or []:
        if not isinstance(c, dict):
            continue
        name = (c.get("name") or "").strip()
        if not name or not (_EDUCATION_CATEGORY.search(c.get("category") or "") or _EDUCATION_NAME.match(name)):
            continue
        out.append(", ".join(v for v in (name, (c.get("issuer") or "").strip()) if v))
        if len(out) == 2:
            break
    return out


def author_place(payload):
    """"Nairobi, Kenya" — same rule as authorPlace() in utils/authorAuthority.js."""
    location = (payload.get("location") or "").strip()
    country = ((payload.get("country") or {}).get("name") or "").strip() if isinstance(payload.get("country"), dict) else ""
    if location and country and country.lower() not in location.lower():
        return f"{location}, {country}"
    return location or country


def author_initials(name):
    parts = (name or "").split()
    if not parts:
        return ""
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def _author_breadcrumbs(name):
    # Same structure/classes as components/ui/Breadcrumb.jsx (a text
    # separator stands in for its decorative chevron icon).
    sep = '<span class="text-charcoal-600">›</span>'
    return (
        '<div class="opacity-80"><nav aria-label="Breadcrumb" class="text-xs text-charcoal-600">'
        '<ol class="flex flex-wrap items-center gap-1.5">'
        '<li><a href="/" class="hover:text-burgundy-600">Home</a></li>'
        f'<li class="flex items-center gap-1.5">{sep}<a href="/authors" class="hover:text-burgundy-600">Authors</a></li>'
        f'<li class="flex items-center gap-1.5">{sep}<span class="text-charcoal" aria-current="page">{_text(name)}</span></li>'
        "</ol></nav></div>"
    )


def _author_portrait(name, portrait):
    if portrait and _is_nonblank(portrait.get("src")):
        srcset = f' srcset="{_attr(portrait["srcset"])}" sizes="{_attr(portrait.get("sizes") or "")}"' if portrait.get("srcset") else ""
        return (
            f'<img src="{_attr(portrait["src"])}"{srcset} alt="{_attr(portrait.get("alt") or f"Portrait of {name}")}" '
            f'width="600" height="750" fetchpriority="high" class="{_AUTHOR_PORTRAIT}">'
        )
    initials = author_initials(name)
    return f'<div role="img" aria-label="{_attr(f"Portrait placeholder for {name}")}" class="{_AUTHOR_INITIALS}">{_text(initials)}</div>'


def _author_section(section_id, heading, subtitle, inner):
    return (
        f'<section aria-labelledby="{section_id}" class="{_AUTHOR_SECTION}">'
        f'<h2 id="{section_id}" class="{_AUTHOR_H2}">{_text(heading)}</h2>'
        + (f'<p class="{_AUTHOR_SUBTITLE}">{_text(subtitle)}</p>' if subtitle else "")
        + f"{inner}</section>"
    )


def render_author_prerender(payload, authority=None, portrait=None):
    """`payload` = the public Author payload (AuthorSchema dump + public
    filtering): `person` is null unless published, `topics` holds only
    published Topics. `authority` = app/services/author_authority.py's
    bounded block (counts, Resources, Learning programs, latest Articles)
    — the paginated archive itself is never server-rendered. `portrait` =
    {src, srcset, sizes, alt} built from the public Media variants (the same
    file AuthorProfilePage's MediaImage will request), or None.

    Semantic order: name, subtitle (headline, else role), short intro,
    facts (Location, Role, Education, Areas of expertise), links; then
    About, Credentials, Learning, Resources, Articles, Sources. No counters."""
    authority = authority or {}
    name = payload.get("name") or ""
    first_name = name.split(" ")[0]
    headline = (payload.get("headline") or "").strip()
    role = (payload.get("role") or "").strip()

    identity = [f'<h1 class="{_AUTHOR_H1}">{_text(name)}</h1>']
    if headline or role:
        identity.append(f'<p class="{_AUTHOR_SUBTITLE_LINE}">{_text(headline or role)}</p>')
    if _is_nonblank(payload.get("short_bio")):
        identity.append(f'<p class="{_AUTHOR_INTRO}">{_text(payload["short_bio"].strip())}</p>')

    facts = []
    place = author_place(payload)
    if place:
        facts.append(("location", "Location", f'<dd class="{_AUTHOR_FACT_VALUE}">{_text(place)}</dd>'))
    if headline and role:
        facts.append(("role", "Role", f'<dd class="{_AUTHOR_FACT_VALUE}">{_text(role)}</dd>'))
    education = author_education([c for c in payload.get("credentials") or [] if isinstance(c, dict)])
    if education:
        facts.append(("education", "Education", "".join(f'<dd class="{_AUTHOR_FACT_VALUE}">{_text(e)}</dd>' for e in education)))
    topics = [t for t in (payload.get("topics") or []) if isinstance(t, dict) and _is_nonblank(t.get("slug")) and _is_nonblank(t.get("name"))]
    if topics:
        links_html = ", ".join(
            f'<span><a href="/topics/{_attr(t["slug"])}" class="{_AUTHOR_TOPIC_LINK}">{_text(t["name"])}</a></span>' for t in topics
        )
        facts.append(("topics", "Areas of expertise", f'<dd class="{_AUTHOR_FACT_VALUE}">{links_html}</dd>'))
    if facts:
        cells = "".join(
            f'<div{" class=" + chr(34) + "sm:col-span-2" + chr(34) if key == "topics" else ""}>'
            f'<dt class="{_AUTHOR_FACT_LABEL}">{label}</dt>{value}</div>'
            for key, label, value in facts
        )
        identity.append(f'<dl class="{_AUTHOR_FACTS}">{cells}</dl>')

    links = ([("Website", payload.get("website"))] if _http_url(payload.get("website")) else []) + _social_links(payload.get("social"))
    link_items = [
        f'<li><a href="{_attr(url)}" target="_blank" rel="noopener noreferrer" class="{_AUTHOR_LINK}">'
        f'{_text(_AUTHOR_SOCIAL_LABELS.get(label, label))}<span class="sr-only"> (opens in a new tab)</span></a></li>'
        for label, url in links if _http_url(url)
    ]
    person = payload.get("person") if isinstance(payload.get("person"), dict) else None
    if person and _is_nonblank(person.get("slug")):
        link_items.append(
            f'<li><a href="/people/{_attr(person["slug"])}" class="inline-flex items-center gap-1 font-semibold text-burgundy-600 hover:underline">'
            "View full profile →</a></li>"
        )
    if link_items:
        identity.append(f'<ul class="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">{"".join(link_items)}</ul>')

    hero = (
        f'<header class="{_AUTHOR_HERO_BAND}"><div class="{_AUTHOR_HERO_INNER}">{_author_breadcrumbs(name)}'
        f'<div class="{_AUTHOR_HERO_GRID}">{_author_portrait(name, portrait)}<div class="{_AUTHOR_IDENTITY}">{"".join(identity)}</div></div>'
        "</div></header>"
    )

    body = []
    bio = render_content_blocks(payload.get("bio") or [])
    if bio:
        body.append(
            '<section aria-labelledby="author-about" class="py-14 lg:py-16"><div class="max-w-reading">'
            f'<h2 id="author-about" class="{_AUTHOR_H2}">About {_text(first_name)}</h2>'
            f'<div class="{_attr(_AUTHOR_BIO)}">{bio}</div></div></section>'
        )
    credentials = render_credentials(payload.get("credentials") or [], "author-credentials")
    if credentials:
        wrapper = "pb-14 pt-4 lg:pb-16 " + ("border-t border-taupe-200" if bio else "")
        body.append(f'<div class="{wrapper.strip()}"><div class="max-w-reading">{credentials}</div></div>')

    programs = [p for p in authority.get("learningPrograms") or [] if isinstance(p, dict) and _is_nonblank(p.get("slug"))]
    if programs:
        body.append(_author_section("author-learning", f"Learn with {first_name}", f"Courses and learning programs taught by {first_name}.",
                                    _item_list(_learning_card(p) for p in programs)))
    resources = [r for r in authority.get("resources") or [] if isinstance(r, dict) and _is_nonblank(r.get("slug"))]
    if resources:
        body.append(_author_section("author-resources", f"Career tools by {first_name}",
                                    f"Practical guides, templates and toolkits created by {first_name}.",
                                    _item_list(_resource_card(r) for r in resources)))
    articles = [a for a in authority.get("latestArticles") or [] if isinstance(a, dict) and _is_nonblank(a.get("slug"))]
    if articles:
        total = (authority.get("counts") or {}).get("articles")
        count = (f'<p class="text-sm text-charcoal-600">{total} {"article" if total == 1 else "articles"}</p>'
                 if isinstance(total, int) and total > 0 else "")
        body.append(
            '<section aria-labelledby="author-articles" class="border-t border-taupe-200 py-14 lg:py-16">'
            '<div class="flex flex-wrap items-baseline justify-between gap-2">'
            f'<h2 id="author-articles" class="{_AUTHOR_H2}">Browse all of {_text(first_name)}’s articles</h2>{count}</div>'
            f'{_item_list(_article_card(a) for a in articles)}</section>'
        )
    sources = render_source_references(payload.get("sources") or [], "author-sources")
    if sources:
        body.append(f'<div class="max-w-reading pb-14 text-sm">{sources}</div>')

    return (
        f'<main data-wsf-prerender="author">{hero}'
        f'<div class="container-editorial max-w-[1240px]">{"".join(body)}</div></main>'
    )


def _editorial_depth(payload, people_heading, people_key, people_card, sources_id):
    """GEO Phase 4C — the shared Topic/Series editorial body, in the same
    order React renders it: long-form content (render_content_blocks,
    re-sanitized), "Start here" (the published-only featured Article — the
    public detail schema already nulls a non-published pick), the bounded
    contributors/people list, then Sources & references. Every section is
    omitted when empty. The paginated article archive is deliberately not
    server-rendered here (Phase 3B principle)."""
    body = [render_content_blocks(payload.get("content") or [])]
    featured = payload.get("featured_article")
    if isinstance(featured, dict) and _is_nonblank(featured.get("slug")):
        body.append(_section("Start here", _item_list([_article_card(featured)])))
    people = [p for p in (payload.get(people_key) or []) if isinstance(p, dict) and _is_nonblank(p.get("slug"))]
    if people:
        body.append(_section(people_heading, _item_list(people_card(p) for p in people)))
    body.append(render_source_references(payload.get("sources") or [], sources_id))
    return body


def render_topic_prerender(payload):
    """`payload` = TopicDetailSchema().dump(topic) — the same public Topic
    detail the API returns (published-only featured Article, active-only
    contributors)."""
    header = [f'<p class="eyebrow">Topic</p>', _h1(payload.get("name")), _paragraph(payload.get("description"))]
    body = _editorial_depth(payload, "Contributors covering this topic", "contributors", _author_card, "topic-sources")
    return _main("topic", header, body)


def render_series_prerender(payload):
    """`payload` = SeriesDetailSchema().dump(series) — published-only
    featured Article, published-only People, and a sponsor disclosure only
    while the sponsoring Organization is itself published."""
    header = [f'<p class="eyebrow">Series</p>', _h1(payload.get("name")), _paragraph(payload.get("subtitle"))]
    header.append(_paragraph(payload.get("description"), _PARAGRAPH_CLASS))
    sponsor = payload.get("sponsor_organization") if isinstance(payload.get("sponsor_organization"), dict) else None
    if sponsor and _is_nonblank(sponsor.get("name")):
        header.append(f'<p class="{_SPONSOR_LINE_CLASS}">Presented in partnership with {_text(sponsor["name"])}</p>')
    body = _editorial_depth(payload, "People in this series", "people", _person_card, "series-sources")
    return _main("series", header, body)


_SPONSOR_LINE_CLASS = "mt-4 text-xs uppercase tracking-wide text-charcoal-600/70"


_DIRECTORY_LISTING_TYPE_LABELS = {
    "business": "Business", "nonprofit": "Nonprofit", "professional_service": "Professional service",
    "social_enterprise": "Social enterprise", "association": "Professional association",
}
_DIRECTORY_OWNERSHIP_LABELS = {
    "women_owned": "Women-owned", "women_led": "Women-led", "women_founded": "Women-founded", "women_focused": "Women-focused",
}
_DIRECTORY_SERVICE_MODE_LABELS = {
    "local": "Local", "national": "National", "international": "International",
    "remote": "Remote", "online": "Online", "in_person": "In person",
}


def render_directory_prerender(payload):
    """`payload` = DirectoryListingPublicSchema().dump(listing) — excludes
    verification notes, rejection reasons, reviewer/verifier identity and
    all submitter data by construction. Labels mirror
    frontend/src/constants/directory.js."""
    org = payload.get("organization") if isinstance(payload.get("organization"), dict) else {}
    country = org.get("country") if isinstance(org.get("country"), dict) else {}
    place = ", ".join(_text(v) for v in (org.get("location"), country.get("name")) if _is_nonblank(v))
    meta = " · ".join(v for v in (_text(_DIRECTORY_LISTING_TYPE_LABELS.get(payload.get("listing_type"), "")), _text(org.get("industry")), place) if v)
    header = [_h1(org.get("name"))]
    if meta:
        header.append(f'<p class="{_META_CLASS}">{meta}</p>')
    if _http_url(org.get("website")):
        header.append(_external_link(org["website"], "Visit website"))
    badges = [_DIRECTORY_OWNERSHIP_LABELS.get(payload.get("ownership_classification"), "")]
    if payload.get("verification_status") == "verified":
        badges.append("Verified by WSF")
    badges += [c.get("name") for c in (payload.get("categories") or []) if isinstance(c, dict)]
    chips = "".join(f'<li class="{_CHIP_CLASS}">{_text(b)}</li>' for b in badges if _is_nonblank(b))
    if chips:
        header.append(f'<ul class="{_CHIPS_CLASS}">{chips}</ul>')
    modes = ", ".join(_DIRECTORY_SERVICE_MODE_LABELS.get(m, "") for m in (payload.get("service_modes") or []) if _DIRECTORY_SERVICE_MODE_LABELS.get(m))
    contact = []
    email = payload.get("public_contact_email")
    if _is_nonblank(email) and "@" in email:
        contact.append(f'<p><a href="mailto:{_attr(email)}" class="{_LINK_CLASS}">{_text(email)}</a></p>')
    if _is_nonblank(payload.get("public_contact_phone")):
        contact.append(_paragraph(payload["public_contact_phone"], _META_CLASS))
    body = [
        _paragraph(payload.get("service_summary"), _PARAGRAPH_CLASS),
        _section("Key services", _string_list(payload.get("key_services"))),
        _section("Service coverage", _paragraph(modes, _PARAGRAPH_CLASS) if modes else ""),
        _section("Contact", "".join(contact)),
    ]
    return _main("directory", header, body)


def _product_price(amount, currency):
    if not isinstance(amount, int):
        return ""
    if amount == 0:
        return "Free"
    return f"${amount:,.2f}" if currency == "USD" else f"{currency or 'KES'} {amount:,.2f}"


def render_product_prerender(payload):
    """`payload` = the product API's anonymous dump (_dump_product with
    can_view_all=False): price fields are already None when price_visible
    is False, and the nested `resource` is only {id, slug, name} — never
    a file/external URL, protected path or download token."""
    category = payload.get("category") if isinstance(payload.get("category"), dict) else {}
    eyebrow = category.get("name") or payload.get("type")
    header = [f'<p class="eyebrow">{_text(eyebrow)}</p>' if _is_nonblank(eyebrow) else "", _h1(payload.get("name"))]
    price, sale = payload.get("price"), payload.get("sale_price")
    on_sale = isinstance(sale, int) and isinstance(price, int) and sale < price
    shown = _product_price(sale if on_sale else price, payload.get("currency"))
    if shown:
        was = f' <s>{_text(_product_price(price, payload.get("currency")))}</s>' if on_sale else ""
        header.append(f'<p class="{_DECK_CLASS}">{_text(shown)}{was}</p>')
    available = bool(payload.get("is_available"))
    status_label = "Available" if available else ("No longer available" if payload.get("status") == "archived" else "Currently unavailable")
    header.append(f'<p class="{_META_CLASS}">{status_label}</p>')
    body = [_paragraph(payload.get("short_description"), _PARAGRAPH_CLASS), render_content_blocks(payload.get("description") or [])]
    if available and _http_url(payload.get("purchase_url")):
        body.append(_external_link(payload["purchase_url"], "Get it free" if payload.get("price") == 0 else "Buy now"))
    return _main("product", header, body)


def _render_newsletter_block(block, published_article_slugs, list_start=None):
    """The email-safe block types the archive page also renders
    (ArticleContent's articleCard/button/footerNote) — static display
    only: no merge fields, no unsubscribe placeholders, http(s) links
    only, and an article card links only to a still-published article."""
    from app.services.content_blocks import _clean_inline_html

    kind = block.get("type")
    if kind == "articleCard":
        if not _is_nonblank(block.get("title")):
            return ""
        title = _text(block["title"])
        slug = block.get("articleSlug")
        title_html = f'<a href="/{_attr(slug)}" class="{_LINK_CLASS}">{title}</a>' if slug in published_article_slugs else title
        excerpt = _paragraph(block.get("excerpt"), _META_CLASS)
        return f'<div class="my-8 border border-taupe-200 p-4"><p class="eyebrow">Read the story</p><p>{title_html}</p>{excerpt}</div>'
    if kind == "button":
        return _external_link(block.get("url"), block.get("label") or "Learn more") if _is_nonblank(block.get("label")) else ""
    if kind == "footerNote":
        text = _clean_inline_html(block.get("text")) if _is_nonblank(block.get("text")) else ""
        return f'<p class="mt-10 text-xs text-charcoal-600/70">{text}</p>' if text else ""
    return _render_block(block, list_start=list_start)


def render_newsletter_prerender(payload, published_article_slugs=frozenset()):
    """`payload` = NewsletterIssuePublicSchema().dump(issue) — subject,
    issue number, preheader, summary, content, cover, sent date only;
    never the internal title, status, audience filter, scheduling,
    provider/delivery metadata, or anything about subscribers."""
    number = payload.get("issue_number")
    header = [
        f'<p class="eyebrow">WSF Weekly #{_text(number)}</p>' if number else '<p class="eyebrow">WSF Weekly</p>',
        _h1(payload.get("subject")),
    ]
    sent = _date_html(payload.get("sent_at"))
    if sent:
        header.append(f'<p class="{_META_CLASS}">Sent {sent}</p>')
    blocks = sanitize_content_blocks(payload.get("content") or [])
    starts = resolve_list_starts(blocks)
    body = ["".join(_render_newsletter_block(b, published_article_slugs, start) for b, start in zip(blocks, starts))]
    return _main("newsletter", header, body)


# --- AI Search / GEO Phase 3B3: public hubs & listing pages ------------------
#
# Each hub = the page's own header copy (verbatim from its React page) +
# one small representative batch of public items (app/services/
# public_hubs.py — the same anonymous builders/schemas + public linked-
# entity filtering the public APIs use) as crawlable <a href> links.
# Exactly one H1 (the page title); items use H3 inside a section H2.

_HUB_ITEM_TITLE_CLASS = "font-serif text-lg font-semibold text-charcoal"
_HUB_LIST_CLASS = "mt-4 space-y-5"


def _hub_link(path, label):
    return f'<a href="{_attr(path)}" class="{_LINK_CLASS}">{_text(label)}</a>'


def _hub_item(path, title, meta_parts=(), summary=None):
    meta = " · ".join(p for p in meta_parts if p)
    return (
        f'<li><article><h3 class="{_HUB_ITEM_TITLE_CLASS}">{_hub_link(path, title)}</h3>'
        + (f'<p class="{_META_CLASS}">{meta}</p>' if meta else "")
        + (_paragraph(summary, _META_CLASS) if _is_nonblank(summary) else "")
        + "</article></li>"
    )


def _org_name(payload, *fallback_keys):
    org = payload.get("organization") if isinstance(payload.get("organization"), dict) else None
    if org and _is_nonblank(org.get("name")):
        return _text(org["name"])
    for key in fallback_keys:
        if _is_nonblank(payload.get(key)):
            return _text(payload[key])
    return ""


def _job_card(p):
    return _hub_item(f"/jobs/{p['slug']}", p.get("title"), (
        _text(p.get("company_name")), _text(p.get("location") or p.get("work_mode")),
        f"Apply by {_date_html(p['deadline'])}" if _is_nonblank(p.get("deadline")) else "",
    ), p.get("short_description"))


def _opportunity_card(p):
    return _hub_item(f"/opportunities/{p['slug']}", p.get("title"), (
        _org_name(p, "organization_name"), _text(p.get("type")),
        f"Deadline {_date_html(p['deadline'])}" if _is_nonblank(p.get("deadline")) else "",
    ), p.get("short_description"))


def _event_card(p):
    where = p.get("location") or p.get("city") or ("Online" if p.get("format") == "virtual" else None)
    return _hub_item(f"/events/{p['slug']}", p.get("title"), (
        _date_html(p.get("date")), _org_name(p, "organizer_name"), _text(where),
    ), p.get("short_description"))


def _resource_price_text(p):
    """A premium Resource's price from the authoritative pricing payload
    (`prices` + `defaultCurrency`, built by pricing.public_pricing_payload),
    exactly as ResourceCard.jsx/ResourceDetailPage.jsx show it — never the
    deprecated whole-unit price/currency keys."""
    if p.get("accessType") != "premium":
        return ""
    from app.services.pricing import display_price_text

    return _text(display_price_text(p))


def _resource_card(p):
    price = _resource_price_text(p)
    return _hub_item(f"/resources/{p['slug']}", p.get("name"), (
        _text(p.get("type")), _text(_RESOURCE_ACCESS_LABELS.get(p.get("accessType"), "")), price,
    ), p.get("shortDescription"))


def _learning_card(p):
    duration = f"{p['duration_value']} {p.get('duration_unit') or ''}".strip() if p.get("duration_value") else ""
    return _hub_item(f"/learning/{p['slug']}", p.get("title"), (
        _text(_humanize(p.get("program_type"))), _text(_humanize(p.get("difficulty_level"))),
        _text(duration), _text(_humanize(p.get("delivery_mode"))),
    ), p.get("short_description"))


def _person_card(p):
    return _hub_item(f"/people/{p['slug']}", p.get("name"), (_text(p.get("title")), _org_name(p), _text(p.get("location"))), p.get("short_bio"))


def _organization_card(p):
    return _hub_item(f"/organizations/{p['slug']}", p.get("name"), (
        _text(_humanize(p.get("org_type"))), _text(p.get("industry")), _text(p.get("location")),
    ), p.get("short_description"))


def _author_card(p):
    return _hub_item(f"/authors/{p['slug']}", p.get("name"), (_text(p.get("role")),), p.get("short_bio"))


def _topic_card(p):
    return _hub_item(f"/topics/{p['slug']}", p.get("name"), (), p.get("description"))


def _series_card(p):
    return _hub_item(f"/series/{p['slug']}", p.get("name"), (_text(p.get("subtitle")),), p.get("description"))


def _directory_card(p):
    org = p.get("organization") if isinstance(p.get("organization"), dict) else {}
    if not _is_nonblank(org.get("slug")):
        return ""
    categories = ", ".join(_text(c.get("name")) for c in (p.get("categories") or []) if isinstance(c, dict) and _is_nonblank(c.get("name")))
    return _hub_item(f"/directory/{org['slug']}", org.get("name"), (
        _text(_DIRECTORY_LISTING_TYPE_LABELS.get(p.get("listing_type"), "")),
        _text(_DIRECTORY_OWNERSHIP_LABELS.get(p.get("ownership_classification"), "")),
        _text(org.get("location")), categories,
    ), p.get("service_summary"))


def _product_card(p):
    category = p.get("category") if isinstance(p.get("category"), dict) else {}
    on_sale = isinstance(p.get("sale_price"), int) and isinstance(p.get("price"), int) and p["sale_price"] < p["price"]
    price = _product_price(p.get("sale_price") if on_sale else p.get("price"), p.get("currency"))
    availability = "Available" if p.get("is_available") else "Currently unavailable"
    return _hub_item(f"/shop/{p['slug']}", p.get("name"), (_text(category.get("name") or p.get("type")), _text(price), availability), p.get("short_description"))


def _newsletter_card(p):
    number = f"WSF Weekly #{_text(p['issue_number'])}" if p.get("issue_number") else ""
    sent = f"Sent {_date_html(p['sent_at'])}" if _is_nonblank(p.get("sent_at")) else ""
    return _hub_item(f"/newsletter/{p['slug']}", p.get("subject"), (number, sent), p.get("preheader") or p.get("summary"))


def _article_card(p):
    author = p.get("author") if isinstance(p.get("author"), dict) else {}
    return _hub_item(f"/{p['slug']}", p.get("title"), (_text(author.get("name")), _date_html(p.get("publish_date"))), p.get("excerpt"))


def _career_hub_card(c):
    """A normalized WSF Career Hub card (app/services/career_hub.py)."""
    price = ""
    pricing = c.get("pricing") or {}
    default = next((p for p in pricing.get("prices") or [] if p.get("currency") == pricing.get("defaultCurrency")), None)
    if default and _is_nonblank(default.get("formatted")):
        price = _text(f"{default['formatted']} one-time")
    circle = (c.get("circle") or {}).get("label")
    return _hub_item(c["url"], c.get("title"), (
        _text((c.get("category") or {}).get("name") or ""), _text((c.get("format") or {}).get("label") or ""),
        _text((c.get("estimatedTime") or {}).get("label") or ""), _text((c.get("access") or {}).get("label") or ""),
        price, _text(circle or ""),
    ), c.get("summary"))


HUB_CARD_RENDERERS = {
    "jobs": _job_card, "opportunities": _opportunity_card, "events": _event_card, "resources": _resource_card,
    "learning": _learning_card, "people": _person_card, "organizations": _organization_card, "authors": _author_card,
    "topics": _topic_card, "series": _series_card, "directory": _directory_card, "shop": _product_card,
    "newsletter": _newsletter_card,
    "career_hub": _career_hub_card,
}


def _item_list(cards):
    cards = [c for c in cards if c]
    return f'<ul class="{_HUB_LIST_CLASS}">{"".join(cards)}</ul>' if cards else ""


# frontend/src/constants/catalogueEmptyLinks.js, verbatim: related sections
# an EMPTY catalogue points to (SEO corrections, Dec 2026). Real routes only.
CATALOGUE_EMPTY_LINKS = {
    "events": (("/learning", "WSF Learning courses"), ("/career-hub", "Career Hub"), ("/newsletter", "WSF Weekly newsletter")),
    "opportunities": (("/jobs", "Jobs"), ("/resources", "Resource Library"), ("/newsletter", "WSF Weekly newsletter")),
    "shop": (("/resources", "Resource Library"), ("/learning", "WSF Learning courses"), ("/career-hub", "Career Hub")),
    "directory": (("/directory/submit", "Submit your business"), ("/organizations", "Organizations"), ("/people", "People Directory")),
    "organizations": (("/directory", "Business & Professional Directory"), ("/people", "People Directory"), ("/jobs", "Jobs")),
}


def _empty_links(kind):
    links = CATALOGUE_EMPTY_LINKS.get(kind)
    if not links:
        return ""
    rows = "".join(f'<li><a href="{_attr(to)}" class="{_LINK_CLASS}">{_text(label)}</a></li>' for to, label in links)
    return (f'<nav aria-label="Related sections" class="mt-5 text-sm text-charcoal-600"><p>Meanwhile, explore:</p>'
            f'<ul class="mt-2 flex flex-wrap gap-x-5 gap-y-1">{rows}</ul></nav>')


def render_hub_prerender(marker, eyebrow, title, description, list_heading, kind, items, empty_text, extra_sections=()):
    """A hub/listing page: its own header copy, then one representative
    batch of public items (or a plain empty-state sentence plus related
    sections — never a fake item)."""
    header = [f'<p class="eyebrow">{_text(eyebrow)}</p>' if _is_nonblank(eyebrow) else "", _h1(title), _paragraph(description)]
    body = list(extra_sections)
    if kind is not None:
        render = HUB_CARD_RENDERERS[kind]
        cards = _item_list(render(item) for item in items if isinstance(item, dict) and (_is_nonblank(item.get("slug")) or kind == "directory"))
        body.append(_section(list_heading, cards or (_paragraph(empty_text, _META_CLASS) + _empty_links(kind))))
    return _main(marker, header, body)


# Internal areas that are private, transactional or non-indexable: a
# homepage CTA into one is never emitted as a crawlable prerender link
# (CMS validation still lets editors configure them for the React page).
_PRIVATE_CTA_PREFIXES = (
    "/admin", "/account", "/api", "/media", "/assets", "/login", "/register",
    "/forgot-password", "/reset-password", "/change-password",
    "/newsletter/unsubscribe", "/resources/checkout", "/circle/checkout", "/search",
)


def _is_private_cta_path(url):
    # React Router matches case-insensitively, so compare lowercased.
    path = url.split("#", 1)[0].split("?", 1)[0].lower().rstrip("/") or "/"
    return any(path == prefix or path.startswith(prefix + "/") for prefix in _PRIVATE_CTA_PREFIXES)


def _safe_cta_href(url):
    """Homepage CTA targets were validated on save as an internal "/..."
    path or http(s) — re-checked here; private areas never linked."""
    if not isinstance(url, str):
        return None
    if url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return None if _is_private_cta_path(url) else url
    return _http_url(url)
