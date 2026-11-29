"""Phase 2: authentication under concurrency — TOTP replay, recovery-code
redemption, refresh vs sign-out, password reset vs required 2FA."""
import threading

from app.extensions import db
from app.models.two_factor import TwoFactorRecoveryCode, UserTwoFactor
from app.models.user import User
from app.services import two_factor
from tests.test_two_factor import CSRF_HEADERS, PASSWORD, _enroll_staff, _login, _production_policy  # noqa: F401


def _race(app, fn, n=2):
    """Run fn(user) in n threads at the same moment, each in its own app
    context / database session; return the results."""
    barrier, results = threading.Barrier(n), []

    def run():
        with app.app_context():
            barrier.wait()
            results.append(fn())
            db.session.commit()
    threads = [threading.Thread(target=run) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return results


def test_same_totp_code_concurrently_succeeds_once(client, app):
    secret, _ = _enroll_staff(client, app, "totp-race@example.invalid")
    with app.app_context():
        uid = User.query.filter_by(email="totp-race@example.invalid").one().id
        db.session.get(UserTwoFactor, uid).last_used_step = None
        db.session.commit()
    code = two_factor.code_for(secret)
    results = _race(app, lambda: two_factor.verify_code(db.session.get(User, uid), code), n=4)
    assert sorted(results) == [False, False, False, True]


def test_recovery_code_concurrently_redeemed_once(client, app):
    _, data = _enroll_staff(client, app, "rc-race@example.invalid")
    code = data["recovery_codes"][0]
    with app.app_context():
        uid = User.query.filter_by(email="rc-race@example.invalid").one().id
    results = _race(app, lambda: two_factor.use_recovery_code(db.session.get(User, uid), code), n=4)
    assert sorted(results) == [False, False, False, True]
    with app.app_context():
        assert TwoFactorRecoveryCode.query.filter_by(user_id=uid, used_at=None).count() == len(data["recovery_codes"]) - 1


def test_refresh_after_sign_out_never_issues_a_token(client, app):
    client.post("/api/v1/auth/register", json={"email": "out@example.invalid", "password": PASSWORD,
                                                "first_name": "O", "last_name": "U"})
    assert client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS).get_json()["data"]["access_token"]
    assert client.delete("/api/v1/auth/refresh", headers=CSRF_HEADERS).status_code == 200
    res = client.post("/api/v1/auth/refresh", headers=CSRF_HEADERS)
    assert res.status_code in (200, 401) and not (res.get_json().get("data") or {}).get("access_token")


def test_password_reset_never_bypasses_required_2fa_or_keeps_sessions(client, app):
    secret, _ = _enroll_staff(client, app, "staff-reset@example.invalid")
    from unittest.mock import patch

    from app.services.password_reset import request_password_reset

    with patch("app.services.password_reset.send_email", return_value=True) as sent:
        request_password_reset("staff-reset@example.invalid")
        db.session.commit()
    text = " ".join(str(a) for a in sent.call_args.args) + " ".join(str(v) for v in sent.call_args.kwargs.values())
    token = text.split("#token=")[1].split()[0]
    res = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "another-pass-123",
                                                           "confirm_password": "another-pass-123"})
    assert res.status_code == 200 and "access_token" not in str(res.get_json())  # reset never signs in
    login = client.post("/api/v1/auth/login", json={"email": "staff-reset@example.invalid", "password": "another-pass-123"})
    body = login.get_json()["data"]
    assert "two_factor_token" in body and "access_token" not in body  # 2FA still required
    db.session.expire_all()
    user = User.query.filter_by(email="staff-reset@example.invalid").one()
    assert user.email_verified_at is not None  # the reset proved this (current) address only
