"""legal-pages-audit: read-only report of legal Pages and technologies."""
import re
from pathlib import Path


def _seed(app, **overrides):
    from app.extensions import db
    from app.services.pages import seed_system_pages

    with app.app_context():
        seed_system_pages()
        from app.models.page import Page

        for key, fields in overrides.items():
            page = Page.query.filter_by(key=key).first()
            for k, v in fields.items():
                setattr(page, k, v)
        db.session.commit()


def _snapshot(app):
    from app.models.page import Page

    with app.app_context():
        return [(p.key, p.status, p.title, p.effective_date, p.last_reviewed_at, p.updated_at) for p in Page.query.order_by(Page.key)]


def test_audit_reports_pages_and_does_not_mutate(app):
    from datetime import date

    _seed(app, terms={"status": "draft"}, privacy={"effective_date": date(2026, 11, 1)})
    before = _snapshot(app)
    out = app.test_cli_runner().invoke(args=["legal-pages-audit"])
    assert out.exit_code == 0
    text = out.output
    assert '[privacy] "Privacy Policy" status=published public=yes effective=2026-11-01' in text
    assert 'HIGHLIGHT: The "terms" page is draft' in text
    assert '"cookies": never marked as reviewed.' in text
    assert "Configured but NOT active" in text and "Meta Pixel" in text
    assert _snapshot(app) == before  # read-only


def test_missing_page_highlighted(app):
    out = app.test_cli_runner().invoke(args=["legal-pages-audit"])
    assert "[editorial-policy] MISSING" in out.output and 'HIGHLIGHT: The "privacy" page does not exist' in out.output


def _frontend_storage_keys(src):
    keys = set()
    for path in src.rglob("*.js*"):
        if ".test." in path.name:
            continue
        text = path.read_text()
        keys |= set(re.findall(r"""(?:KEY|_KEY)\s*=\s*['"](wsf[\w-]*)['"]""", text))
        keys |= {m.split(":")[0] for m in re.findall(r"`(wsf-[\w-]+):", text)}
    return keys


def _keys_missing_from_inventory(keys):
    from app.services.legal_audit import TECHNOLOGY_INVENTORY

    # A key may be named in an entry's name or, when one key has several
    # storage modes, in each mode's storage field ("sessionStorage (key)").
    listed = " ".join(f"{t['name']} {t['storage']}" for t in TECHNOLOGY_INVENTORY)
    return sorted(k for k in keys if k not in listed)


def test_every_frontend_storage_key_is_in_the_inventory():
    keys = _frontend_storage_keys(Path(__file__).resolve().parents[2] / "frontend" / "src")
    assert keys, "no storage keys found"
    assert _keys_missing_from_inventory(keys) == []


def test_video_players_are_preferences_and_ad_trackers_inactive():
    from app.services.legal_audit import INACTIVE_INTEGRATIONS, TECHNOLOGY_INVENTORY

    video = next(t for t in TECHNOLOGY_INVENTORY if t["name"].startswith("Embedded video players"))
    assert video["category"] == "preferences" and video["consentRequired"] is True
    # Every Marketing technology requires consent and is inactive until it is
    # switched on: third-party trackers by their Studio ID, the first-party
    # affiliate referral (Batch D6a) by the affiliateProgram commerce flag.
    marketing = [t for t in TECHNOLOGY_INVENTORY if t["category"] == "marketing"]
    # AdSense (Phase 5 inventory) is Marketing: requested only after a positive consent answer.
    assert {t["configKey"] for t in marketing if "configKey" in t} == {"linkedinPartnerId", "metaPixelId", "adsense"}
    assert [t["activationFlag"] for t in marketing if "configKey" not in t] == ["affiliateProgram"]
    assert all(t["consentRequired"] for t in marketing)
    assert INACTIVE_INTEGRATIONS == ("Google Search Console",)
    ga = next(t for t in TECHNOLOGY_INVENTORY if t["name"].startswith("Google Analytics 4"))
    assert ga["category"] == "analytics" and ga["consentRequired"] is True and ga["configKey"] == "ga4MeasurementId"


