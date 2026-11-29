"""What a purchase entitles its owner to, beyond the purchase row itself.

Downloads (Resources) need nothing more: the active purchase IS the
entitlement. Courses (LearningPrograms) are wired in by the course
purchase flow (see after_claim / after_purchase below).
"""


def after_claim(user, order_numbers):
    """Called after guest purchases are claimed into `user`'s account."""
    from app.services.course_purchases import enrol_claimed_courses

    enrol_claimed_courses(user, order_numbers)
