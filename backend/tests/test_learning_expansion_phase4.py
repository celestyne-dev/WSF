"""Learning expansion Phase 4: protected learning materials in lessons."""
import io
import os
import zipfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from tests.conftest import auth_headers
from tests.test_course_purchases import EMAIL, _course as _product_course
from tests.test_guest_checkout import _enable, _init, _member, _success, protected_root, sent  # noqa: F401
from tests.test_learning_cms import editor_token  # noqa: F401
from tests.test_learning_enrollments import _make_program

PDF = b"%PDF-1.4 lesson worksheet"


def _upload(client, h, program_id, data=PDF, name="Worksheet.pdf", title="Worksheet"):
    return client.post("/api/v1/learning/admin/materials/upload", headers=h, content_type="multipart/form-data",
                       data={"programId": str(program_id), "title": title, "file": (io.BytesIO(data), name, "application/pdf")})


def _place(app, lesson_id, material_id, public=False, preview=False):
    from app.extensions import db
    from app.models.learning import LearningLesson

    db.session.expire_all()
    lesson = db.session.get(LearningLesson, lesson_id)
    lesson.content = [{"type": "paragraph", "text": "Notes"},
                      {"type": "material", "materialId": material_id, "label": "", "note": "", "public": public}]
    lesson.is_preview = preview
    db.session.commit()


def _access(client, lesson_id, material_id, headers=None):
    return client.post(f"/api/v1/learning/lessons/{lesson_id}/materials/{material_id}/access", headers=headers or {})


def _download(client, res):
    return client.get(res.get_json()["data"]["downloadUrl"])


def _enroll(client, program_id, headers):
    with patch("app.api.v1.learning_enrollments._send_enrollment_confirmation_email"):
        res = client.post("/api/v1/learning-enrollments", headers=headers, json={"program_id": program_id})
    assert res.status_code in (200, 201), res.get_json()
    return res.get_json()["data"]["enrollment"]["id"]


