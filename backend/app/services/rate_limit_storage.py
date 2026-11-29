"""Shared rate-limit storage: Redis, with a database fallback. Never memory.

Flask-Limiter is configured with RATELIMIT_STORAGE_URI = "wsf-ratelimit://"
(config.py), which selects FallbackStorage below:

* Redis (REDIS_URL) is the normal store: one counter per limit and client,
  shared by every Gunicorn worker.
* If Redis can't be reached (at start-up or on any call), counters move to
  PostgreSQL (rate_limit_counters, app/models/rate_limit.py) and a WARNING
  is logged ("RATE LIMITING IS USING THE DATABASE FALLBACK"), repeated at
  most once a minute while it lasts. Redis is probed again every 30 seconds
  and used as soon as it answers (logged too).
* Continuity: counters a worker kept in the database while Redis was down
  are moved into Redis once it is back. The claim (DELETE ... RETURNING) is
  committed only after Redis accepted the count, so exactly one worker
  claims each counter. At the failure boundaries the error is always on the
  strict side: if Redis fails or the process dies mid-hand-over the row is
  rolled back and kept; if Redis applied the increment but the reply was
  lost (timeout) the count can be applied twice. Counts are never lost by
  the hand-over itself.
  Recovery needs two healthy probes in a row, so a flapping Redis can't make
  windows restart repeatedly. Counts that only existed in Redis can't be read
  while Redis is unreachable; that one restart per real outage is the
  residual gap, and it never means "unlimited".
* Per-process memory is never used: in-memory fallback is disabled in
  config and nothing here keeps counters in memory. If the database also
  fails, the error propagates (the request fails) rather than letting
  requests through unlimited.

Without REDIS_URL (development and tests) the database store is used and a
warning says so once. Production refuses to start without REDIS_URL
(config.require_production_settings).

rate_limit_status() reports the current store for `flask production-check`.
"""
import logging
import time
from contextlib import contextmanager
from limits.storage import Storage, storage_from_string
from sqlalchemy import text

from app.services.rate_limits import is_authoritative_key

logger = logging.getLogger("app")

_CURRENT = None  # the live FallbackStorage, for status reporting
PROBE_SECONDS = 30
WARN_EVERY_SECONDS = 60
CLEANUP_EVERY = 200
DRAIN_CHECK_SECONDS = 5  # how often a Redis-mode worker looks for database counters to carry over
RECOVERY_PROBES = 2      # consecutive healthy probes before leaving the database store


class DatabaseCounters:
    """Fixed-window counters in PostgreSQL, on their own connection (never
    the request's session/transaction)."""

    def __init__(self):
        self._calls = 0

    @staticmethod
    def _engine():
        from app.extensions import db

        return db.engine

    def incr(self, key, expiry, amount=1):
        self._calls += 1
        with self._engine().begin() as conn:
            count = conn.execute(text(
                "INSERT INTO rate_limit_counters (key, count, expires_at) "
                "VALUES (:key, :amount, now() + make_interval(secs => :expiry)) "
                "ON CONFLICT (key) DO UPDATE SET "
                "count = CASE WHEN rate_limit_counters.expires_at <= now() THEN :amount "
                "ELSE rate_limit_counters.count + :amount END, "
                "expires_at = CASE WHEN rate_limit_counters.expires_at <= now() "
                "THEN now() + make_interval(secs => :expiry) ELSE rate_limit_counters.expires_at END "
                "RETURNING count"), {"key": key, "amount": amount, "expiry": expiry}).scalar_one()
            if self._calls % CLEANUP_EVERY == 0:
                conn.execute(text("DELETE FROM rate_limit_counters WHERE expires_at <= now()"))
        return count

    def get(self, key):
        with self._engine().connect() as conn:
            value = conn.execute(text(
                "SELECT count FROM rate_limit_counters WHERE key = :key AND expires_at > now()"),
                {"key": key}).scalar()
        return int(value or 0)

    def get_expiry(self, key):
        with self._engine().connect() as conn:
            value = conn.execute(text(
                "SELECT expires_at FROM rate_limit_counters WHERE key = :key AND expires_at > now()"),
                {"key": key}).scalar()
        return value.timestamp() if value else time.time()

    def check(self):
        with self._engine().connect() as conn:
            return conn.execute(text("SELECT 1")).scalar() == 1

    def reset(self):
        with self._engine().begin() as conn:
            return conn.execute(text("DELETE FROM rate_limit_counters")).rowcount

    def clear(self, key):
        with self._engine().begin() as conn:
            conn.execute(text("DELETE FROM rate_limit_counters WHERE key = :key"), {"key": key})

    def has_live_counters(self):
        with self._engine().connect() as conn:
            return bool(conn.execute(text(
                "SELECT EXISTS (SELECT 1 FROM rate_limit_counters WHERE expires_at > now())")).scalar())

    @contextmanager
    def claim(self, key):
        """Claim this key's live count (count, seconds left), or None, inside
        one transaction that commits only when the with-block succeeds. The
        row stays locked by the DELETE until then, so exactly one worker
        claims it (others wait, then see it gone). If the block raises, or
        the process dies before the commit, the row comes back intact:
        a failed hand-over can at worst count twice, never lose counts."""
        with self._engine().begin() as conn:
            row = conn.execute(text(
                "DELETE FROM rate_limit_counters WHERE key = :key AND expires_at > now() "
                "RETURNING count, GREATEST(1, CEIL(EXTRACT(EPOCH FROM (expires_at - now())))::int)"),
                {"key": key}).first()
            yield (int(row[0]), int(row[1])) if row else None

    def take(self, key):
        """Atomically remove and return this key's live count, or None."""
        with self.claim(key) as taken:
            return taken


