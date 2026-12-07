"""The ONE place WSF Learning program-CONTENT eligibility is decided —
reused by circle_only enrollment creation, the protected curriculum
endpoint, and lesson-progress mutation, so Circle logic is never
scattered across routes. WSF Circle entitlement itself always comes
from app/services/circle.py's has_circle_access() — never re-derived
here, and nothing here ever reads Member/Member.membership_type,
Community status, User role, Product, or Order.

free: public courses are open to everyone (no login needed); registration-
required free courses need any active account (no payment), and their
lessons are read through the learner's enrollment like circle_only.
circle_only: content requires has_circle_access(user). external/product:
no first-party protected content ever exists — always False, even if a
historical/stray enrollment row somehow exists.
"""
from app.services.circle import has_circle_access, has_lifetime_circle_access

CURRICULUM_ACCESS_REASONS = ("circle_required", "program_unavailable", "enrollment_withdrawn", "access_denied")


# Product types that are a pure digital wrapper for selling a WSF Learning
# program. "service"/"physical"/"other" (coaching, cohorts with delivery
# costs, merchandise, anything unclear) are never Lifetime-included.
LIFETIME_DIGITAL_PRODUCT_TYPES = ("digital", "downloadable")


def lifetime_forced_exclusion(program):
    """Categories WSF Lifetime can NEVER include, whatever the Studio
    override says: partner/third-party programs (a provider Organization),
    external-enrollment programs, and product programs not sold as a
    digital/downloadable Product (services, coaching, physical goods, or
    no Product at all). Returns a short reason code, or None."""
    if program.provider_organization_id is not None:
        return "partner"
    if program.access_type == "external":
        return "external"
    if program.access_type == "product":
        product = program.product
        if product is None or product.type not in LIFETIME_DIGITAL_PRODUCT_TYPES:
            return "not_digital"
    return None


def is_lifetime_eligible_program(program):
    """Whether WSF Lifetime includes this program. Precedence (highest
    first):
      1. Forced exclusion (lifetime_forced_exclusion): partner, external,
         non-digital product -> never included; the override cannot
         bypass it.
      2. free / circle_only -> always included. A free program is open to
         everyone and every Circle tier (Lifetime is the highest) unlocks
         circle_only, so an "excluded" override would contradict the
         Circle rule and is ignored here.
      3. product (WSF-owned digital) -> the Studio override decides:
         "excluded" -> not included; "default" or "included" -> included.
    Evaluated live on every request, so future eligible programs are
    included automatically with no per-member rows."""
    if lifetime_forced_exclusion(program) is not None:
        return False
    if program.access_type in ("free", "circle_only"):
        return True
    if program.access_type == "product":
        return getattr(program, "lifetime_access", "default") != "excluded"
    return False


def lifetime_unlocks_program(program, user):
    """True when an active Lifetime member may access this program's
    content without a purchase. Grants Learning access only — it never
    creates an Order or implies ownership of the linked Product."""
    return is_lifetime_eligible_program(program) and has_lifetime_circle_access(user)


def _has_course_purchase(user, program):
    from app.services.course_purchases import has_course_purchase

    return has_course_purchase(user, program)


def lessons_are_public(program):
    """A PUBLIC course: free and not registration-required. Its lessons
    are readable by anyone, signed in or not."""
    return program.access_type == "free" and not getattr(program, "registration_required", False)


def lesson_is_open_preview(lesson):
    """A free-preview lesson anyone may read: an explicit editor opt-in on
    a published, non-external course."""
    program = lesson.module.program if lesson is not None and lesson.module is not None else None
    return bool(
        lesson is not None and lesson.is_preview and program is not None
        and program.status == "published" and program.access_type != "external"
    )


def in_partner_revision(program):
    """Batch D3c: a partner-authored programme that WAS published and that
    staff have taken back to draft (withdrawn, possibly reopened for partner
    revisions). It is off the public catalogue and closed to new learners,
    but learners who already hold an ACTIVE enrollment keep opening it —
    their entitlement, progress and certificates must not depend on the
    revision cycle. Archived programmes and WSF-owned programmes
    (review_status NULL) keep the original rule: unpublished = unavailable."""
    return bool(
        program is not None and program.review_status is not None
        and program.status == "draft" and program.published_at is not None
        and program.archived_at is None
    )


