"""Learning expansion Phase 7: what completing a course requires, and
optional sequential unlocking.

Completion rules (program.completion_rules; NULL = the original rule):

    requireAllLessons          every current lesson marked complete (default on)
    requireLessonQuizzes       every REQUIRED lesson quiz passed
    requireModuleAssessments   every REQUIRED module assessment passed
    requireAssignmentsSubmitted every REQUIRED assignment submitted
    requireAssignmentsPassed   every REQUIRED assignment passed by a reviewer

The final assessment keeps its own switch (final_assessment_required),
exactly as before. Lessons are only ever completed by the learner's own
"Mark complete"; opening a page or playing media never completes anything.

Existing learners: a rule change never touches completed enrollments
(completion and certificates are never taken back). For unfinished
learners Studio chooses explicitly:
    "new_learners" (default)  unfinished learners keep the rules they had
                              (frozen on their enrollment)
    "unfinished_learners"     unfinished learners move to the new rules

Sequential unlocking (program.sequential_unlock; "off" by default):
    "lessons"   a lesson opens once every earlier lesson is complete
    "modules"   a module's lessons open once every lesson of the earlier
                modules is complete (and their required module assessments
                are passed when the course requires module assessments)
Completed lessons and free-preview lessons always stay open; Studio is
never locked out. Enforced by the server for lesson content, completion,
materials and audio, quizzes and assignments.
"""
RULE_KEYS = ("requireAllLessons", "requireLessonQuizzes", "requireModuleAssessments",
             "requireAssignmentsSubmitted", "requireAssignmentsPassed")
LEGACY_RULES = {"requireAllLessons": True, "requireLessonQuizzes": False, "requireModuleAssessments": False,
                "requireAssignmentsSubmitted": False, "requireAssignmentsPassed": False}
UNLOCK_MODES = ("off", "lessons", "modules")
APPLY_MODES = ("new_learners", "unfinished_learners")


def sanitize_rules(raw):
    if not isinstance(raw, dict):
        return None
    rules = {key: raw.get(key) is True for key in RULE_KEYS}
    if "requireAllLessons" not in raw:
        rules["requireAllLessons"] = True
    if rules["requireAssignmentsPassed"]:
        rules["requireAssignmentsSubmitted"] = True
    return rules


def program_rules(program):
    return sanitize_rules(program.completion_rules) or dict(LEGACY_RULES)


def effective_rules(enrollment):
    frozen = sanitize_rules(enrollment.completion_rules)
    return frozen or program_rules(enrollment.learning_program)


def change_program_rules(program, new_rules, apply_to="new_learners"):
    """Sets the course's rules. Completed learners are never affected; for
    unfinished learners the caller's explicit choice decides. Returns the
    number of unfinished learners kept on their earlier rules."""
    from app.models.learning_enrollment import LearningEnrollment

    if apply_to not in APPLY_MODES:
        apply_to = "new_learners"
    previous = program_rules(program)
    new = sanitize_rules(new_rules) if new_rules is not None else None
    if (new or LEGACY_RULES) == previous:
        program.completion_rules = new
        return 0
    unfinished = LearningEnrollment.query.filter(
        LearningEnrollment.learning_program_id == program.id, LearningEnrollment.completed_at.is_(None))
    kept = 0
    if apply_to == "new_learners":
        for enrollment in unfinished.filter(LearningEnrollment.completion_rules.is_(None)).all():
            enrollment.completion_rules = previous
            kept += 1
    else:
        unfinished.update({LearningEnrollment.completion_rules: None}, synchronize_session=False)
    program.completion_rules = new
    return kept


# --- requirement checklist -------------------------------------------------------------


