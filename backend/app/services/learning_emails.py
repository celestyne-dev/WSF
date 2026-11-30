"""Transactional learning emails (Learning Phase 9): enrollment, course
completion, certificate ready.

- Sent through the existing email service as TRANSACTIONAL (they answer
  something the learner did); never marketing, and no new provider.
- Called only AFTER the learning change has been committed. A delivery
  failure is logged and never rolls back an enrollment, a completion or a
  certificate.
- Completion and certificate-ready emails are sent at most once per
  enrollment / certificate. An audit-log marker records each send, so
  un-completing and re-completing a course doesn't send a second email.
- Links go to the course, My Learning or the certificate's public
  verification page. Assessment questions and answers are never included.
"""
from html import escape

from flask import current_app

from app.services.email import TRANSACTIONAL, send_email


def _urls(program):
    base = current_app.config["FRONTEND_URL"].rstrip("/")
    return base, f"{base}/learning/{program.slug}", f"{base}/account/learning"


def _already_sent(action, entity_type, entity_id):
    from app.models.audit import AuditLog

    return AuditLog.query.filter_by(action=action, entity_type=entity_type, entity_id=str(entity_id)).first() is not None


def _mark_sent(user, action, entity_type, entity_id):
    from app.extensions import db
    from app.services.audit import log_action

    log_action(user, action, entity_type, entity_id)
    db.session.commit()


def _send(user, subject, text_body, html_body, failure_context):
    if not send_email(to=user.email, subject=subject, text_body=text_body, html_body=html_body, category=TRANSACTIONAL):
        current_app.logger.error("Learning email delivery failed (%s) for user_id=%s.", failure_context, user.id)
        return False
    return True


def send_enrollment_confirmation(user, program):
    _base, course_url, my_learning = _urls(program)
    title = program.title
    text = (f"You're enrolled in {title} with Women Shaping Futures.\n\n"
            f"Start or continue the course:\n{course_url}\n\n"
            f"Track your progress any time in My Learning:\n{my_learning}\n")
    html = (f"<p>You're enrolled in <strong>{escape(title)}</strong> with Women Shaping Futures.</p>"
            f'<p><a href="{escape(course_url)}">Start or continue the course</a></p>'
            f'<p><a href="{escape(my_learning)}">View it in My Learning</a></p>')
    return _send(user, f"You're enrolled: {title}", text, html, f"enrollment program_id={program.id}")


def send_completion_once(enrollment):
    """Course completed: once per enrollment, with the certificate's
    verification link when one was issued in the same step."""
    from app.services.learning_certificates import active_certificate_for, certificate_pending_verification

    action = "learning.completion_email_sent"
    if enrollment.completed_at is None or _already_sent(action, "LearningEnrollment", enrollment.id):
        return False
    program, user = enrollment.learning_program, enrollment.user
    base, course_url, my_learning = _urls(program)
    certificate = active_certificate_for(enrollment)
    lines = [f"Congratulations — you've completed {program.title} with Women Shaping Futures.", ""]
    html = [f"<p>Congratulations — you've completed <strong>{escape(program.title)}</strong> with Women Shaping Futures.</p>"]
    if certificate is not None:
        verify = f"{base}/certificates/verify/{certificate.public_id}"
        lines += [f"Your {certificate.certificate_title} ({certificate.certificate_number}) is ready to download in My Learning:",
                  my_learning, "", f"Anyone can confirm it at:\n{verify}"]
        html += [f"<p>Your {escape(certificate.certificate_title)} ({escape(certificate.certificate_number)}) is ready.</p>",
                 f'<p><a href="{escape(my_learning)}">Download it from My Learning</a> · '
                 f'<a href="{escape(verify)}">Public verification page</a></p>']
    elif certificate_pending_verification(enrollment):
        lines += ["Confirm your email address to receive your certificate. It will appear in My Learning:", my_learning]
        html += [f'<p>Confirm your email address to receive your certificate. It will appear in <a href="{escape(my_learning)}">My Learning</a>.</p>']
    else:
        lines += ["Review the course any time:", course_url]
        html += [f'<p><a href="{escape(course_url)}">Review the course</a></p>']
    if _send(user, f"Course complete: {program.title}", "\n".join(lines) + "\n", "".join(html), f"completion enrollment_id={enrollment.id}"):
        _mark_sent(user, action, "LearningEnrollment", enrollment.id)
        return True
    return False


def send_certificate_ready_once(certificate):
    """A certificate issued later (after the learner verified their email)."""
    action = "learning.certificate_email_sent"
    if _already_sent(action, "LearningCertificate", certificate.id):
        return False
    enrollment = certificate.enrollment
    user, program = enrollment.user, enrollment.learning_program
    base, _course_url, my_learning = _urls(program)
    verify = f"{base}/certificates/verify/{certificate.public_id}"
    text = (f"Your {certificate.certificate_title} for {certificate.program_title} ({certificate.certificate_number}) is ready.\n\n"
            f"Download it from My Learning:\n{my_learning}\n\nPublic verification page:\n{verify}\n")
    html = (f"<p>Your {escape(certificate.certificate_title)} for <strong>{escape(certificate.program_title)}</strong> "
            f"({escape(certificate.certificate_number)}) is ready.</p>"
            f'<p><a href="{escape(my_learning)}">Download it from My Learning</a> · <a href="{escape(verify)}">Public verification page</a></p>')
    if _send(user, f"Your certificate is ready: {certificate.program_title}", text, html, f"certificate id={certificate.id}"):
        _mark_sent(user, action, "LearningCertificate", certificate.id)
        return True
    return False


def safely(fn, *args):
    """Run an email step without ever letting it break the request."""
    try:
        return fn(*args)
    except Exception:  # pragma: no cover - defensive
        from app.extensions import db

        db.session.rollback()
        current_app.logger.exception("Learning email step %s failed.", getattr(fn, "__name__", fn))
        return False