class FallbackStorage(Storage):
    STORAGE_SCHEME = ["wsf-ratelimit"]

    def __init__(self, uri=None, wrap_exceptions=False, redis_url=None, **options):
        global _CURRENT
        super().__init__(uri, wrap_exceptions=wrap_exceptions, **options)
        self.redis_url = redis_url or None
        self.redis = storage_from_string(self.redis_url, socket_timeout=1, socket_connect_timeout=1) if self.redis_url else None
        self.database = DatabaseCounters()
        self._next_probe = 0.0
        self._last_warning = 0.0
        self._healthy_probes = 0
        self._next_drain_check = 0.0
        self._drain_pending = False
        if self.redis is None:
            self.mode = "database"
            logger.warning("REDIS_URL is not set: rate limiting uses the database store (development/testing only).")
        elif self._redis_alive():
            self.mode = "redis"
        else:
            self._fall_back("Redis did not answer at start-up")
        _CURRENT = self

    # --- backend selection -------------------------------------------------------------
    def _redis_alive(self):
        try:
            return bool(self.redis.check())
        except Exception:
            return False

    def _fall_back(self, reason):
        self.mode = "database"
        self._healthy_probes = 0
        self._next_probe = time.monotonic() + PROBE_SECONDS
        now = time.monotonic()
        if now - self._last_warning >= WARN_EVERY_SECONDS or self._last_warning == 0.0:
            self._last_warning = now
            logger.warning("RATE LIMITING IS USING THE DATABASE FALLBACK: %s (%s). Redis is retried every %ss.",
                           reason, self.redis_url_safe(), PROBE_SECONDS)

    def _maybe_recover(self):
        if self.redis is not None and self.mode == "database" and time.monotonic() >= self._next_probe:
            if self._redis_alive():
                self._healthy_probes += 1
                if self._healthy_probes >= RECOVERY_PROBES:
                    self.mode = "redis"
                    self._drain_pending = True
                    self._next_drain_check = 0.0
                    logger.warning("Rate limiting is back on Redis (%s); database counters carry over.",
                                   self.redis_url_safe())
                else:
                    self._next_probe = time.monotonic() + min(PROBE_SECONDS, 5)
            else:
                self._healthy_probes = 0
                self._next_probe = time.monotonic() + PROBE_SECONDS

    def _carry_over(self, key, expiry):
        """Redis mode: fold any count this key still has in the database
        (kept by this or another worker during an outage) into Redis, so a
        backend switch never restarts a window. Cheap: the database is only
        queried while counters exist there (checked every few seconds)."""
        now = time.monotonic()
        if not self._drain_pending and now >= self._next_drain_check:
            self._next_drain_check = now + DRAIN_CHECK_SECONDS
            self._drain_pending = self.database.has_live_counters()
        if not self._drain_pending:
            return 0
        with self.database.claim(key) as taken:
            if taken is None:
                if not self.database.has_live_counters():
                    self._drain_pending = False
                return 0
            count, seconds_left = taken
            # A Redis error propagates out of the with-block: the claim rolls
            # back and the count stays in the database for the next attempt.
            self.redis.incr(key, seconds_left if expiry is None else max(1, min(int(expiry), seconds_left)),
                            amount=count)
        return count

    def _call(self, name, *args, **kwargs):
        if args and is_authoritative_key(args[0]):
            # Security-critical auth limits (rate_limits.AUTHORITATIVE_LIMITS)
            # are counted only in PostgreSQL, so a Redis outage, restart or
            # flap never resets them. A database failure propagates: the
            # request fails rather than going unlimited.
            return getattr(self.database, name)(*args, **kwargs)
        self._maybe_recover()
        if self.mode == "redis":
            try:
                if name in ("incr", "get") and args:
                    self._carry_over(args[0], args[1] if name == "incr" else None)
                return getattr(self.redis, name)(*args, **kwargs)
            except Exception as exc:  # any Redis failure: switch, never drop the limit
                self._fall_back(f"Redis error on {name}: {exc.__class__.__name__}")
        return getattr(self.database, name)(*args, **kwargs)

    def redis_url_safe(self):
        """The Redis URL without any password."""
        if not self.redis_url:
            return "not configured"
        from urllib.parse import urlsplit

        parts = urlsplit(self.redis_url)
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme}://{host}{port}{parts.path}"

    # --- Storage interface ---------------------------------------------------------------
    @property
    def base_exceptions(self):
        return Exception

    def incr(self, key, expiry, amount=1):
        return self._call("incr", key, expiry, amount=amount)

    def get(self, key):
        return self._call("get", key)

    def get_expiry(self, key):
        return self._call("get_expiry", key)

    def check(self):
        return self._call("check")

    def reset(self):
        return self._call("reset")

    def clear(self, key):
        return self._call("clear", key)


def rate_limit_status():
    """{"backend": "redis" | "database" | "unknown", "redis": safe URL}."""
    if _CURRENT is None:
        return {"backend": "unknown", "redis": "not configured"}
    _CURRENT._maybe_recover()
    return {"backend": _CURRENT.mode, "redis": _CURRENT.redis_url_safe()}
