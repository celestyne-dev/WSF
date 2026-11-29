"""Women Who Shaped History — a CMS-managed editorial section built on the
existing Articles, People, media and editorial workflow (no second article
system).

* Articles opt in with `history_section`, and carry stable identifiers for
  historical periods, editorial collections and areas of impact
  (Article.history_period_slugs / history_collection_slugs /
  impact_area_slugs). Their URLs never change.
* Section configuration lives in SiteSetting `women_history`: title,
  subtitle, description, hero image + credit/licence, featured and
  supporting stories, the managed vocabularies, SEO, display options and
  public visibility. Hidden until an editor turns it on.
* Vocabulary entries have an immutable `id` (a slug made when the entry is
  created) and an editable `label`: renaming never breaks an assignment.
  An entry still used by an article can't be deleted unless the editor
  names an entry to move those articles to (an explicit reassignment).
* Geography comes only from the article's published People profiles
  (their own country). Nothing is inferred from names or text.
* Nothing here creates content: no seeded biographies, no default
  collections. Default historical periods are a neutral starting list the
  team can edit, hide or remove.
"""
import re

from sqlalchemy import or_
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.article import Article
from app.models.cms import SiteSetting

SETTING_KEY = "women_history"
PATH = "/women-who-shaped-history"
VOCABULARIES = ("collections", "periods", "impactAreas")
ARTICLE_FIELDS = {"collections": "history_collection_slugs", "periods": "history_period_slugs",
                  "impactAreas": "impact_area_slugs"}
MAX_ENTRIES = 60
MAX_FEATURED = 1
MAX_SUPPORTING = 6
DEFAULT_PERIODS = (
    ("ancient", "Ancient history"), ("medieval", "Medieval history"), ("early-modern", "Early modern history"),
    ("19th-century", "19th century"), ("20th-century", "20th century"), ("21st-century", "21st century"),
    ("contemporary", "Contemporary changemakers"),
)
DEFAULTS = {
    "visible": False,
    "title": "Women Who Shaped History",
    "subtitle": "",
    "description": ("Discover the remarkable women whose courage, leadership and achievements changed the course of "
                    "history and created new possibilities for generations to come."),
    "heroMediaId": None, "heroAlt": "", "heroCredit": "", "heroLicense": "",
    "featuredArticleSlugs": [], "supportingArticleSlugs": [],
    "collections": [],
    "periods": [{"id": i, "label": label, "description": "", "hidden": False} for i, label in DEFAULT_PERIODS],
    "impactAreas": [],
    "seo": {"title": "", "description": ""},
    "display": {"showLatest": True, "showCollections": True, "perPage": 12},
}


class HistoryError(Exception):
    def __init__(self, message, status=422, code="validation_error", field=None):
        super().__init__(message)
        self.status, self.code, self.field = status, code, field


def _text(value, label, limit, field):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise HistoryError(f"{label} must be text.", field=field)
    value = re.sub(r"<[^>]*>", "", value).strip()
    if len(value) > limit:
        raise HistoryError(f"{label} is too long (max {limit} characters).", field=field)
    return value


def _slugify(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:60] or "item"


def get_config():
    row = db.session.get(SiteSetting, SETTING_KEY)
    stored = row.value if row and isinstance(row.value, dict) else {}
    config = {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}
    config["seo"] = {**DEFAULTS["seo"], **(stored.get("seo") or {})}
    config["display"] = {**DEFAULTS["display"], **(stored.get("display") or {})}
    return config


def is_visible():
    return bool(get_config().get("visible"))


def vocabulary_ids(config, name, include_hidden=True):
    return [e["id"] for e in config.get(name) or [] if include_hidden or not e.get("hidden")]


def _usage(name, entry_id):
    column = getattr(Article, ARTICLE_FIELDS[name])
    return Article.query.filter(column.contains([entry_id])).count()


