"""Learning expansion Phase 5: safe external audio references.

Like video (app/services/video_embed.py): WSF stores only a public https
link, never iframe HTML, and never downloads or rehosts third-party audio.
An embed URL is built here from a character-checked id, on the provider's
own player host, for three allowlisted podcast/audio players:

    Spotify          open.spotify.com/{episode|show|track}/{id}
                     -> https://open.spotify.com/embed/{kind}/{id}
    SoundCloud       soundcloud.com/{user}/{track}[/...]
                     -> https://w.soundcloud.com/player/?url=<that link>
    Apple Podcasts   podcasts.apple.com/{cc}/podcast/{slug}/id{digits}[?i={digits}]
                     -> https://embed.podcasts.apple.com/{same path}[?i=...]

Any other https link is kept as an outbound "Listen on <host>" link only.
Embeds load through the same consent gate as video (no autoplay), and only
these player hosts are in the CSP frame-src.
"""
import re
from urllib.parse import parse_qs, quote, urlparse

AUDIO_PROVIDERS = ("spotify", "soundcloud", "apple_podcasts", "link")
AUDIO_PROVIDER_LABELS = {"spotify": "Spotify", "soundcloud": "SoundCloud", "apple_podcasts": "Apple Podcasts", "link": None}
AUDIO_PLAYERS = ("https://open.spotify.com", "https://w.soundcloud.com", "https://embed.podcasts.apple.com")

_SPOTIFY_ID = re.compile(r"^[A-Za-z0-9]{10,40}$")
_SLUG = re.compile(r"^[A-Za-z0-9_-]{1,120}$")
_DIGITS = re.compile(r"^\d{3,20}$")
_CC = re.compile(r"^[a-z]{2}$")


def is_safe_audio_url(url):
    if not url or not isinstance(url, str) or len(url) > 500:
        return False
    value = url.strip()
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and not any(c.isspace() or ord(c) < 32 for c in value)


def _host(parsed):
    host = (parsed.hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def detect_audio_provider(url):
    if not is_safe_audio_url(url):
        return None
    host = _host(urlparse(url.strip()))
    if host == "open.spotify.com":
        return "spotify"
    if host in ("soundcloud.com", "m.soundcloud.com"):
        return "soundcloud"
    if host == "podcasts.apple.com":
        return "apple_podcasts"
    return "link"


def audio_embed_url(url):
    """An embeddable https URL on the provider's own player host, or None
    (link out only)."""
    provider = detect_audio_provider(url)
    if provider in (None, "link"):
        return None
    parsed = urlparse(url.strip())
    parts = [p for p in parsed.path.split("/") if p]
    if provider == "spotify":
        if parts and parts[0].startswith("intl-"):
            parts = parts[1:]
        if len(parts) >= 2 and parts[0] in ("episode", "show", "track") and _SPOTIFY_ID.match(parts[1]):
            return f"https://open.spotify.com/embed/{parts[0]}/{parts[1]}"
        return None
    if provider == "soundcloud":
        if len(parts) >= 2 and all(_SLUG.match(p) for p in parts[:3]):
            track = "https://soundcloud.com/" + "/".join(parts[:3])
            return f"https://w.soundcloud.com/player/?url={quote(track, safe='')}&auto_play=false&visual=false"
        return None
    if provider == "apple_podcasts":
        if len(parts) == 4 and _CC.match(parts[0]) and parts[1] == "podcast" and _SLUG.match(parts[2]) \
                and parts[3].startswith("id") and _DIGITS.match(parts[3][2:]):
            episode = (parse_qs(parsed.query).get("i") or [None])[0]
            query = f"?i={episode}" if episode and _DIGITS.match(episode) else ""
            return f"https://embed.podcasts.apple.com/{'/'.join(parts)}{query}"
        return None
    return None
