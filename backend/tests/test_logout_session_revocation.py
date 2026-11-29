"""Phase 6.1: signing out revokes every access token issued to that
refresh session (not only the one presented); other sessions/devices keep
working; a refresh racing a sign-out never yields a usable token."""
import threading

from tests.test_two_factor import CSRF_HEADERS, PASSWORD

EMAIL = "multi@example.invalid"


def _me(client, token):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code


def _login(c):
    res = c.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]["access_token"]


def _refresh(c):
    return (c.post("/api/v1/auth/refresh", headers=CSRF_HEADERS).get_json().get("data") or {}).get("access_token")


def _register(client):
    client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD, "first_name": "M", "last_name": "T"})


def test_sign_out_revokes_all_tokens_of_that_session_only(client, app):
    _register(client)
    laptop, phone = app.test_client(), app.test_client()
    laptop_tokens = [_login(laptop)]
    laptop_tokens += [_refresh(laptop), _refresh(laptop)]  # three live tokens, one session
    phone_token = _login(phone)
    assert all(_me(laptop, t) == 200 for t in laptop_tokens + [phone_token])

    # Sign out on the laptop presenting only the newest token.
    out = laptop.delete("/api/v1/auth/refresh", headers={**CSRF_HEADERS, "Authorization": f"Bearer {laptop_tokens[-1]}"})
    assert out.status_code == 200
    assert [_me(laptop, t) for t in laptop_tokens] == [401, 401, 401]
    # The phone (its own session) is unaffected and can still refresh.
    assert _me(phone, phone_token) == 200
    assert _me(phone, _refresh(phone)) == 200


def test_sign_out_without_presenting_a_token_still_ends_its_tokens(client, app):
    _register(client)
    c = app.test_client()
    token = _login(c)
    assert c.delete("/api/v1/auth/refresh", headers=CSRF_HEADERS).status_code == 200
    assert _me(c, token) == 401


def test_refresh_racing_sign_out_never_leaves_a_usable_token(client, app):
    _register(client)
    c = app.test_client()
    first = _login(c)
    cookie = c.get_cookie(app.config["REFRESH_COOKIE_NAME"], path=app.config["REFRESH_COOKIE_PATH"])
    racers = []
    for _ in range(4):
        other = app.test_client()
        other.set_cookie(cookie.key, cookie.value, path=app.config["REFRESH_COOKIE_PATH"])
        racers.append(other)
    barrier, minted = threading.Barrier(len(racers) + 1), []

    def refresh(rc):
        barrier.wait()
        token = _refresh(rc)
        if token:
            minted.append(token)

    def sign_out():
        barrier.wait()
        c.delete("/api/v1/auth/refresh", headers=CSRF_HEADERS)

    threads = [threading.Thread(target=refresh, args=(rc,)) for rc in racers] + [threading.Thread(target=sign_out)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    # Whatever order the database serialised them in, nothing issued to the
    # signed-out session works afterwards.
    assert all(_me(c, t) == 401 for t in minted + [first])


def test_tokens_issued_before_session_ids_keep_working_and_keep_old_checks(client, app):
    """Access tokens minted before the `sid` claim (a deploy in the middle of
    a 15-minute token lifetime) stay valid until they expire, and remain
    subject to the blocklist and auth_version checks."""
    from flask_jwt_extended import create_access_token

    from app.extensions import db
    from app.models.user import User
    from app.services.refresh_sessions import invalidate_user_sessions

    _register(client)
    c = app.test_client()
    _login(c)
    with app.app_context():
        user = User.query.filter_by(email=EMAIL).one()
        legacy = create_access_token(identity=user)  # no sid claim, as before
    assert _me(c, legacy) == 200
    assert c.delete("/api/v1/auth/refresh", headers=CSRF_HEADERS).status_code == 200
    assert _me(c, legacy) == 200  # not tied to a session, so sign-out elsewhere doesn't end it
    assert c.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {legacy}"}).status_code == 200
    assert _me(c, legacy) == 401  # explicit logout of that token still blocks it
    with app.app_context():
        user = User.query.filter_by(email=EMAIL).one()
        other = create_access_token(identity=user)
    assert _me(c, other) == 200
    # The fixture's app context (and session) is shared with test requests,
    # so the bump is made there; in production every request reads afresh.
    invalidate_user_sessions(User.query.filter_by(email=EMAIL).one(), "test")
    db.session.commit()
    assert _me(c, other) == 401  # password reset / role change still ends it
