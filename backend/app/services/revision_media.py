"""Platform hardening Batch B: which images an old revision used that have
since been deleted, so a restore leaves them empty (and says so) instead of
saving a reference to a missing file. Shared by page and article revisions."""


def missing_media(hero_media_id, seo, content):
    from app.models.media import Media

    wanted = {}
    if hero_media_id:
        wanted["hero"] = hero_media_id
    seo = seo if isinstance(seo, dict) else {}
    if seo.get("ogImageMediaId"):
        wanted["ogImage"] = seo["ogImageMediaId"]
    blocks = []
    for index, block in enumerate(content or []):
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
