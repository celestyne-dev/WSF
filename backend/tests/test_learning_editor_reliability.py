"""Platform hardening Batch B4: the course editor (details + curriculum) can't
silently overwrite another admin's or tab's work, and older clients still save."""
from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program


def _get(client, h, pid):
    return client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]


def _put(client, h, pid, modules, **extra):
    return client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": modules, **extra})


def _modules(loaded):
    return [{"id": m["id"], "title": m["title"], "lessons": [{"id": l["id"], "title": l["title"], "lessonType": "text"} for l in m["lessons"]]}
            for m in loaded["modules"]]


def test_curriculum_version_detects_any_change_and_refuses_a_stale_save(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _ = _make_program(app, lesson_count=3)
    loaded = _get(client, h, pid)
    v0 = loaded["curriculumVersion"]
    assert v0 and len(v0) == 32
    # Reordering lessons is a change.
    mods = _modules(loaded)
    mods[0]["lessons"].reverse()
    first = _put(client, h, pid, mods, expectedCurriculumVersion=v0)
    assert first.status_code == 200, first.get_json()
    v1 = first.get_json()["data"]["curriculumVersion"]
    assert v1 != v0 and [l["title"] for l in first.get_json()["data"]["modules"][0]["lessons"]] == [l["title"] for l in mods[0]["lessons"]]
    # A second tab still holding v0 is refused; nothing it sent is stored.
    stale = _put(client, h, pid, [{"title": "Stale", "lessons": []}], expectedCurriculumVersion=v0)
    assert stale.status_code == 409 and stale.get_json()["error"]["code"] == "edit_conflict"
    assert _get(client, h, pid)["curriculumVersion"] == v1 and len(_get(client, h, pid)["modules"][0]["lessons"]) == 3
    # Unchanged content keeps the same version (no false conflicts), and older clients without the token still save.
    again = _put(client, h, pid, _modules(_get(client, h, pid)), expectedCurriculumVersion=v1)
    assert again.status_code == 200 and again.get_json()["data"]["curriculumVersion"] == v1
    assert _put(client, h, pid, _modules(_get(client, h, pid))).status_code == 200
    # Saving course details doesn't change the curriculum version, and the token is never public.
    pub = client.get("/api/v1/learning/programs").get_json()
    assert "curriculumVersion" not in str(pub) or "'curriculumVersion': None" in str(pub)


def test_course_details_conflict_and_status_kept_on_save(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    pid, _ = _make_program(app, lesson_count=1)
    loaded = _get(client, h, pid)
    payload = _base_payload(loaded["primary_instructor"]["slug"] if loaded.get("primary_instructor") else None, status=loaded["status"])
    payload.pop("slug", None)
    if not payload.get("primaryInstructorSlug"):
        payload.pop("primaryInstructorSlug")
    ok = client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json={**payload, "subtitle": "First", "expectedUpdatedAt": loaded["updated_at"]})
    assert ok.status_code == 200, ok.get_json()
    assert ok.get_json()["data"]["curriculumVersion"] == loaded["curriculumVersion"]  # details save leaves the curriculum alone
    stale = client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json={**payload, "subtitle": "Stale", "expectedUpdatedAt": loaded["updated_at"]})
    assert stale.status_code == 409 and stale.get_json()["error"]["code"] == "edit_conflict"
    assert _get(client, h, pid)["subtitle"] == "First"
    assert client.patch(f"/api/v1/learning/admin/programs/{pid}", headers=h, json={**payload, "subtitle": "No token"}).status_code == 200