def test_upload_validation_storage_and_studio_management(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app)
    res = _upload(client, h, program_id)
    assert res.status_code == 201, res.get_json()
    material = res.get_json()["data"]
    assert material["fileFormat"] == "PDF" and material["title"] == "Worksheet"
    assert "protected_file_path" not in str(material) and "/media" not in str(material)
    stored = os.listdir(protected_root)
    assert len(stored) == 1 and stored[0].startswith("resource_") and stored[0].endswith(".pdf")
    # Type, content and permission checks.
    assert _upload(client, h, program_id, name="x.zip", data=b"PK").status_code == 415   # ZIP not a lesson material
    assert _upload(client, h, program_id, name="fake.pdf", data=b"not a pdf").status_code == 415
    assert _upload(client, h, program_id, name="evil.html", data=b"<script>").status_code == 415
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "x")
        z.writestr("word/document.xml", "x")
    assert _upload(client, h, program_id, name="Guide.docx", data=buf.getvalue()).status_code == 201
    member, _ = _member(client, "nobody@example.invalid")
    assert _upload(client, member, program_id).status_code == 403
    assert _upload(client, {}, program_id).status_code == 401
    # Placing it requires a material from this course.
    other_program, _ = _make_program(app)
    foreign = _upload(client, h, other_program).get_json()["data"]["id"]
    put = client.put(f"/api/v1/learning/admin/programs/{program_id}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "L", "lessonType": "text", "content": [{"type": "material", "materialId": foreign}]}]}]})
    assert put.status_code == 422 and "Learning material" in put.get_json()["error"]["message"]
    # Delete is refused while placed, allowed (and removes the file) once unplaced.
    _place(app, lesson_id, material["id"])
    listing = client.get(f"/api/v1/learning/admin/programs/{program_id}/materials", headers=h).get_json()["data"]
    assert any(m["id"] == material["id"] and m["lessons"] == ["Lesson 1"] for m in listing), listing
    assert client.delete(f"/api/v1/learning/admin/programs/{program_id}/materials/{material['id']}", headers=h).status_code == 409
    renamed = client.patch(f"/api/v1/learning/admin/programs/{program_id}/materials/{material['id']}", headers=h, json={"title": "Renamed"})
    assert renamed.get_json()["data"]["title"] == "Renamed"
    _place(app, lesson_id, 999999)
    files_before = len(os.listdir(protected_root))
    assert client.delete(f"/api/v1/learning/admin/programs/{program_id}/materials/{material['id']}", headers=h).status_code == 200
    assert len(os.listdir(protected_root)) == files_before - 1


def test_free_registration_course_needs_an_enrolled_learner(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app, registration_required=True)
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _place(app, lesson_id, mid)
    # Anonymous and signed-in-but-not-enrolled viewers get no link.
    assert _access(client, lesson_id, mid).status_code == 401
    learner, _ = _member(client, "learner2@example.invalid")
    assert _access(client, lesson_id, mid, learner).status_code == 403
    # Enrolled learner: a working 10-minute link, served as an attachment, never cached.
    enrollment_id = _enroll(client, program_id, learner)
    res = _access(client, lesson_id, mid, learner)
    assert res.status_code == 200 and res.get_json()["data"]["expiresInMinutes"] == 10
    file = _download(client, res)
    assert file.status_code == 200 and file.data == PDF
    assert "attachment" in file.headers["Content-Disposition"] and "Worksheet.pdf" in file.headers["Content-Disposition"]
    assert "no-store" in file.headers["Cache-Control"]
    # The material is only reachable through a lesson that places it.
    assert _access(client, lesson_id + 1, mid, learner).status_code == 404
    # Tampered and expired tokens are the same generic 404.
    assert client.get("/api/v1/learning/materials/download/not-a-token").status_code == 404
    from app.extensions import db
    from app.models.learning_material import LearningMaterialToken

    for t in LearningMaterialToken.query.all():
        t.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()
    assert _download(client, res).status_code == 404
    # Withdrawing stops new links.
    assert client.post(f"/api/v1/learning-enrollments/{enrollment_id}/withdraw", headers=learner).status_code == 200
    assert _access(client, lesson_id, mid, learner).status_code == 403
    # Lesson content shows the material's details, never a path.
    body = str(client.get(f"/api/v1/learning/admin/programs/{program_id}", headers=h).get_json())
    assert "Worksheet" in body and "resource_" not in body


def test_public_preview_material_only_when_explicitly_marked(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    # A public free course: materials are still protected unless marked public.
    program_id, (lesson_id, _) = _make_program(app, registration_required=False)
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _place(app, lesson_id, mid, public=False)
    assert _access(client, lesson_id, mid).status_code == 401
    _place(app, lesson_id, mid, public=True)
    res = _access(client, lesson_id, mid)
    assert res.status_code == 200 and _download(client, res).data == PDF
    # Marking it private again stops the anonymous link that was already issued.
    _place(app, lesson_id, mid, public=False)
    assert _download(client, res).status_code == 404
    # A Circle course: "public" only applies to a free-preview lesson.
    circle_id, (circle_lesson, _) = _make_program(app, access_type="circle_only")
    cmid = _upload(client, h, circle_id).get_json()["data"]["id"]
    _place(app, circle_lesson, cmid, public=True, preview=False)
    assert _access(client, circle_lesson, cmid).status_code == 401
    _place(app, circle_lesson, cmid, public=True, preview=True)
    r = _access(client, circle_lesson, cmid)
    assert r.status_code == 200, r.get_json()
    # Unpublished course: nothing for learners, Studio can still preview.
    draft_id, (draft_lesson, _) = _make_program(app, status="draft")
    dmid = _upload(client, h, draft_id).get_json()["data"]["id"]
    _place(app, draft_lesson, dmid, public=True)
    assert _access(client, draft_lesson, dmid).status_code == 404
    assert _access(client, draft_lesson, dmid, h).status_code == 200


def test_refunded_purchaser_loses_material_access_unless_lifetime(client, app, editor_token, protected_root, sent, monkeypatch):  # noqa: F811
    from app.models.learning import LearningLesson, LearningModule
    from app.models.resource import ResourcePurchase
    from app.services.purchase_delivery import revoke_purchase

    _enable(app)
    slug, program_id = _product_course(app)
    lesson_id = LearningLesson.query.join(LearningModule).filter(LearningModule.learning_program_id == program_id).first().id
    mid = _upload(client, auth_headers(editor_token), program_id).get_json()["data"]["id"]
    _place(app, lesson_id, mid)
    buyer, _ = _member(client, EMAIL)
    assert _access(client, lesson_id, mid, buyer).status_code in (401, 403)  # not bought yet
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        reference = client.post(f"/api/v1/checkout/courses/{slug}", headers=buyer).get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        client.get(f"/api/v1/resources/payments/{reference}", headers=buyer)
    res = _access(client, lesson_id, mid, buyer)
    assert res.status_code == 200
    revoke_purchase(ResourcePurchase.query.filter_by(learning_program_id=program_id).one(), status="refunded", reason="t", actor=None)
    assert _download(client, res).status_code == 404  # an unused link stops too
    assert _access(client, lesson_id, mid, buyer).status_code == 403
    monkeypatch.setattr("app.services.learning_access.has_lifetime_circle_access", lambda user: True)
    assert _access(client, lesson_id, mid, buyer).status_code == 200  # independently entitled


def test_material_block_sanitiser_and_migration_chain(app):
    from app.services.content_blocks import sanitize_content_blocks

    out = sanitize_content_blocks([{"type": "material", "materialId": "12", "public": "true", "url": "/etc/passwd",
                                    "label": "<b>Sheet</b>"}])[0]
    assert out == {"type": "material", "materialId": 12, "label": "Sheet", "note": "", "public": False}

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    assert len(heads) == 1  # later phases extend the chain; this revision stays in it
    assert "a3c5e7f9b1d2" in {rev.revision for rev in script.iterate_revisions(heads[0], "base")}
    assert script.get_revision("a3c5e7f9b1d2").down_revision == "f2b4d6a8c0e1"
    assert script.get_revision("f2b4d6a8c0e1").down_revision == "e8f2b4d6a1c3"


@pytest.fixture(autouse=True)
def _protected(protected_root):  # noqa: F811
    return protected_root
