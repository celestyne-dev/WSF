"""Phase 2: comment reports under concurrency — the auto-hide threshold is
never crossed without hiding, and duplicates are refused."""
import threading

from app.extensions import db
from app.models.comment import Comment, CommentReport
from app.models.user import Role, User
from app.services import comments as svc
from app.services.comment_settings import save_comment_settings
from tests.test_comments import _article


def _setup(app, reporters=3):
    _article(app)
    with app.app_context():
        from app.models.article import Article

        users = []
        for i in range(reporters + 1):
            u = User(email=f"c{i}@example.invalid", first_name="C", last_name=str(i), is_active=True)
            u.set_password("supersecret1")
            u.roles.append(Role.query.filter_by(name="member").first())
            db.session.add(u)
            users.append(u)
        db.session.flush()
        art = Article.query.filter_by(slug="a-story").one()
        c = Comment(article_id=art.id, user_id=users[0].id, body="Hello", status="published", held_reasons=[])
        db.session.add(c)
        save_comment_settings({"reportHideThreshold": reporters})
        db.session.commit()
        return c.id, [u.id for u in users[1:]]


def _race(app, fns):
    barrier, out = threading.Barrier(len(fns)), []

    def run(fn):
        with app.app_context():
            barrier.wait()
            try:
                out.append(fn())
            except svc.CommentError as exc:
                db.session.rollback()
                out.append(exc.code)
    threads = [threading.Thread(target=run, args=(f,)) for f in fns]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return out


def _report(cid, uid):
    return lambda: svc.report_comment(db.session.get(User, uid), db.session.get(Comment, cid), "spam")


def test_concurrent_reports_reaching_the_threshold_always_hide(app):
    cid, reporters = _setup(app, reporters=3)
    results = _race(app, [_report(cid, uid) for uid in reporters])
    assert sum(1 for r in results if isinstance(r, dict) and r["hidden"]) == 1
    with app.app_context():
        assert db.session.get(Comment, cid).status == "hidden"
        assert CommentReport.query.filter_by(comment_id=cid).count() == 3


def test_concurrent_duplicate_report_counts_once(app):
    cid, reporters = _setup(app, reporters=3)
    results = _race(app, [_report(cid, reporters[0]) for _ in range(3)])
    assert results.count("comment_already_reported") == 2
    with app.app_context():
        assert CommentReport.query.filter_by(comment_id=cid).count() == 1
        assert db.session.get(Comment, cid).status == "published"