def test_newsletter_popup_is_listed_in_both_storage_modes():
    from app.services.legal_audit import TECHNOLOGY_INVENTORY

    modes = [t for t in TECHNOLOGY_INVENTORY if "(wsf_newsletter_popup)" in t["storage"]]
    by_storage = {t["storage"].split(" ")[0]: t for t in modes}
    assert set(by_storage) == {"sessionStorage", "localStorage"} and len(modes) == 2
    session, local = by_storage["sessionStorage"], by_storage["localStorage"]
    assert (session["category"], session["consentRequired"]) == ("essential", False)
    assert "does not persist across visits" in session["purpose"]
    assert (local["category"], local["consentRequired"]) == ("preferences", True)
    assert "default 14 days" in local["duration"] and "default 365 days" in local["duration"]
    assert "Effective:" in local["duration"] and "Physical:" in local["duration"]


def test_unknown_frontend_storage_keys_are_still_caught(tmp_path):
    """Matching names OR storage fields must not let an unlisted key through."""
    (tmp_path / "thing.js").write_text("export const THING_KEY = 'wsf_unlisted_thing'\n")
    keys = _frontend_storage_keys(tmp_path)
    assert keys == {"wsf_unlisted_thing"}
    assert _keys_missing_from_inventory(keys) == ["wsf_unlisted_thing"]


def test_implementation_facts_cover_the_newsletter(app):
    from app.services.legal_audit import implementation_facts

    with app.app_context():
        lines = [line for section, line in implementation_facts() if section == "Newsletter"]
    text = " ".join(lines)
    assert "double opt-in" in text and "only confirmed subscribers are exported" in text
    assert "provider-neutral" in text and "legacy_unconfirmed=" in text
    assert "@" not in text  # counts only, never addresses


def test_implementation_facts_flag_a_missing_footer_address(app):
    from app.extensions import db
    from app.services.legal_audit import implementation_facts
    from app.services.site_settings import save_site_identity

    with app.app_context():
        email_lines = [line for section, line in implementation_facts() if section == "Email"]
        assert any(line.startswith("WARNING: email footer postal address is NOT SET") for line in email_lines)
        save_site_identity({"site_name": "Women Shaping Futures", "postal_address": "Illustrative Street 1"})
        db.session.commit()
        email_lines = [line for section, line in implementation_facts() if section == "Email"]
        assert "Email footer postal address: set in Studio." in email_lines


def test_implementation_facts_cover_account_export_and_deletion(app):
    from app.services.legal_audit import implementation_facts

    with app.app_context():
        text = " ".join(line for section, line in implementation_facts() if section == "Account")
    # retain=6: Batch D6a added affiliates.user_id (kept, detached, for commission history).
    assert "14-day grace period" in text and "JSON data export" in text and "retain=6" in text


def test_implementation_facts_cover_retention(app):
    from app.services.legal_audit import implementation_facts

    with app.app_context():
        text = " ".join(line for section, line in implementation_facts() if section == "Retention")
    assert "Analytics events: 14 months" in text and "Payment records: 6 years" in text
    assert "Unverified new accounts: deleted 30 days after registration" in text
    assert "never to accounts that predate it" in text


def test_implementation_facts_list_collection_notices(app):
    from app.services.legal_audit import implementation_facts

    with app.app_context():
        text = " ".join(line for section, line in implementation_facts() if section == "Notices")
    for form in ("signup", "story submission", "event registration", "learning enrolment", "comments", "contact"):
        assert form in text


# --- Hardening Batch C1: technology inventory for the Learning features -------------------------


