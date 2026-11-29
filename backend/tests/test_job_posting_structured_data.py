"""Phase B: JobPosting structured data — address parts, workplace types,
remote eligibility, salary units, closed listings, server/API parity and
Studio advisories."""
import json
from datetime import date, timedelta

from tests.conftest import auth_headers
from tests.test_jobs import _base_payload, manager_token  # noqa: F401
from tests.test_spa_shell_structured_data_phase2a import _make_job, _structured_data_json_by_attr, _use_fixture_index


def _ld(client, slug):
    return _structured_data_json_by_attr(client.get(f"/jobs/{slug}").get_data(as_text=True), "data-job-structured-data")


def test_onsite_job_emits_full_postal_address_when_provided(client, app):
    _use_fixture_index(app)
    _make_job(app, "onsite", work_mode="On-site", city="Nairobi", country_code="KE", street_address="1 Example Road",
              address_region="Nairobi County", postal_code="00100")
    address = _ld(client, "onsite")["jobLocation"]["address"]
    assert address == {"@type": "PostalAddress", "streetAddress": "1 Example Road", "addressLocality": "Nairobi",
                       "addressRegion": "Nairobi County", "postalCode": "00100", "addressCountry": "KE"}


def test_missing_parts_are_left_out_not_invented(client, app):
    _use_fixture_index(app)
    _make_job(app, "partial", work_mode="Hybrid", city="Lagos", country_code="NG")
    data = _ld(client, "partial")
    assert data["jobLocation"]["address"] == {"@type": "PostalAddress", "addressLocality": "Lagos", "addressCountry": "NG"}
    assert "jobLocationType" not in data  # hybrid is never fully remote


def test_multiple_locations(client, app):
    _use_fixture_index(app)
    _make_job(app, "multi", work_mode="On-site", city="Accra", country_code="GH",
              additional_locations=[{"city": "Kumasi", "countryCode": "GH"}, {"city": "Accra", "countryCode": "GH"}])
    places = _ld(client, "multi")["jobLocation"]
    assert [p["address"]["addressLocality"] for p in places] == ["Accra", "Kumasi"]


def test_remote_uses_telecommute_and_eligible_countries_without_address(client, app):
    _use_fixture_index(app)
    _make_job(app, "remote", work_mode="Remote", remote_scope="worldwide", applicant_country_codes=["KE", "NG"],
              city="Nairobi", country_code="KE", street_address="HQ Street 1")
    data = _ld(client, "remote")
    assert data["jobLocationType"] == "TELECOMMUTE" and "jobLocation" not in data
    assert data["applicantLocationRequirements"] == [{"@type": "Country", "name": "Kenya"},
                                                     {"@type": "Country", "name": "Nigeria"}]
    assert "HQ Street" not in json.dumps(data)


def test_remote_worldwide_without_countries_invents_nothing(client, app):
    _use_fixture_index(app)
    _make_job(app, "anywhere", work_mode="Remote", remote_scope="worldwide")
    data = _ld(client, "anywhere")
    assert data["jobLocationType"] == "TELECOMMUTE" and "applicantLocationRequirements" not in data


def test_salary_units_are_valid_and_unknown_period_is_omitted(client, app):
    _use_fixture_index(app)
    _make_job(app, "monthly", salary_min=1000, salary_max=2000, currency="USD", salary_visible=True, salary_period="month")
    _make_job(app, "noperiod", salary_min=1000, currency="USD", salary_visible=True, salary_period=None)
    assert _ld(client, "monthly")["baseSalary"]["value"]["unitText"] == "MONTH"
    assert "baseSalary" not in _ld(client, "noperiod")


def test_closed_job_and_archive_pages_have_no_jobposting(client, app):
    _use_fixture_index(app)
    _make_job(app, "closed", deadline=date.today() - timedelta(days=1))
    assert "data-job-structured-data" not in client.get("/jobs/closed").get_data(as_text=True)
    assert "JobPosting" not in client.get("/jobs").get_data(as_text=True)


def test_description_is_the_visible_listing_text(client, app):
    _use_fixture_index(app)
    _make_job(app, "described", short_description="Lead <the> team.", responsibilities=["Plan", "Ship"])
    desc = _ld(client, "described")["description"]
    assert desc.startswith("<p>Lead &lt;the&gt; team.</p>") and "<li>Ship</li>" in desc


def test_api_structured_data_matches_server_markup(client, app):
    _use_fixture_index(app)
    _make_job(app, "parity", work_mode="On-site", city="Kigali", country_code="RW", postal_code="00000")
    api = client.get("/api/v1/jobs/parity").get_json()["data"]["structured_data"]
    assert api == _ld(client, "parity")


def test_studio_fields_validation_and_advisories(client, app, manager_token):  # noqa: F811
    h = auth_headers(manager_token)
    payload = _base_payload(workMode="On-site", remoteScope=None, city="Nairobi", streetAddress=" 1 Road ",
                            addressRegion="Nairobi County", postalCode="00100",
                            additionalLocations=[{"city": "Mombasa", "countryCode": "ke", "bogus": "x"}, {}])
    res = client.post("/api/v1/jobs", json=payload, headers=h)
    assert res.status_code == 201, res.get_json()
    data = res.get_json()["data"]
    assert data["street_address"] == "1 Road"
    assert data["additional_locations"] == [{"city": "Mombasa", "countryCode": "KE"}]
    assert data["structured_data_advisories"] == []
    bad = client.post("/api/v1/jobs", json=_base_payload(title="Bad", applicantCountryCodes=["ZZ"]), headers=h)
    assert bad.status_code == 422 and "applicantCountryCodes" in bad.get_json()["error"]["details"]
    sparse = client.post("/api/v1/jobs", json=_base_payload(title="Sparse", workMode="Hybrid", remoteScope=None,
                                                             countryCode=None), headers=h)
    assert sparse.status_code == 201  # never blocked
    assert any("address" in n for n in sparse.get_json()["data"]["structured_data_advisories"])
