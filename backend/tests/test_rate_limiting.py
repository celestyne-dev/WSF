"""Rate limiting: Redis shared store, database fallback, never memory
(app/services/rate_limit_storage.py), named endpoint limits
(app/services/rate_limits.py)."""
import logging
import shutil
import socket
import subprocess
import time

import pytest

from app.extensions import limiter
from app.services.rate_limit_storage import FallbackStorage, rate_limit_status
from app.services.rate_limits import LIMITS, limit


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def redis_server():
    binary = shutil.which("redis-server")
    if binary is None:
        pytest.skip("redis-server is not installed")
    port = _free_port()
    proc = subprocess.Popen([binary, "--port", str(port), "--save", "", "--appendonly", "no"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"redis://127.0.0.1:{port}/0"
    import redis

    client = redis.Redis.from_url(url)
    for _ in range(50):
        try:
            client.ping()
            break
        except Exception:
            time.sleep(0.1)
    yield {"url": url, "proc": proc, "client": client}
    proc.terminate()
    proc.wait(timeout=5)


def _signup(client, n):
    return client.post("/api/v1/auth/register", json={"email": f"rl{n}@example.com", "password": "supersecret1",
                                                       "first_name": "R", "last_name": "L"})


def test_limiter_storage_is_never_process_memory(app):
    storage = limiter._storage
    assert isinstance(storage, FallbackStorage)
    assert app.config["RATELIMIT_IN_MEMORY_FALLBACK_ENABLED"] is False
    assert app.config["RATELIMIT_SWALLOW_ERRORS"] is False
    assert storage.mode in ("redis", "database")


def test_database_store_enforces_signup_limit(app, client):
    # Tests run without REDIS_URL: the database store is in use.
    assert rate_limit_status()["backend"] == "database"
    codes = [_signup(client, i).status_code for i in range(6)]
    assert codes[:5] == [201] * 5 and codes[5] == 429


def test_named_limits_cover_the_required_endpoints():
    for name in ("login", "signup", "password_reset_request", "password_reset_submit", "newsletter_unsubscribe",
                 "contact", "story_submission", "story_image_upload", "comment_create", "comment_report"):
        assert LIMITS[name]
    with pytest.raises(KeyError):
        limit("no_such_limit")


def test_unsubscribe_by_email_is_rate_limited(client):
    codes = [client.post("/api/v1/newsletter/unsubscribe", json={"email": "x@example.com"}).status_code
             for _ in range(6)]
    assert codes[5] == 429 and all(c != 429 for c in codes[:5])


def test_redis_is_the_shared_store_when_configured(app, redis_server):
    storage = FallbackStorage(redis_url=redis_server["url"])
    assert storage.mode == "redis"
    with app.app_context():
        assert storage.incr("k1", 60) == 1 and storage.incr("k1", 60) == 2
    assert int(redis_server["client"].get("LIMITS:k1")) == 2  # really in Redis
    with app.app_context():
        from app.extensions import db

        assert db.session.execute(db.text("SELECT count(*) FROM rate_limit_counters")).scalar() == 0


def test_redis_failure_moves_to_database_loudly_and_comes_back(app, redis_server, caplog):
    storage = FallbackStorage(redis_url=redis_server["url"])
    with app.app_context():
        storage.incr("k2", 60)
        redis_server["proc"].terminate()
        redis_server["proc"].wait(timeout=5)
        with caplog.at_level(logging.WARNING, logger="app"):
            assert storage.incr("k2", 60) == 1  # counted in the database, not lost, not memory
        assert storage.mode == "database"
        assert any("DATABASE FALLBACK" in r.getMessage() for r in caplog.records)
        from app.extensions import db

        assert db.session.execute(db.text("SELECT count FROM rate_limit_counters WHERE key = 'k2'")).scalar() == 1
        assert storage.incr("k2", 60) == 2


def test_unreachable_redis_at_startup_uses_database_and_warns(app, caplog):
    with caplog.at_level(logging.WARNING, logger="app"):
        storage = FallbackStorage(redis_url=f"redis://127.0.0.1:{_free_port()}/0")
    assert storage.mode == "database"
    assert any("DATABASE FALLBACK" in r.getMessage() for r in caplog.records)
    with app.app_context():
        assert storage.incr("k3", 60) == 1 and storage.get("k3") == 1 and storage.get_expiry("k3") > time.time()


def test_window_resets_after_expiry(app):
    storage = FallbackStorage(redis_url=None)
    with app.app_context():
        assert storage.incr("k4", 1) == 1
        time.sleep(1.2)
        assert storage.incr("k4", 1) == 1  # a new window, counted from 1


def test_production_requires_redis_url():
    from flask import Flask

    from config import require_production_settings
    from tests.test_production_config import _bare_app

    with pytest.raises(RuntimeError, match="REDIS_URL"):
        require_production_settings(_bare_app(REDIS_URL=None))
    require_production_settings(_bare_app())  # the helper's valid config includes REDIS_URL
    assert Flask  # imported for parity with the helper module


def test_safe_url_hides_password():
    storage = FallbackStorage.__new__(FallbackStorage)
    storage.redis_url = "redis://:s3cret@cache.internal:6380/2"
    assert storage.redis_url_safe() == "redis://cache.internal:6380/2"


# --- Phase 2: continuity across failover, several workers ---------------------------------------


def _restart(redis_server):
    """Start Redis again on the same port (a recovered server, data lost)."""
    port = int(redis_server["url"].rsplit(":", 1)[1].split("/")[0])
    proc = subprocess.Popen([shutil.which("redis-server"), "--port", str(port), "--save", "", "--appendonly", "no"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            redis_server["client"].ping()
            break
        except Exception:
            time.sleep(0.1)
    redis_server["proc"] = proc
    return proc


def _force_probe(*storages):
    for s in storages:
        s._next_probe = 0.0
        s._next_drain_check = 0.0


def test_counts_carry_over_when_redis_recovers_across_workers(app, redis_server, monkeypatch):
    import app.services.rate_limit_storage as rls

    monkeypatch.setattr(rls, "RECOVERY_PROBES", 1)
    worker_a = FallbackStorage(redis_url=redis_server["url"])
    worker_b = FallbackStorage(redis_url=redis_server["url"])
    with app.app_context():
        redis_server["proc"].terminate()
        redis_server["proc"].wait(timeout=5)
        # Outage: both workers count in the shared database.
        assert worker_a.incr("ck", 60) == 1 and worker_b.incr("ck", 60) == 2 and worker_a.incr("ck", 60) == 3
        _restart(redis_server)
        _force_probe(worker_a, worker_b)
        # Recovery: the database count moves into Redis exactly once; the
        # window continues instead of restarting.
        assert worker_b.incr("ck", 60) == 4 and worker_b.mode == "redis"
        assert worker_a.incr("ck", 60) == 5
        from app.extensions import db

        assert db.session.execute(db.text("SELECT count(*) FROM rate_limit_counters WHERE key='ck'")).scalar() == 0


def test_flapping_redis_needs_two_healthy_probes_and_never_goes_unlimited(app, redis_server):
    storage = FallbackStorage(redis_url=redis_server["url"])
    with app.app_context():
        redis_server["proc"].terminate()
        redis_server["proc"].wait(timeout=5)
        for expected in (1, 2):
            assert storage.incr("fk", 60) == expected
        _restart(redis_server)
        _force_probe(storage)
        assert storage.incr("fk", 60) == 3 and storage.mode == "database"  # one healthy probe is not enough
        _force_probe(storage)
        assert storage.incr("fk", 60) == 4 and storage.mode == "redis"      # second one: back, count kept


def test_app_logger_reaches_pytest_capture(app, caplog):
    """The permanent fix: under TESTING the app logger propagates, so caplog
    sees its records with no per-test patching."""
    with caplog.at_level(logging.WARNING, logger="app"):
        app.logger.warning("capture-probe")
    assert any(r.getMessage() == "capture-probe" for r in caplog.records)


def test_redis_failure_mid_hand_over_keeps_the_database_count(app, redis_server, monkeypatch):
    """Phase 6.2: the claim commits only after Redis accepted the count, so a
    Redis error during the hand-over loses nothing (and double-counts nothing)."""
    import app.services.rate_limit_storage as rls
    from app.extensions import db

    monkeypatch.setattr(rls, "RECOVERY_PROBES", 1)
    storage = FallbackStorage(redis_url=redis_server["url"])
    with app.app_context():
        for _ in range(3):
            storage.database.incr("hk", 60)  # counts left by an outage
        storage._next_drain_check = 0.0
        real_incr, calls = storage.redis.incr, []

        def failing_incr(*args, **kwargs):
            calls.append(args)
            raise ConnectionError("redis went away mid hand-over")
        monkeypatch.setattr(storage.redis, "incr", failing_incr)
        assert storage.incr("hk", 60) == 4 and storage.mode == "database"  # rolled back, then counted in the database
        assert db.session.execute(db.text("SELECT count FROM rate_limit_counters WHERE key='hk'")).scalar() == 4
        monkeypatch.setattr(storage.redis, "incr", real_incr)
        _force_probe(storage)
        assert storage.incr("hk", 60) == 5 and storage.mode == "redis"
        assert db.session.execute(db.text("SELECT count(*) FROM rate_limit_counters WHERE key='hk'")).scalar() == 0


def test_concurrent_claims_hand_each_count_to_exactly_one_worker(app):
    import threading

    from app.services.rate_limit_storage import DatabaseCounters

    counters = DatabaseCounters()
    with app.app_context():
        for _ in range(7):
            counters.incr("ek", 60)
    barrier, got = threading.Barrier(6), []

    def claim():
        with app.app_context():
            barrier.wait()
            taken = counters.take("ek")
            if taken:
                got.append(taken[0])
    threads = [threading.Thread(target=claim) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert got == [7]


def test_worker_dying_mid_hand_over_does_not_lose_the_count(app, redis_server, monkeypatch):
    """SystemExit stands in for a worker being killed between claiming the
    database row and Redis accepting it: the claim must roll back."""
    from app.extensions import db

    storage = FallbackStorage(redis_url=redis_server["url"])
    with app.app_context():
        for _ in range(4):
            storage.database.incr("dk", 60)
        storage._next_drain_check = 0.0

        def die(*args, **kwargs):
            raise SystemExit("worker killed")
        monkeypatch.setattr(storage.redis, "incr", die)
        with pytest.raises(SystemExit):
            storage.incr("dk", 60)
        db.session.rollback()
        assert db.session.execute(db.text("SELECT count FROM rate_limit_counters WHERE key='dk'")).scalar() == 4


# --- Release readiness: authoritative PostgreSQL counters for auth limits -----------------------

AUTH_KEY = "LIMITER/203.0.113.9/wsf-auth:login:auth.loginresource/10/1/minute"


def _db_count(key):
    from app.extensions import db

    return db.session.execute(db.text("SELECT count FROM rate_limit_counters WHERE key = :k"), {"k": key}).scalar()


def test_every_auth_endpoint_uses_an_authoritative_limit(app):
    from app.services.rate_limits import AUTHORITATIVE_LIMITS, auth_limit

    assert AUTHORITATIVE_LIMITS == {"login", "signup", "password_reset_request", "password_reset_submit",
                                    "session_refresh", "two_factor_challenge", "two_factor_setup",
                                    "two_factor_manage", "email_verification_resend", "email_verification_confirm"}
    with pytest.raises(KeyError):
        auth_limit("contact")  # general limits stay on Redis
    import inspect

    import app.api.v1.auth as auth_api
    import app.api.v1.two_factor as tf_api

    for module in (auth_api, tf_api):
        assert "limiter.limit(" not in inspect.getsource(module)


def test_auth_counts_live_in_postgres_even_while_redis_is_healthy(app, redis_server):
    storage = FallbackStorage(redis_url=redis_server["url"])
    assert storage.mode == "redis"
    with app.app_context():
        assert [storage.incr(AUTH_KEY, 60) for _ in range(3)] == [1, 2, 3]
        assert _db_count(AUTH_KEY) == 3 and storage.get(AUTH_KEY) == 3
        assert storage.get_expiry(AUTH_KEY) > time.time()
    assert redis_server["client"].keys("*wsf-auth*") == []
    with app.app_context():  # a general limit still goes to Redis
        storage.incr("LIMITER/203.0.113.9/contact.contactresource/5/1/minute", 60)
    assert redis_server["client"].keys("*contact*")


def test_auth_counts_survive_repeated_redis_outages_across_workers(app, redis_server, monkeypatch):
    import app.services.rate_limit_storage as rls

    monkeypatch.setattr(rls, "RECOVERY_PROBES", 1)
    worker_a, worker_b = FallbackStorage(redis_url=redis_server["url"]), FallbackStorage(redis_url=redis_server["url"])
    expected = 0
    with app.app_context():
        for _ in range(3):  # three outages in a row
            for worker in (worker_a, worker_b):
                expected += 1
                assert worker.incr(AUTH_KEY, 60) == expected
            redis_server["proc"].terminate()
            redis_server["proc"].wait(timeout=5)
            for worker in (worker_a, worker_b):
                expected += 1
                assert worker.incr(AUTH_KEY, 60) == expected  # no restart of the window
            _restart(redis_server)
            _force_probe(worker_a, worker_b)
        assert _db_count(AUTH_KEY) == expected == 12


def test_concurrent_auth_hits_are_counted_exactly(app):
    import threading

    storage = FallbackStorage(redis_url=None)
    barrier, seen = threading.Barrier(12), []

    def hit():
        with app.app_context():
            barrier.wait()
            seen.append(storage.incr(AUTH_KEY, 60))
    threads = [threading.Thread(target=hit) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(seen) == list(range(1, 13))


def test_auth_window_expires_so_nobody_is_locked_out_permanently(app):
    storage = FallbackStorage(redis_url=None)
    with app.app_context():
        assert storage.incr(AUTH_KEY, 1) == 1 and storage.incr(AUTH_KEY, 1) == 2
        time.sleep(1.2)
        assert storage.incr(AUTH_KEY, 1) == 1


def test_database_failure_on_an_auth_limit_fails_closed(app, redis_server, monkeypatch):
    storage = FallbackStorage(redis_url=redis_server["url"])

    def broken(*a, **k):
        raise RuntimeError("database unavailable")
    monkeypatch.setattr(storage.database, "incr", broken)
    with app.app_context(), pytest.raises(RuntimeError):
        storage.incr(AUTH_KEY, 60)  # never falls through to Redis or "unlimited"
    assert redis_server["client"].keys("*wsf-auth*") == []


def test_login_limit_is_per_client_address_not_per_account(app, client):
    from app.extensions import db

    def attempt(ip):
        return client.post("/api/v1/auth/login", json={"email": "victim@example.com", "password": "wrong-password"},
                           environ_base={"REMOTE_ADDR": ip}).status_code
    codes = [attempt("198.51.100.7") for _ in range(11)]
    assert 429 not in codes[:10] and codes[10] == 429
    # The attacker's address is throttled; the account owner elsewhere is not.
    assert attempt("192.0.2.44") != 429
    with app.app_context():
        keys = [k for (k,) in db.session.execute(db.text("SELECT key FROM rate_limit_counters")).all()]
    assert any("/wsf-auth:login:" in k and "198.51.100.7" in k for k in keys)
