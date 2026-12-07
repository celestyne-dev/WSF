"""Batch D7.4: an access sweep over every Batch D staff, partner and
affiliate endpoint taken from the live URL map, so a new route cannot
be added without being covered. All people here are FICTIONAL test data."""
import re

import pytest

from tests.batch_d_helpers import register

STAFF = re.compile(r"^/api/v1/admin/(affiliates|commerce|finance|sponsorships)(/|$)")
PARTNER = re.compile(r"^/api/v1/partner/partners/<int:partner_id>")
AFFILIATE = re.compile(r"^/api/v1/affiliate/")
FINANCE = re.compile(r"^/api/v1/admin/finance(/|$)")


def _routes(app, pattern):
    out = []
    for rule in app.url_map.iter_rules():
        if pattern.search(rule.rule):
            url = re.sub(r"<int:[a-z_]+>", "1", rule.rule)
            url = re.sub(r"<(string:)?[a-z_]+>", "fictional", url)
            for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
                out.append((method, url))
    return out


def _call(client, method, url, headers=None):
    return client.open(url, method=method, json={}, headers=headers or {})


def test_sweep_covers_every_batch_d_route(app):
    staff = _routes(app, STAFF)
    assert len(staff) >= 55, len(staff)
    assert ("GET", "/api/v1/admin/finance/report") in staff
    assert ("GET", "/api/v1/admin/finance/reconciliation") in staff
    assert ("POST", "/api/v1/admin/sponsorships/1/status") in staff
    assert len(_routes(app, PARTNER)) >= 20
    assert len(_routes(app, AFFILIATE)) >= 6  # payouts + statements became /affiliate/payments


def test_anonymous_requests_are_refused_everywhere(client, app):
    for method, url in _routes(app, STAFF) + _routes(app, PARTNER) + _routes(app, AFFILIATE):
        res = _call(client, method, url)
        assert res.status_code == 401, (method, url, res.status_code)


def test_a_member_without_roles_reaches_no_staff_or_partner_data(client, app):
    member = register(client, app)
    for method, url in _routes(app, STAFF):
        res = _call(client, method, url, member["headers"])
        assert res.status_code == 403, (method, url, res.status_code)
    for method, url in _routes(app, PARTNER):
        res = _call(client, method, url, member["headers"])
        assert res.status_code in (403, 404), (method, url, res.status_code)
    # The affiliate self-service area answers only about the caller's own
    # affiliate record; a member without one never gets someone else's data
    # and the server never fails.
    for method, url in _routes(app, AFFILIATE):
        res = _call(client, method, url, member["headers"])
        assert res.status_code < 500, (method, url, res.status_code)
        if method == "GET" and res.status_code == 200:
            data = res.get_json()["data"]
            assert not data or data in ({"affiliate": None},) or (isinstance(data, dict) and not data.get("items")), (url, data)


@pytest.mark.parametrize("role", ["partnerships_manager", "editor"])
def test_non_finance_staff_cannot_read_finance(client, app, role):
    from app.models.user import Role

    with app.app_context():
        if Role.query.filter_by(name=role).first() is None:
            pytest.skip(f"no {role} role")
    who = register(client, app, role=role)
    for method, url in _routes(app, FINANCE):
        res = _call(client, method, url, who["headers"])
        assert res.status_code == 403, (role, method, url, res.status_code)


def test_finance_view_is_read_only_for_admin(client, app):
    # admin holds finance.view but not finance.manage/approve: every finance
    # write is refused before any record is touched.
    admin = register(client, app, role="admin")
    for method, url in _routes(app, FINANCE):
        if method == "GET":
            continue
        res = _call(client, method, url, admin["headers"])
        assert res.status_code == 403, (method, url, res.status_code)