def _normalize_vocabulary(name, entries, current, reassign):
    """Entries keep their id; new ones get a unique id from their label.
    Removing an entry that articles still use needs `reassign[id]` (another
    entry's id, or "" to remove it from those articles explicitly)."""
    label_name = {"collections": "Collection", "periods": "Period", "impactAreas": "Area of impact"}[name]
    if not isinstance(entries, list) or len(entries) > MAX_ENTRIES:
        raise HistoryError(f"{label_name}s must be a list of at most {MAX_ENTRIES}.", field=name)
    out, ids = [], set()
    for raw in entries:
        if not isinstance(raw, dict):
            raise HistoryError(f"Each {label_name.lower()} must be an object.", field=name)
        label = _text(raw.get("label"), f"{label_name} name", 80, name)
        if not label:
            raise HistoryError(f"Every {label_name.lower()} needs a name.", field=name)
        entry_id = raw.get("id") if isinstance(raw.get("id"), str) and raw.get("id") else None
        if entry_id is None:
            base, n = _slugify(label), 2
            entry_id = base
            while entry_id in ids or entry_id in {e["id"] for e in current}:
                entry_id, n = f"{base}-{n}", n + 1
        if not re.fullmatch(r"[a-z0-9-]{1,64}", entry_id):
            raise HistoryError(f"Invalid {label_name.lower()} id.", field=name)
        if entry_id in ids:
            raise HistoryError(f"{label_name} \"{label}\" is listed twice.", field=name)
        ids.add(entry_id)
        out.append({"id": entry_id, "label": label,
                    "description": _text(raw.get("description"), "Description", 400, name),
                    "hidden": raw.get("hidden") is True})
    removed = [e["id"] for e in current if e["id"] not in ids]
    moves = {}
    for entry_id in removed:
        if _usage(name, entry_id):
            target = (reassign or {}).get(entry_id)
            if target is None:
                raise HistoryError(f"{label_name} \"{entry_id}\" is still used by {_usage(name, entry_id)} article(s). "
                                   "Choose where to move them, or remove it from them explicitly.", 409,
                                   "history_entry_in_use", name)
            if target and target not in ids:
                raise HistoryError(f"Can't move articles to unknown {label_name.lower()} \"{target}\".", field=name)
            moves[entry_id] = target
    return out, moves


def _apply_moves(name, moves):
    column_name = ARTICLE_FIELDS[name]
    column = getattr(Article, column_name)
    for old, new in moves.items():
        for article in Article.query.filter(column.contains([old])).all():
            values = [v for v in getattr(article, column_name) or [] if v != old]
            if new and new not in values:
                values.append(new)
            setattr(article, column_name, values)


def _story_slugs(raw, label, limit, field):
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(s, str) and s.strip() for s in raw):
        raise HistoryError(f"{label} must be a list of article slugs.", field=field)
    slugs = list(dict.fromkeys(s.strip() for s in raw))
    if len(slugs) > limit:
        raise HistoryError(f"Pick at most {limit} {label.lower()}.", field=field)
    found = {a.slug: a for a in Article.query.filter(Article.slug.in_(slugs)).all()} if slugs else {}
    for slug in slugs:
        article = found.get(slug)
        if article is None:
            raise HistoryError(f'Article "{slug}" doesn\'t exist.', field=field)
        if not article.history_section:
            raise HistoryError(f'"{article.title}" isn\'t in Women Who Shaped History yet (tick it in the article '
                               "editor first).", field=field)
    return slugs