def test_every_technology_says_when_it_starts_and_how_it_stops():
    from app.services.legal_audit import TECHNOLOGY_INVENTORY

    for tech in TECHNOLOGY_INVENTORY:
        assert tech.get("activation") and tech.get("withdrawal"), tech["name"]
        assert tech["location"] in {"server", "browser (first party)", "browser (third party)"}, tech["name"]
        assert tech["category"] in {"essential", "preferences", "analytics", "marketing"}
        # Optional categories always need consent; essential never claims to.
        assert tech["consentRequired"] is (tech["category"] != "essential"), tech["name"]


def test_audio_players_and_protected_learning_links_are_listed():
    from app.services.legal_audit import TECHNOLOGY_INVENTORY

    audio = next(t for t in TECHNOLOGY_INVENTORY if t["name"].startswith("Embedded audio players"))
    assert (audio["category"], audio["consentRequired"], audio["location"]) == ("preferences", True, "browser (third party)")
    assert all(p in audio["name"] for p in ("Spotify", "SoundCloud", "Apple Podcasts"))
    links = next(t for t in TECHNOLOGY_INVENTORY if t["name"].startswith("Protected learning files"))
    assert links["category"] == "essential" and "no cookie or web storage" in links["storage"]


def test_embed_providers_match_the_csp_and_the_embed_builders(app):
    from app.services.audio_embed import AUDIO_PLAYERS
    from app.services.legal_audit import EMBED_PROVIDERS
    from app.services.security_headers import VIDEO_PLAYERS

    assert set(EMBED_PROVIDERS["video"].values()) == set(VIDEO_PLAYERS)
    assert set(EMBED_PROVIDERS["audio"].values()) == set(AUDIO_PLAYERS)
    from app.services.audio_embed import audio_embed_url
    from app.services.video_embed import video_embed_url

    with app.app_context():
        built = {
            video_embed_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
            video_embed_url("https://vimeo.com/76979871"),
            audio_embed_url("https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"),
        }
    origins = {u.split("/", 3)[0] + "//" + u.split("/", 3)[2] for u in built if u}
    allowed = set(EMBED_PROVIDERS["video"].values()) | set(EMBED_PROVIDERS["audio"].values())
    assert origins and origins <= allowed


def test_server_side_records_cover_learning_and_are_not_cookies():
    from app.extensions import db
    from app.services.legal_audit import SERVER_SIDE_RECORDS, TECHNOLOGY_INVENTORY

    required = {"name", "model", "purpose", "activation", "retention", "withdrawal", "deletion", "provider", "privacy"}
    for rec in SERVER_SIDE_RECORDS:
        assert required <= set(rec), rec["name"]
        assert "cookie" not in rec["model"].lower() or "consent_records" in rec["model"]
        table = rec["model"].split(" ")[0].split(".")[0].rstrip(";")
        assert table in db.metadata.tables, table
    names = " ".join(r["model"] for r in SERVER_SIDE_RECORDS)
    for table in ("learning_enrollments", "learning_lesson_progress", "learning_media_positions",
                  "learning_assessment_sessions", "learning_assessment_attempts", "learning_assignment_submissions",
                  "learning_certificates", "learning_materials", "learning_material_tokens", "resource_purchases",
                  "purchase_access_tokens", "privacy_requests", "newsletter_subscribers", "consent_records"):
        assert table in names, table
    # Server records are not in the browser inventory, and no period is invented for educational records.
    assert not any(t["name"].startswith("Learning enrol") for t in TECHNOLOGY_INVENTORY)
    for rec in SERVER_SIDE_RECORDS:
        if rec["model"].startswith(("learning_enrollments", "learning_assessment_attempts", "learning_assignment",
                                    "learning_certificates")):
            assert "no automatic period" in rec["retention"], rec["name"]


def test_cli_prints_learning_inventory(app):
    out = app.test_cli_runner().invoke(args=["legal-pages-audit"])
    assert out.exit_code == 0
    assert "Server-side records (database, not cookies" in out.output
    assert "Embeddable audio players" in out.output and "https://embed.podcasts.apple.com" in out.output
    assert "Audio playback positions [learning_media_positions]" in out.output
    assert "starts: Loaded with Preferences consent" in out.output