def requirement_status(enrollment, summary=None, assessment_states=None, assignment_states=None):
    """[{key, label, met, detail}] for everything this learner's completion
    needs, in the order a learner meets them."""
    from app.services.learning_enrollments import progress_summary

    program = enrollment.learning_program
    rules = effective_rules(enrollment)
    summary = summary or progress_summary(enrollment, program)
    items = []
    if rules["requireAllLessons"]:
        done, total = summary["completed_lessons"], summary["total_lessons"]
        items.append({"key": "lessons", "label": "Complete every lesson", "met": total > 0 and done >= total,
                      "detail": f"{done} of {total} lessons complete"})
    needs_assessments = rules["requireLessonQuizzes"] or rules["requireModuleAssessments"] or (
        program.final_assessment_required and program.final_assessment)
    if needs_assessments:
        if assessment_states is None:
            from app.services.learning_enrollments import assessment_states as load_states

            assessment_states = load_states(enrollment)
        for state in assessment_states:
            if state["scope"] == "lesson" and rules["requireLessonQuizzes"] and state["required"]:
                items.append({"key": f"quiz:{state['lessonId']}", "label": f"Pass “{state['title']}”", "met": state["passed"],
                              "detail": f"pass mark {state['passingScore']}%"})
            elif state["scope"] == "module" and rules["requireModuleAssessments"] and state["required"]:
                items.append({"key": f"module:{state['moduleId']}", "label": f"Pass “{state['title']}”", "met": state["passed"],
                              "detail": f"pass mark {state['passingScore']}%"})
            elif state["scope"] == "final" and program.final_assessment_required:
                items.append({"key": "final", "label": f"Pass “{state['title']}”", "met": state["passed"],
                              "detail": f"pass mark {state['passingScore']}%"})
    if rules["requireAssignmentsSubmitted"] or rules["requireAssignmentsPassed"]:
        from app.services.learning_assignments import assignment_states as load_assignments

        for state in (assignment_states if assignment_states is not None else load_assignments(enrollment)):
            if not state["required"]:
                continue
            if rules["requireAssignmentsPassed"]:
                items.append({"key": f"assignment:{state['lessonId']}:{state['key']}", "label": f"Pass “{state['title']}”",
                              "met": state["passed"], "detail": state["statusLabel"]})
            else:
                items.append({"key": f"assignment:{state['lessonId']}:{state['key']}", "label": f"Submit “{state['title']}”",
                              "met": state["submitted"], "detail": state["statusLabel"]})
    return items


def requirements_met(enrollment, summary=None):
    items = requirement_status(enrollment, summary)
    # The original rule also needed at least one lesson; keep that.
    if summary is not None and summary["total_lessons"] == 0:
        return False
    return bool(items) and all(item["met"] for item in items)


# --- sequential unlocking --------------------------------------------------------------


def unlock_mode(program):
    return program.sequential_unlock if program.sequential_unlock in UNLOCK_MODES else "off"


def locked_lessons(enrollment, completed_ids=None, assessment_states=None):
    """{lesson_id: blocking lesson title or reason} for this learner."""
    program = enrollment.learning_program
    mode = unlock_mode(program)
    if mode == "off":
        return {}
    done = set(completed_ids if completed_ids is not None else (p.lesson_id for p in enrollment.lesson_progress))
    locked = {}
    if mode == "lessons":
        blocker = None
        for module in program.modules:
            for lesson in module.lessons:
                if blocker is not None and lesson.id not in done and not lesson.is_preview:
                    locked[lesson.id] = f"Complete “{blocker}” first."
                if blocker is None and lesson.id not in done:
                    blocker = lesson.title
        return locked
    rules = effective_rules(enrollment)
    module_passed = {}
    if rules["requireModuleAssessments"]:
        if assessment_states is None:
            from app.services.learning_enrollments import assessment_states as load_states

            assessment_states = load_states(enrollment)
        module_passed = {s["moduleId"]: s["passed"] for s in assessment_states if s["scope"] == "module" and s["required"]}
    blocker = None
    for module in program.modules:
        if blocker is not None:
            for lesson in module.lessons:
                if lesson.id not in done and not lesson.is_preview:
                    locked[lesson.id] = blocker
        if blocker is None:
            if any(lesson.id not in done for lesson in module.lessons):
                blocker = f"Complete the module “{module.title}” first."
            elif module_passed.get(module.id) is False:
                blocker = f"Pass the assessment for “{module.title}” first."
    return locked


def lesson_lock_reason(enrollment, lesson):
    if enrollment is None or lesson is None:
        return None
    return locked_lessons(enrollment).get(lesson.id)


def apply_locks_to_modules(enrollment, modules_payload):
    """Marks locked lessons in a dumped curriculum and removes their bodies."""
    locks = locked_lessons(enrollment)
    if not locks:
        return modules_payload
    for module in modules_payload:
        for lesson in module.get("lessons") or []:
            reason = locks.get(lesson.get("id"))
            if reason:
                for key in ("content", "external_url", "embed_url", "transcript", "captions_url", "article", "resource"):
                    lesson.pop(key, None)
                lesson["locked"] = True
                lesson["locked_reason"] = reason
    return modules_payload