def save_config(data, actor=None):
    """Validate and store the section configuration. Caller commits."""
    from app.models.media import Media

    if not isinstance(data, dict):
        raise HistoryError("Invalid configuration.")
    current = get_config()
    config = dict(current)
    for key, label, limit in (("title", "Title", 120), ("subtitle", "Subtitle", 200), ("description", "Description", 1200),
                              ("heroAlt", "Hero image alt text", 300), ("heroCredit", "Hero image credit", 200),
                              ("heroLicense", "Hero image licence / permission", 300)):
        if key in data:
            config[key] = _text(data[key], label, limit, key)
    if not config["title"]:
        raise HistoryError("The section needs a title.", field="title")
    if "visible" in data:
        config["visible"] = data["visible"] is True
    if "heroMediaId" in data:
        media_id = data["heroMediaId"]
        if media_id is not None and (isinstance(media_id, bool) or not isinstance(media_id, int)
                                     or db.session.get(Media, media_id) is None):
            raise HistoryError("Choose an image from the Media Library.", field="heroMediaId")
        config["heroMediaId"] = media_id
    if config.get("heroMediaId") and not config.get("heroCredit"):
        raise HistoryError("Add a credit for the hero image (who made it, or its source).", field="heroCredit")
    moves = {}
    for name in VOCABULARIES:
        if name in data:
            config[name], moves[name] = _normalize_vocabulary(name, data[name], current[name],
                                                              (data.get("reassign") or {}).get(name))
    if "featuredArticleSlugs" in data:
        config["featuredArticleSlugs"] = _story_slugs(data["featuredArticleSlugs"], "Featured stories", MAX_FEATURED,
                                                      "featuredArticleSlugs")
    if "supportingArticleSlugs" in data:
        config["supportingArticleSlugs"] = _story_slugs(data["supportingArticleSlugs"], "Supporting stories",
                                                        MAX_SUPPORTING, "supportingArticleSlugs")
    if "seo" in data:
        seo = data["seo"] if isinstance(data["seo"], dict) else {}
        config["seo"] = {"title": _text(seo.get("title"), "SEO title", 70, "seo"),
                         "description": _text(seo.get("description"), "SEO description", 200, "seo")}
    if "display" in data:
        display = data["display"] if isinstance(data["display"], dict) else {}
        per_page = display.get("perPage", current["display"]["perPage"])
        if isinstance(per_page, bool) or not isinstance(per_page, int) or not 6 <= per_page <= 48:
            raise HistoryError("Stories per page: a whole number from 6 to 48.", field="display")
        config["display"] = {"showLatest": display.get("showLatest", True) is not False,
                             "showCollections": display.get("showCollections", True) is not False, "perPage": per_page}
    for name, name_moves in moves.items():
        _apply_moves(name, name_moves)
    row = db.session.get(SiteSetting, SETTING_KEY)
    if row is None:
        db.session.add(SiteSetting(key=SETTING_KEY, value=config))
    else:
        row.value = config
    if actor is not None:
        from app.services.audit import log_action

        log_action(actor, "history_section.update", "SiteSetting", SETTING_KEY,
                   changes={"visible": config["visible"], "moves": {k: v for k, v in moves.items() if v}})
    return config


def validate_article_metadata(data, config=None):
    """Article editor input -> cleaned values; unknown ids are field errors."""
    config = config or get_config()
    out = {}
    if "history_section" in data:
        out["history_section"] = data["history_section"] is True
    for name, field in ARTICLE_FIELDS.items():
        if field in data:
            values = data[field] or []
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise HistoryError("Must be a list.", field=field)
            values = list(dict.fromkeys(v.strip() for v in values if v.strip()))
            known = set(vocabulary_ids(config, name))
            unknown = [v for v in values if v not in known]
            if unknown:
                raise HistoryError(f'Unknown {name[:-1] if name != "impactAreas" else "area of impact"} "{unknown[0]}". '
                                   "Manage the list in Studio → Women Who Shaped History.", field=field)
            out[field] = values
    return out


# --- public ---------------------------------------------------------------------------------------


def section_articles():
    """Published articles in the section, with what cards need (no N+1)."""
    from app.models.people import Person
    from app.services.editorial_selection import public_articles

    return public_articles().options(selectinload(Article.related_people).selectinload(Person.country)) \
        .filter(Article.history_section.is_(True))


def _labels(config, name, ids):
    by_id = {e["id"]: e for e in config.get(name) or []}
    return [{"id": i, "label": by_id[i]["label"]} for i in ids or [] if i in by_id and not by_id[i].get("hidden")]


def story_cards(articles, config):
    """Article cards plus the history fields: the published women connected
    to the story (name, profile, their own country) and labels."""
    from app.services.editorial_selection import article_cards
    from app.services.public_visibility import is_public_person

    cards = article_cards(articles)
    for card, article in zip(cards, articles):
        women = []
        for person in article.related_people or []:
            if not is_public_person(person):
                continue  # never leak an unpublished profile
            country = person.country
            women.append({"name": person.name, "slug": person.slug,
                          "country": {"code": country.code, "name": country.name, "region": country.region}
                          if country is not None else None})
        card["women"] = women
        card["periods"] = _labels(config, "periods", article.history_period_slugs)
        card["collections"] = _labels(config, "collections", article.history_collection_slugs)
        card["impactAreas"] = _labels(config, "impactAreas", article.impact_area_slugs)
    return cards


def _ordered(slugs, query):
    found = {a.slug: a for a in query.filter(Article.slug.in_(slugs)).all()} if slugs else {}
    return [found[s] for s in slugs if s in found]