def open_to_enrolled(program):
    """Published, or a partner programme under revision (see above). Only
    ever combined with an active enrollment + can_access_program_content."""
    return program.status == "published" or in_partner_revision(program)


def continuing_learner(program, user):
    """True when `user` may keep opening an unpublished programme under
    partner revision: an active enrollment AND current content eligibility
    (a refunded purchase still loses access)."""
    if not in_partner_revision(program) or not _account_ok(user):
        return False
    from app.models.learning_enrollment import LearningEnrollment

    enrollment = LearningEnrollment.query.filter_by(learning_program_id=program.id, user_id=user.id, status="active").first()
    return enrollment is not None and can_access_program_content(program, user)


def _account_ok(user):
    return bool(user) and user.is_active and not user.must_change_password


def can_access_program_content(program, user):
    """True iff `user` (may be None) is currently eligible for this
    program's protected curriculum/progress. The single rule reused by
    every call site listed in the module docstring.

    circle_only additionally requires the user to be active and NOT in a
    forced-password-change state — a temporary/reset-password account
    must never be reported (even as the public viewerCanAccess hint) as
    currently able to access Circle Learning content, matching the same
    guard app/auth/decorators.py's active_user_required enforces for the
    protected endpoints themselves.
    """
    if program.access_type == "free":
        # Public: anyone. Registration required: any active account (never
        # a payment); lessons then come through the learner's enrollment.
        return lessons_are_public(program) or _account_ok(user)
    if program.access_type == "circle_only":
        return (
            bool(user)
            and user.is_active
            and not user.must_change_password
            and has_circle_access(user)
        )
    if program.access_type == "product":
        # Monthly/Yearly Circle never unlocks a product program; an active
        # Lifetime member does, for an eligible WSF-owned digital program
        # (see is_lifetime_eligible_program) — same account guards as
        # circle_only above.
        # A standalone course purchase (app/services/course_purchases.py) is
        # its own entitlement; Lifetime is another. Either suffices, so a
        # refunded purchase never removes access Lifetime still grants.
        return (
            bool(user)
            and user.is_active
            and not user.must_change_password
            and (lifetime_unlocks_program(program, user) or _has_course_purchase(user, program))
        )
    # external: never internally accessible — no first-party protected
    # content exists for it.
    return False


def curriculum_access_state(enrollment, user):
    """Combines enrollment lifecycle + program availability + program-
    content eligibility into the one learner-facing state (spec section
    J/H) — returns (can_access_curriculum: bool, access_reason: str|None).
    Used by the owner enrollment payload and the protected curriculum/
    progress endpoints alike, so "why can't I see this" is always
    computed the same way. Content eligibility itself is always delegated
    to can_access_program_content() — never independently re-derived here
    — so the two can never disagree.
    """
    program = enrollment.learning_program
    if enrollment.status != "active":
        return False, "enrollment_withdrawn"
    if not open_to_enrolled(program):
        return False, "program_unavailable"
    if can_access_program_content(program, user):
        return True, None
    if program.access_type == "circle_only":
        return False, "circle_required"
    # free can never reach here (can_access_program_content is always
    # True for it); external/product — including a stray/historical
    # enrollment row, which should normally never exist (see enroll()'s
    # own rejection of both) — must never grant protected content.
    return False, "access_denied"


def program_circle_inclusion(program):
    """Display-only mirror of can_access_program_content(): circle_only
    content is granted by any active WSF Circle membership; an eligible
    product program by Lifetime only; free needs no membership; external
    is never unlocked by Circle.
    Returns {"included": bool, "scope": "all"|"lifetime"|None}."""
    if program.access_type == "circle_only":
        return {"included": True, "scope": "all"}
    if program.access_type == "product" and is_lifetime_eligible_program(program):
        return {"included": True, "scope": "lifetime"}
    return {"included": False, "scope": None}
