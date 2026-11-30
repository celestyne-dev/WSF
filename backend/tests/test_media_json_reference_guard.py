"""JSON-embedded media references vs concurrent Media Library deletes.

A save that adds an image block locks the referenced media row FOR KEY
SHARE (app/services/media_usage.py), which conflicts with the delete's
FOR UPDATE: a delete never removes files while a reference to them is
being committed (it waits, then refuses with 409). A save that waited for
a delete keeps its content (missing images have always been accepted) and
the broken embed is logged and reported by the read-only audit.
"""
import threading
import time

import psycopg2
import pytest

from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401
from tests.test_learning_media_persistence import _files, _image_block, _upload, media_root  # noqa: F401


def _raw(app):
    url = app.config["SQLALCHEMY_DATABASE_URI"].replace("postgresql+psycopg2://", "postgresql://")
    conn = psycopg2.connect(url)
    conn.autocommit = False
    return conn


def _course(client, h, instructor):
    return client.post("/api/v1/learning/admin/programs", json=_base_payload(instructor), headers=h).get_json()["data"]["id"]


def _save_overview(client, h, instructor, pid, media, out):
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor, overview=[_image_block(media)]), headers=h)
    out["status"] = res.status_code
    out["body"] = res.get_json()


def test_new_reference_to_missing_media_is_accepted_and_logged(client, editor_token, instructor_slug, media_root, caplog):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)
    ghost = {"id": 987654, "public_url": "/media/originals/ghost.png"}
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor_slug, overview=[_image_block(ghost)]), headers=h)
    assert res.status_code == 200  # existing contract: a missing image renders as nothing
    assert "no longer exist" in caplog.text


def test_existing_broken_reference_does_not_block_unrelated_saves(client, app, editor_token, instructor_slug, media_root):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningProgram

    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)
    legacy = [_image_block({"id": 987654, "public_url": "/media/originals/old.png"})]
    with app.app_context():  # simulate pre-existing legacy data (written before the guard)
        db.session.execute(LearningProgram.__table__.update().where(LearningProgram.id == pid).values(overview=legacy))
        db.session.commit()
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor_slug, subtitle="x", overview=legacy), headers=h)
    assert res.status_code == 200, res.get_json()


def test_delete_first_then_concurrent_save_waits_and_is_reported(client, app, editor_token, instructor_slug, media_root):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)
    media = _upload(client, h)
    conn = _raw(app)
    out = {}
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM media WHERE id = %s FOR UPDATE", (media["id"],))  # the delete's lock
        thread = threading.Thread(target=_save_overview, args=(client, h, instructor_slug, pid, media, out))
        thread.start()
        time.sleep(1.0)
        waited = thread.is_alive()  # the save waits for the delete
        cur.execute("DELETE FROM media_variants WHERE media_id = %s", (media["id"],))
        cur.execute("DELETE FROM media WHERE id = %s", (media["id"],))
        conn.commit()
        thread.join(10)
    finally:
        conn.rollback()
        conn.close()
    assert waited  # the save could not slip in between the delete's check and commit
    assert out["status"] == 200
    with app.app_context():
        from app.services.learning_media_audit import run_learning_media_audit

        broken = run_learning_media_audit()["brokenEmbeddedImages"]
    assert any(r.get("mediaId") == media["id"] and r["problem"] == "media record missing" for r in broken)


def test_save_first_then_delete_is_refused_and_files_survive(client, app, editor_token, instructor_slug, media_root):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)
    media = _upload(client, h)
    paths = _files(app, media["id"])
    conn = _raw(app)
    out = {}

    def delete():
        out["status"] = client.delete(f"/api/v1/media/{media['id']}", headers=h).status_code

    try:
        cur = conn.cursor()  # a save in progress: it holds the key-share lock and has not committed yet
        cur.execute("SELECT id FROM media WHERE id = %s FOR KEY SHARE", (media["id"],))
        cur.execute("UPDATE learning_programs SET overview = %s::json WHERE id = %s",
                    ('[{"type": "image", "media": {"id": %d}, "alt": "a"}]' % media["id"], pid))
        thread = threading.Thread(target=delete)
        thread.start()
        time.sleep(1.0)
        waited = thread.is_alive()  # the delete waits for the save
        conn.commit()
        thread.join(10)
    finally:
        conn.rollback()
        conn.close()
    assert waited
    assert out["status"] == 409
    import os

    assert all(os.path.exists(p) for p in paths)


@pytest.mark.parametrize("doc,expected", [
    ([{"type": "image", "media": {"id": 3}}], {3}),
    ({"ogImageMediaId": 4, "nested": [{"mediaId": 5}, {"x": {"heroMediaId": 6}}]}, {4, 5, 6}),
    ({"media_id": True, "title": "no"}, set()),
])
def test_json_media_ids(doc, expected):
    from app.services.media_usage import json_media_ids

    assert json_media_ids(doc) == expected