def public_section():
    """GET /api/v1/history, or None when the section is hidden."""
    from app.models.media import Media
    from app.schemas.media import MediaSchema

    config = get_config()
    if not config["visible"]:
        return None
    featured = _ordered(config["featuredArticleSlugs"], section_articles())
    supporting = _ordered([s for s in config["supportingArticleSlugs"] if s not in config["featuredArticleSlugs"]],
                          section_articles())
    hero = db.session.get(Media, config["heroMediaId"]) if config.get("heroMediaId") else None
    collections = []
    if config["display"]["showCollections"]:
        for entry in config["collections"]:
            if entry.get("hidden"):
                continue
            count = section_articles().filter(Article.history_collection_slugs.contains([entry["id"]])).count()
            if count:
                collections.append({"id": entry["id"], "label": entry["label"], "description": entry["description"],
                                    "count": count})
    return {
        "title": config["title"], "subtitle": config["subtitle"], "description": config["description"],
        "hero": {"media": MediaSchema().dump(hero), "alt": config["heroAlt"], "credit": config["heroCredit"],
                 "license": config["heroLicense"]} if hero is not None else None,
        "featured": story_cards(featured, config)[0] if featured else None,
        "supporting": story_cards(supporting, config),
        "collections": collections,
        "periods": [{"id": e["id"], "label": e["label"]} for e in config["periods"] if not e.get("hidden")],
        "impactAreas": [{"id": e["id"], "label": e["label"]} for e in config["impactAreas"] if not e.get("hidden")],
        "regions": _available_regions(),
        "seo": config["seo"], "display": config["display"], "path": PATH,
    }


def _available_regions():
    """Continents and countries that actually appear on published women in
    published section stories (a filter never offers an empty option)."""
    from app.models.geography import Country
    from app.models.people import Person
    from app.services.public_visibility import is_public_person

    countries = {}
    for article in section_articles().all():
        for person in article.related_people or []:
            if is_public_person(person) and person.country is not None:
                countries[person.country.code] = person.country
    by_region = {}
    for country in sorted(countries.values(), key=lambda c: c.name):
        by_region.setdefault(country.region or "Other", []).append({"code": country.code, "name": country.name})
    _ = Country, Person
    return [{"region": r, "countries": c} for r, c in sorted(by_region.items())]


def search_stories(args, config=None):
    """GET /api/v1/history/stories: filters (validated), search, pagination."""
    from app.models.geography import Country
    from app.models.people import Person

    config = config or get_config()
    query = section_articles()
    for param, name in (("collection", "collections"), ("period", "periods"), ("impact", "impactAreas")):
        value = (args.get(param) or "").strip()
        if value:
            if value not in vocabulary_ids(config, name, include_hidden=False):
                raise HistoryError(f'Unknown {param} "{value}".', field=param)
            query = query.filter(getattr(Article, ARTICLE_FIELDS[name]).contains([value]))
    country = (args.get("country") or "").strip().upper()
    continent = (args.get("continent") or "").strip()
    published_person = Person.status == "published"
    if country:
        if db.session.get(Country, country) is None:
            raise HistoryError(f'Unknown country "{country}".', field="country")
        query = query.filter(Article.related_people.any(db.and_(Person.country_code == country, published_person)))
    if continent:
        if not Country.query.filter_by(region=continent).first():
            raise HistoryError(f'Unknown region "{continent}".', field="continent")
        query = query.filter(Article.related_people.any(db.and_(Person.country.has(Country.region == continent),
                                                                 published_person)))
    q = (args.get("q") or "").strip()
    if q:
        if len(q) > 100:
            raise HistoryError("Search is too long.", field="q")
        like = f"%{q.replace('%', '').replace('_', '')}%"
        query = query.filter(or_(Article.title.ilike(like), Article.excerpt.ilike(like),
                                 Article.related_people.any(db.and_(Person.name.ilike(like), published_person))))
    try:
        page = max(1, int(args.get("page") or 1))
    except ValueError:
        raise HistoryError("page must be a number.", field="page")
    per_page = config["display"]["perPage"]
    total = query.count()
    rows = (query.order_by(Article.publish_date.desc().nullslast(), Article.id.desc())
            .offset((page - 1) * per_page).limit(per_page).all())
    return {"items": story_cards(rows, config),
            "meta": {"page": page, "per_page": per_page, "total": total, "total_pages": max(1, -(-total // per_page))}}


def homepage_query():
    return section_articles().order_by(Article.featured.desc(), Article.publish_date.desc().nullslast(),
                                       Article.id.desc())
