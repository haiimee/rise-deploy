import json
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Max, Q
from django.urls import reverse
from django.utils import timezone

from .ml.features import FEATURE_COLUMNS
from .models import (
    AcademicRecord,
    ActivitySubmission,
    AttendanceRecord,
    ClassActivity,
    Intervention,
    RiskPrediction,
    Student,
    SystemSetting,
)

SETTING_KEYS = {
    "risk_threshold_high": (
        "risk_threshold_high",
        "Probability at or above this is labelled HIGH risk (0.00 - 1.00)",
    ),
    "risk_threshold_moderate": (
        "risk_threshold_moderate",
        "Probability at or above this (below HIGH) is labelled MODERATE risk (0.00 - 1.00)",
    ),
    "attendance_warning": (
        "attendance_warning",
        "Attendance rate (%) below this triggers an alert for a student",
    ),
    "late_grace_days": (
        "late_grace_days",
        "Days after the due date that still count as on time (0 - 30)",
    ),
}


def get_setting(key, default=""):
    row = SystemSetting.objects.filter(key=key).first()
    if row is None or not row.value:
        return default
    return row.value


def ensure_settings():
    """Seed default settings rows if missing. Idempotent."""
    created = 0
    for key, (label, description) in SETTING_KEYS.items():
        defaults = {
            "risk_threshold_high": "0.70",
            "risk_threshold_moderate": "0.40",
            "attendance_warning": "80",
            "late_grace_days": "0",
        }
        value = defaults.get(key, "")
        if not SystemSetting.objects.filter(key=key).exists():
            SystemSetting.objects.create(key=key, value=value, description=description)
            created += 1
    return created


def notify_user(user, kind, title, message="", link="", student=None):
    from .models import Notification

    if user is None:
        return None
    return Notification.objects.create(
        user=user,
        kind=kind,
        student=student,
        title=title[:150],
        message=message[:500],
        link=link[:200],
    )


def notify_role(role, kind, title, message="", link="", student=None):
    """Send a notification to every active user of a given role."""
    from accounts.models import User

    created = []
    for user in User.objects.filter(role=role, is_active=True):
        created.append(notify_user(user, kind, title, message, link, student))
    return created


def notify_staff_students(kind, title, message="", link=""):
    """Notify teachers, guidance, and admins about a student-related event."""
    from accounts.models import User

    roles = (User.Role.TEACHER, User.Role.GUIDANCE, User.Role.ADMIN)
    users = User.objects.filter(role__in=roles, is_active=True)
    return [notify_user(u, kind, title, message, link) for u in users]


def notify_activity_created(activity, students):
    """Notify linked student and guardian accounts about a new activity."""
    from accounts.models import User
    from .models import Notification

    recipients = {}
    for student in students:
        if student.user_id:
            recipients.setdefault(student.user_id, (student.user, student))
        for guardian in student.guardians.select_related("user"):
            recipients.setdefault(guardian.user_id, (guardian.user, student))

    created = []
    for user, student in recipients.values():
        if user.role == User.Role.STUDENT:
            link = reverse("student_dashboard")
        else:
            link = reverse("student_detail", kwargs={"pk": student.pk})
        created.append(
            notify_user(
                user,
                Notification.Kind.ACTIVITY,
                f"New activity: {activity.title}",
                f"{activity.subject} · due {activity.due_date.strftime('%b %d, %Y')}",
                link=link,
                student=student,
            )
        )
    return created


def unread_notification_count(user):
    from .models import Notification

    if user is None or not user.is_authenticated:
        return 0
    return Notification.objects.filter(user=user, is_read=False).count()


def latest_predictions(scope=None):
    """Latest prediction per student, optionally limited to a student queryset."""
    return _latest_predictions_for(scope, ("student_id",))


def latest_predictions_by_term(scope=None):
    """Latest prediction per student, school year, and term."""
    return _latest_predictions_for(scope, ("student_id", "school_year", "term"))


def _latest_predictions_for(scope, fields):
    predictions = RiskPrediction.objects.all()
    if scope is not None:
        predictions = predictions.filter(student_id__in=scope.values("pk"))
    latest_ids = (
        predictions.values(*fields)
        .annotate(max_id=Max("id"))
        .values("max_id")
    )
    return RiskPrediction.objects.filter(id__in=latest_ids)


def risk_totals(scope=None):
    queryset = latest_predictions(scope)
    totals = {"LOW": 0, "MODERATE": 0, "HIGH": 0}
    for row in queryset.values("risk_level"):
        totals[row["risk_level"]] += 1
    return totals


def risk_by_strand(scope=None):
    rows = (
        latest_predictions(scope)
        .filter(risk_level="HIGH")
        .values("student__strand")
        .annotate(high_count=Count("id"))
        .order_by("-high_count")
    )
    return rows


def strand_risk_summary(scope=None):
    rows = latest_predictions(scope).values("student__strand").annotate(
        high=Count("id", filter=Q(risk_level="HIGH")),
        moderate=Count("id", filter=Q(risk_level="MODERATE")),
        low=Count("id", filter=Q(risk_level="LOW")),
        total=Count("id"),
    ).order_by("-total")
    data = {row["student__strand"]: row for row in rows}
    overview = []
    for value, label in Student.Strand.choices:
        row = data.get(value)
        if row is None:
            continue
        total = row["total"] or 1
        overview.append(
            {
                "strand": value,
                "label": label,
                "low": row["low"],
                "moderate": row["moderate"],
                "high": row["high"],
                "total": row["total"],
                "low_pct": round(row["low"] / total * 100, 1),
                "moderate_pct": round(row["moderate"] / total * 100, 1),
                "high_pct": round(row["high"] / total * 100, 1),
                "at_risk_rate": round((row["high"] + row["moderate"]) / total * 100, 1),
            }
        )
    return overview


def intervention_outcome_summary(scope=None, status=None):
    rows = intervention_effectiveness(scope, status)
    improved = sum(1 for r in rows if r["improved"])
    declined = len(rows) - improved
    avoided_decline = sum(
        1
        for r in rows
        if r["improved"] and r["before_level"] in ("HIGH", "MODERATE")
        and r["after_level"] != r["before_level"]
    )
    return {
        "tracked": len(rows),
        "improved": improved,
        "declined": declined,
        "avoided_decline": avoided_decline,
    }


def risk_interpretation(totals, scope_label="students"):
    """Turn LOW/MODERATE/HIGH counts into a reading and teacher actions."""
    total = sum(totals.values())
    if not total:
        return {
            "tone": "neutral",
            "headline": "No risk predictions yet.",
            "detail": (
                "Run a prediction so this chart can show how many students are "
                "LOW, MODERATE, or HIGH risk."
            ),
            "actions": ["Run predictions to generate the current risk levels."],
        }

    high = totals["HIGH"]
    moderate = totals["MODERATE"]
    low = totals["LOW"]
    percent = lambda count: round(count / total * 100, 1)
    detail = (
        f"{moderate} ({percent(moderate)}%) are MODERATE risk and "
        f"{low} ({percent(low)}%) are LOW risk out of {total} predicted "
        f"{scope_label}."
    )
    if high:
        return {
            "tone": "high",
            "headline": (
                f"{high} ({percent(high)}%) of {scope_label} are HIGH risk."
            ),
            "detail": detail,
            "actions": [
                f"Meet the {high} HIGH-risk students first and record an intervention for each one.",
                f"Give the {moderate} MODERATE-risk students targeted support and recheck them after two weeks.",
                f"Continue routine monitoring of the {low} LOW-risk students.",
            ],
        }
    if moderate:
        return {
            "tone": "moderate",
            "headline": (
                f"No HIGH-risk {scope_label}; {moderate} ({percent(moderate)}%) are MODERATE risk."
            ),
            "detail": detail,
            "actions": [
                f"Start early support for the {moderate} MODERATE-risk students before they worsen.",
                "Check attendance, homework completion, and grades weekly.",
                "Keep the LOW-risk students on routine monitoring.",
            ],
        }
    return {
        "tone": "low",
        "headline": f"All {total} predicted {scope_label} are LOW risk.",
        "detail": "No HIGH or MODERATE risk students appear in the latest prediction run.",
        "actions": [
            "Maintain regular attendance and homework checks.",
            "Re-run predictions after each grading period to catch new cases early.",
        ],
    }


def group_risk_interpretation(rows, label_field, group_label="group"):
    """Interpret a strand/section table where each row has high/moderate/low."""
    if not rows:
        return {
            "tone": "neutral",
            "headline": f"No {group_label} risk data yet.",
            "detail": "Predictions grouped by this category will appear here.",
            "actions": ["Run predictions to populate this chart."],
        }
    key = lambda row: (
        row.get("high", 0) + row.get("moderate", 0),
        row.get("at_risk_rate", row.get("high_rate", 0)),
    )
    top = max(rows, key=key)
    name = top.get("label") or top.get(label_field) or "This group"
    high, moderate, low = (
        top.get("high", 0),
        top.get("moderate", 0),
        top.get("low", 0),
    )
    at_risk = high + moderate
    tone = "high" if high else ("moderate" if moderate else "low")
    return {
        "tone": tone,
        "headline": (
            f"{name} has the most at-risk students: {at_risk} of {top.get('total', 0)}."
        ),
        "detail": (
            f"In this {group_label}, {high} are HIGH, {moderate} are MODERATE, "
            f"and {low} are LOW risk. Compare it with the other rows above."
        ),
        "actions": [
            f"Focus the next intervention batch on {name}.",
            "Review the attendance and grades of its HIGH-risk students first.",
            "Assign tutors or peer support to its MODERATE-risk students.",
        ],
    }


def subject_interpretation(row):
    """Interpret the subject with the most students at risk."""
    if not row:
        return {
            "tone": "neutral",
            "headline": "No subject risk data yet.",
            "detail": "Add grades and run predictions to identify the weakest subject.",
            "actions": ["Record grades, then run predictions."],
        }
    grade_note = (
        "The average is below the passing mark of 75."
        if row["avg_grade"] < 75
        else "The average is at or above the passing mark of 75."
    )
    return {
        "tone": "high" if row["high_count"] else "moderate",
        "headline": (
            f"{row['subject']} has the most students at risk: "
            f"{row['at_risk_count']} of {row['student_count']}."
        ),
        "detail": (
            f"{row['high_count']} are HIGH and {row['moderate_count']} are "
            f"MODERATE risk in this subject. Its average grade is "
            f"{row['avg_grade']}. {grade_note}"
        ),
        "actions": [
            "Open the subject overview and start with the HIGH-risk students listed there.",
            "Reteach the lowest-scoring topics and give a short weekly check.",
            "Escalate students who stay at risk after the next prediction run.",
        ],
    }


def outcome_interpretation(outcomes):
    """Interpret intervention effectiveness numbers."""
    tracked = outcomes.get("tracked", 0)
    if not tracked:
        return {
            "tone": "neutral",
            "headline": "No interventions with before/after predictions yet.",
            "detail": "Record an intervention, then run a new prediction to see its effect.",
            "actions": ["Record interventions for at-risk students and re-run predictions."],
        }
    improved = outcomes.get("improved", 0)
    declined = outcomes.get("declined", 0)
    tone = "low" if improved >= declined else "high"
    return {
        "tone": tone,
        "headline": (
            f"{improved} of {tracked} tracked interventions lowered risk; "
            f"{declined} did not."
        ),
        "detail": (
            f"{outcomes.get('avoided_decline', 0)} intervention(s) helped a "
            "HIGH or MODERATE student move to a lower risk level."
        ),
        "actions": [
            "Continue the approach used for students whose risk improved.",
            "Review the cases where risk increased and adjust the intervention.",
            "Keep recording interventions so effectiveness stays measurable.",
        ],
    }


def watchlist_interpretation(predictions):
    count = len(predictions)
    if not count:
        return {
            "tone": "low",
            "headline": "No HIGH-risk students in the latest run.",
            "detail": "The watchlist is empty for the current prediction.",
            "actions": ["Keep monitoring MODERATE-risk students for early signs."],
        }
    return {
        "tone": "high",
        "headline": f"{count} HIGH-risk student(s) need immediate attention.",
        "detail": (
            "These students have the highest risk scores in the latest prediction run."
        ),
        "actions": [
            "Open each student's record and assign a specific intervention.",
            "Contact the guardian of each HIGH-risk student.",
        ],
    }


def risk_trend_points(student, limit=10):
    predictions = list(
        student.risk_predictions.order_by("predicted_at")[:limit]
    )
    if not predictions:
        return None
    return [{"score": p.risk_score, "level": p.risk_level} for p in predictions]


def section_risk_summary(scope=None):
    rows = (
        latest_predictions(scope)
        .select_related("student")
        .values("student__strand", "student__section", "student__grade_level")
        .annotate(
            total=Count("id"),
            high=Count("id", filter=Q(risk_level="HIGH")),
            moderate=Count("id", filter=Q(risk_level="MODERATE")),
            low=Count("id", filter=Q(risk_level="LOW")),
        )
        .order_by("-high", "-moderate", "student__strand", "student__section")
    )
    enriched = []
    for row in rows:
        at_risk = row["high"] + row["moderate"]
        row["at_risk_rate"] = (
            round(at_risk / row["total"] * 100, 1) if row["total"] else 0
        )
        row["high_rate"] = (
            round(row["high"] / row["total"] * 100, 1) if row["total"] else 0
        )
        enriched.append(row)
    return enriched


def subject_risk_rows(scope=None):
    """Risk breakdown per subject.

    Each student gets one final level per subject: the prediction attached to
    their most recent graded term in that subject. "At risk" means HIGH or
    MODERATE, consistent with the at-risk rate used for strands and sections.
    """
    latest_by_key = {
        (row["student_id"], row["school_year"], row["term"]): row["risk_level"]
        for row in latest_predictions_by_term(scope).values(
            "student_id", "school_year", "term", "risk_level"
        )
    }

    records = AcademicRecord.objects.all()
    if scope is not None:
        records = records.filter(student_id__in=scope.values("pk"))

    buckets = {}
    # Track the latest graded term so one student is never counted in two
    # risk bands for the same subject.
    final_levels = {}
    for row in records.order_by("school_year", "term", "id").values(
        "id", "subject", "student_id", "school_year", "term", "grade"
    ):
        bucket = buckets.setdefault(
            row["subject"],
            {"students": set(), "grades": []},
        )
        bucket["students"].add(row["student_id"])
        bucket["grades"].append(float(row["grade"]))

        level = latest_by_key.get(
            (row["student_id"], row["school_year"], row["term"])
        )
        if not level:
            continue
        key = (row["subject"], row["student_id"])
        order = (row["school_year"] or "", row["term"] or "", row["id"] or 0)
        if key not in final_levels or order > final_levels[key][0]:
            final_levels[key] = (order, level)

    levels_by_subject = {}
    for (subject, student_id), (_, level) in final_levels.items():
        levels_by_subject.setdefault(subject, {})[student_id] = level

    rows = []
    for subject, bucket in buckets.items():
        levels = levels_by_subject.get(subject, {})
        high = {sid for sid, level in levels.items() if level == "HIGH"}
        moderate = {sid for sid, level in levels.items() if level == "MODERATE"}
        low = {sid for sid, level in levels.items() if level == "LOW"}
        at_risk = high | moderate
        student_count = len(bucket["students"])
        at_risk_count = len(at_risk)
        rows.append(
            {
                "subject": subject,
                "student_count": student_count,
                "at_risk_count": at_risk_count,
                "high_count": len(high),
                "moderate_count": len(moderate),
                "low_count": len(low),
                "avg_grade": round(
                    sum(bucket["grades"]) / len(bucket["grades"]), 2
                ),
                "at_risk_rate": round(at_risk_count / student_count * 100, 1)
                if student_count
                else 0.0,
                "levels_by_student": levels,
            }
        )
    return rows


def weakest_subjects(limit=5, scope=None):
    """Subjects ordered by the number of students at risk (HIGH + MODERATE)."""
    rows = subject_risk_rows(scope)
    rows.sort(
        key=lambda row: (
            -row["at_risk_count"],
            -row["high_count"],
            row["avg_grade"],
            row["subject"],
        )
    )
    return rows[:limit]


def teacher_subject_rows(user, scope=None):
    """Subjects linked to a teacher, with the evidence available today.

    RISE has no dedicated teaching-load table yet, so this combines the two
    signals that identify a teacher's subjects: activities they created and
    grade records for students assigned to them. Rows with their own
    activities are listed first; grade-only rows are marked ``has_grades`` so
    the UI can describe them honestly.
    """
    rows = {}
    for subject_row in subject_risk_rows(scope):
        rows[subject_row["subject"]] = {
            **subject_row,
            "activity_count": 0,
            "sections": [],
            "has_grades": True,
        }

    activities = ClassActivity.objects.filter(created_by=user)
    activity_totals = (
        activities.values("subject")
        .annotate(activity_count=Count("id"))
        .order_by("subject")
    )
    for activity_row in activity_totals:
        subject = activity_row["subject"]
        entry = rows.setdefault(
            subject,
            {
                "subject": subject,
                "student_count": 0,
                "at_risk_count": 0,
                "high_count": 0,
                "moderate_count": 0,
                "low_count": 0,
                "avg_grade": None,
                "at_risk_rate": 0.0,
                "levels_by_student": {},
                "activity_count": 0,
                "sections": [],
                "has_grades": False,
            },
        )
        entry["activity_count"] = activity_row["activity_count"]

    section_rows = (
        activities.order_by(
            "subject", "school_year", "grade_level", "strand", "section"
        )
        .values("subject", "school_year", "grade_level", "strand", "section")
        .distinct()
    )
    for section_row in section_rows:
        entry = rows.get(section_row["subject"])
        if entry is None:
            continue
        label = (
            f"Grade {section_row['grade_level']} {section_row['strand']}"
            f" · {section_row['section']}"
        )
        if label not in entry["sections"]:
            entry["sections"].append(label)

    result = list(rows.values())
    result.sort(
        key=lambda row: (
            -row["activity_count"],
            -row["at_risk_count"],
            row["subject"].lower(),
        )
    )
    return result


def subject_overview(subject, scope=None):
    """Detailed overview and intervention plan for one subject."""
    wanted = next(
        (row for row in subject_risk_rows(scope) if row["subject"] == subject),
        None,
    )
    if wanted is None:
        return None

    latest = {
        pred["student_id"]: pred
        for pred in latest_predictions(scope).values(
            "student_id", "risk_level", "risk_score", "school_year", "term"
        )
    }
    records = AcademicRecord.objects.filter(subject=subject).select_related(
        "student"
    )
    if scope is not None:
        records = records.filter(student_id__in=scope.values("pk"))

    grades_by_student = {}
    for record in records.order_by("school_year", "term"):
        grades_by_student.setdefault(record.student_id, []).append(
            (record.student, float(record.grade))
        )

    students = []
    for student_id, entries in grades_by_student.items():
        student, grades = entries[0][0], [grade for _, grade in entries]
        prediction = latest.get(student_id)
        level = wanted["levels_by_student"].get(student_id)
        students.append(
            {
                "student": student,
                "prediction": prediction,
                "risk_level": level,
                "average_grade": round(sum(grades) / len(grades), 2),
                "failing_grades": sum(1 for grade in grades if grade < 75),
            }
        )
    students.sort(
        key=lambda row: (
            {"HIGH": 0, "MODERATE": 1, "LOW": 2, None: 3}.get(
                row["risk_level"], 3
            ),
            row["average_grade"],
            row["student"].last_name,
        )
    )

    total = wanted["student_count"] or 1
    risk_bars = [
        {
            "level": level,
            "count": count,
            "width": round(count / total * 100, 1),
            "color": {
                "LOW": "#2e9e5b",
                "MODERATE": "#e6a023",
                "HIGH": "#c0392b",
            }[level],
        }
        for level, count in (
            ("HIGH", wanted["high_count"]),
            ("MODERATE", wanted["moderate_count"]),
            ("LOW", wanted["low_count"]),
        )
    ]

    return {
        **wanted,
        "students": students,
        "risk_bars": risk_bars,
        "failing_count": sum(1 for row in students if row["failing_grades"]),
        "intervention_plan": subject_intervention_plan(wanted),
        "interpretation": subject_interpretation(wanted),
    }


def subject_intervention_plan(row):
    """Concrete actions for the teacher/adviser handling this subject."""
    actions = [
        {
            "title": "Reteach the lowest-scoring topics",
            "detail": (
                f"Start with the topics where students in {row['subject']} lost "
                "the most marks. Use a short diagnostic, then reteach in small groups."
            ),
            "owner": "Subject teacher",
            "when": "This week",
        },
        {
            "title": "Weekly progress checks",
            "detail": (
                "Give a short exit ticket or quiz every week and record who is "
                "still below the passing grade of 75."
            ),
            "owner": "Subject teacher",
            "when": "Weekly",
        },
    ]
    if row["high_count"]:
        actions.append(
            {
                "title": "Prioritize HIGH-risk students",
                "detail": (
                    f"Meet individually with the {row['high_count']} HIGH-risk "
                    "student(s), arrange academic tutoring, and inform their guardian."
                ),
                "owner": "Teacher + guidance/adviser",
                "when": "Within 3 school days",
            }
        )
    if row["moderate_count"]:
        actions.append(
            {
                "title": "Support MODERATE-risk students",
                "detail": (
                    f"Place the {row['moderate_count']} MODERATE-risk student(s) in "
                    "a support group with peer tutoring and close monitoring."
                ),
                "owner": "Subject teacher",
                "when": "Within 1 week",
            }
        )
    actions.append(
        {
            "title": "Review impact after the next prediction run",
            "detail": (
                "Compare the risk levels again after interventions. Escalate students "
                "who remain HIGH risk to the guidance office."
            ),
            "owner": "Adviser / guidance",
            "when": "After next prediction run",
        }
    )
    return actions


def intervention_effectiveness(scope=None, status=None):
    results = []
    interventions = Intervention.objects.select_related("student")
    if scope is not None:
        interventions = interventions.filter(student_id__in=scope.values("pk"))
    if status:
        interventions = interventions.filter(status=status)
    for intervention in interventions.order_by("start_date"):
        boundary = timezone.make_aware(
            datetime.combine(intervention.start_date, time.min),
            timezone.get_current_timezone(),
        )
        before = (
            intervention.student.risk_predictions.filter(
                predicted_at__lte=boundary
            )
            .order_by("-predicted_at")
            .first()
        )
        after = (
            intervention.student.risk_predictions.filter(
                predicted_at__gt=boundary
            )
            .order_by("-predicted_at")
            .first()
        )
        if before and after:
            change = float(after.risk_score) - float(before.risk_score)
            results.append(
                {
                    "intervention": intervention,
                    "before_score": before.risk_score,
                    "after_score": after.risk_score,
                    "before_level": before.risk_level,
                    "after_level": after.risk_level,
                    "change": change,
                    "change_amount": abs(change),
                    "improved": change < 0,
                }
            )
    return results


def grade_trend_points(student):
    records = list(
        student.academic_records.exclude(term="")
        .order_by("school_year", "term", "subject")
    )
    if not records:
        return None
    terms = []
    for record in records:
        label = f"{record.school_year} {record.term}"
        if label not in terms:
            terms.append(label)
    term_index = {label: i for i, label in enumerate(terms)}
    subjects = {}
    for record in records:
        subjects.setdefault(record.subject, [None] * len(terms))
        subjects[record.subject][term_index[f"{record.school_year} {record.term}"]] = (
            float(record.grade)
        )

    width = max(len(terms) * 130, 380)
    height = 220
    pad_left = 38
    pad_top = 14
    pad_bottom = 26
    plot_w = width - pad_left - 10
    plot_h = height - pad_top - pad_bottom
    grade_min = 60.0
    grade_max = 100.0

    def x_for(i):
        return pad_left + (i + 0.5) * (plot_w / len(terms))

    def y_for(grade):
        fraction = (grade - grade_min) / (grade_max - grade_min)
        return pad_top + (1 - fraction) * plot_h

    palette = ["#0e4d64", "#12a5b0", "#e6a023", "#c0392b", "#5b21b6", "#2e9e5b"]
    rendered_subjects = []
    for idx, (subject, grades) in enumerate(subjects.items()):
        points = " ".join(
            f"{x_for(i):.1f},{y_for(g):.1f}"
            for i, g in enumerate(grades)
            if g is not None
        )
        rendered_subjects.append(
            {
                "name": subject,
                "points": points,
                "color": palette[idx % len(palette)],
            }
        )

    grid_lines = [
        {
            "grade": g,
            "y": round(y_for(g), 1),
            "label": f"{int(g)}",
            "pass": g == 75.0,
        }
        for g in (60, 70, 75, 80, 90, 100)
    ]
    x_labels = [
        {"label": term.split(" ")[-1], "x": round(x_for(i), 1)}
        for i, term in enumerate(terms)
    ]

    return {
        "terms": terms,
        "subjects": rendered_subjects,
        "grid_lines": grid_lines,
        "x_labels": x_labels,
        "width": width,
        "height": height,
    }


def current_school_year():
    configured = get_setting("school_year", "")
    if configured:
        return configured
    year = RiskPrediction.objects.order_by("-predicted_at").values_list(
        "school_year", flat=True
    ).first()
    if not year:
        year = Student.objects.order_by("-created_at").values_list(
            "school_year", flat=True
        ).first()
    return year or "2025-2026"


def next_school_year(year=None):
    """Return the school year after ``year`` (or the current one)."""
    year = year or current_school_year()
    try:
        start = int(str(year).split("-")[0])
    except (TypeError, ValueError):
        start = 2025
    return f"{start + 1}-{start + 2}"


def teacher_today(user, scope):
    """Return the teacher's actionable work for today and the next week."""
    today = timezone.localdate()
    week_end = today + timedelta(days=7)
    activities = ClassActivity.objects.filter(
        Q(created_by=user) | Q(submissions__student__in=scope)
    ).distinct()

    def summarize(activity):
        roster_count = scope.filter(
            Q(
                grade_level=activity.grade_level,
                strand=activity.strand,
                section=activity.section,
                school_year=activity.school_year,
            )
            | Q(activity_submissions__activity=activity)
        ).distinct().count()
        summary = summarize_submissions(
            ActivitySubmission.objects.filter(activity=activity, student__in=scope)
        )
        missing = max(roster_count - summary["completed"] - summary["excused"], 0)
        return {
            "activity": activity,
            "roster_count": roster_count,
            "completed": summary["completed"],
            "missing": missing,
        }

    due_today = [
        summarize(activity)
        for activity in activities.filter(due_date=today).order_by(
            "subject", "title"
        )
    ]
    overdue = [
        summarize(activity)
        for activity in activities.filter(
            due_date__lt=today, due_date__gte=today - timedelta(days=30)
        ).order_by("-due_date", "subject")[:20]
    ]
    overdue = [row for row in overdue if row["missing"]]
    upcoming = [
        summarize(activity)
        for activity in activities.filter(
            due_date__gt=today, due_date__lte=week_end
        ).order_by("due_date", "subject")[:20]
    ]

    recorded = {
        (row["student__grade_level"], row["student__strand"], row["student__section"])
        for row in AttendanceRecord.objects.filter(
            date=today, student__in=scope
        ).values(
            "student__grade_level", "student__strand", "student__section"
        )
    }
    classes = list(
        scope.filter(enrollment_status=Student.EnrollmentStatus.ENROLLED)
        .values("grade_level", "strand", "section")
        .annotate(total=Count("pk"))
        .order_by("grade_level", "strand", "section")
    )
    attendance_gaps = [
        row
        for row in classes
        if (row["grade_level"], row["strand"], row["section"]) not in recorded
    ]

    return {
        "today": today,
        "due_today": due_today[:6],
        "due_today_count": len(due_today),
        "due_today_missing": sum(row["missing"] for row in due_today),
        "overdue": overdue[:6],
        "overdue_count": len(overdue),
        "overdue_missing": sum(row["missing"] for row in overdue),
        "upcoming": upcoming[:6],
        "upcoming_count": len(upcoming),
        "attendance_gaps": attendance_gaps[:6],
        "attendance_gap_count": len(attendance_gaps),
    }


def report_card_rows(student, school_year):
    """Return quarter rows, subject rows, and the general average."""
    terms = [value for value, _label in AcademicRecord.Term.choices]
    records = student.academic_records.filter(school_year=school_year).order_by(
        "subject", "term"
    )
    subjects = {}
    for record in records:
        row = subjects.setdefault(
            record.subject,
            {"subject": record.subject, "grades": {}},
        )
        row["grades"][record.term] = record.grade

    subject_rows = []
    finals = []
    for subject in sorted(subjects):
        row = subjects[subject]
        values = [row["grades"].get(term) for term in terms]
        present = [value for value in values if value is not None]
        final = None
        if present:
            final = (sum(present) / len(present)).quantize(Decimal("0.01"))
            finals.append(final)
        subject_rows.append(
            {
                "subject": subject,
                "q1": row["grades"].get("Q1"),
                "q2": row["grades"].get("Q2"),
                "q3": row["grades"].get("Q3"),
                "q4": row["grades"].get("Q4"),
                "final": final,
                "passed": final is not None and final >= Decimal("75"),
            }
        )
    general_average = None
    if finals:
        general_average = (sum(finals) / len(finals)).quantize(Decimal("0.01"))
    return terms, subject_rows, general_average


def summarize_attendance(records):
    """Return status counts and an attendance rate for an AttendanceRecord queryset.

    Present and late both count as attended. Excused absences stay visible in
    the counts but are not treated as attendance.
    """
    counts = {value: 0 for value, _label in AttendanceRecord.Status.choices}
    for row in records.values("status").annotate(count=Count("id")):
        if row["status"] in counts:
            counts[row["status"]] = row["count"]
    total = sum(counts.values())
    attended = counts[AttendanceRecord.Status.PRESENT] + counts[
        AttendanceRecord.Status.LATE
    ]
    return {
        "counts": counts,
        "present": counts[AttendanceRecord.Status.PRESENT],
        "absent": counts[AttendanceRecord.Status.ABSENT],
        "late": counts[AttendanceRecord.Status.LATE],
        "excused": counts[AttendanceRecord.Status.EXCUSED],
        "total": total,
        "rate": round(attended / total * 100, 1) if total else 0,
    }


def activity_grace_days(activity):
    """Return the activity override, falling back to the school-wide setting."""
    override = getattr(activity, "late_grace_days", None)
    if override is not None:
        return max(0, min(int(override), 30))
    try:
        return max(0, int(get_setting("late_grace_days", "0") or 0))
    except (TypeError, ValueError):
        return 0


def automatic_submission_status(
    activity,
    *,
    score=None,
    received=False,
    excused=False,
    received_on=None,
):
    """Return the submission status implied by the activity deadline.

    A score or a received tick means the work was turned in. Work first
    recorded after the due date plus the configured grace period is late;
    ungraded work on or before the deadline is submitted; blank work stays
    missing. Excused is an explicit exception and always wins.
    """
    if excused:
        return ActivitySubmission.Status.EXCUSED
    if score is None and not received:
        return ActivitySubmission.Status.MISSING
    grace_days = activity_grace_days(activity)
    deadline = activity.due_date + timedelta(days=grace_days)
    received_on = received_on or timezone.localdate()
    if received_on > deadline:
        return ActivitySubmission.Status.LATE
    if score is not None:
        return ActivitySubmission.Status.GRADED
    return ActivitySubmission.Status.SUBMITTED


def summarize_submissions(submissions):
    """Return completed/missing/status counts for an ActivitySubmission queryset."""
    counts = {value: 0 for value, _label in ActivitySubmission.Status.choices}
    for row in submissions.values("status").annotate(count=Count("id")):
        if row["status"] in counts:
            counts[row["status"]] = row["count"]
    completed = sum(counts[value] for value in ActivitySubmission.COMPLETED_STATUSES)
    total = sum(counts.values())
    return {
        "counts": counts,
        "missing": counts[ActivitySubmission.Status.MISSING],
        "submitted": counts[ActivitySubmission.Status.SUBMITTED],
        "late": counts[ActivitySubmission.Status.LATE],
        "graded": counts[ActivitySubmission.Status.GRADED],
        "excused": counts[ActivitySubmission.Status.EXCUSED],
        "completed": completed,
        "total": total,
        "rate": round(completed / total * 100, 1) if total else 0,
    }


def recommended_interventions(risk_level):
    recommendations = {
        "HIGH": [
            ("TUTORING", "Academic tutoring"),
            ("PARENT_CONFERENCE", "Parent conference"),
            ("COUNSELING", "One-on-one counseling"),
        ],
        "MODERATE": [
            ("SUPPORT", "Academic support program"),
            ("COUNSELING", "One-on-one counseling"),
        ],
        "LOW": [
            ("OTHER", "Ongoing monitoring"),
        ],
    }
    return recommendations.get(risk_level, recommendations["LOW"])


# Direction of risk: LOWER_IS_BETTER means high values reduce risk (e.g. GWA),
# higher is worse for absences/tardiness/failed subjects.
_FEATURE_RISK_DIRECTION = {
    "absences": "HIGHER",
    "tardiness": "HIGHER",
    "attendance_rate": "LOWER",
    "homework_completion": "LOWER",
    "participation": "LOWER",
    "conduct_grade": "LOWER",
    "gwa": "LOWER",
    "failed_subjects": "HIGHER",
}

_FEATURE_LABELS = {
    "absences": "Absences",
    "tardiness": "Tardiness",
    "attendance_rate": "Attendance rate",
    "homework_completion": "Homework completion",
    "participation": "Class participation",
    "conduct_grade": "Conduct grade",
    "gwa": "General weighted average",
    "failed_subjects": "Failed subjects",
}

# Baseline "healthy" reference values used to estimate contribution.
_FEATURE_REFERENCE = {
    "absences": 0.0,
    "tardiness": 0.0,
    "attendance_rate": 100.0,
    "homework_completion": 100.0,
    "participation": 100.0,
    "conduct_grade": 100.0,
    "gwa": 96.0,
    "failed_subjects": 0.0,
}

_FEATURE_MAX_RISK = {
    "absences": 15.0,
    "tardiness": 15.0,
    "attendance_rate": 70.0,
    "homework_completion": 40.0,
    "participation": 40.0,
    "conduct_grade": 70.0,
    "gwa": 70.0,
    "failed_subjects": 4.0,
}


def feature_importances_map():
    """Load saved feature importances as {feature: weight}, or fall back to equal weights."""
    from django.conf import settings

    metrics_path = settings.BASE_DIR / "ml_models" / "metrics.json"
    weights = {}
    if metrics_path.exists():
        try:
            data = json.loads(metrics_path.read_text())
            for row in data.get("feature_importances", []):
                weights[row["feature"]] = float(row["importance"])
        except Exception:
            weights = {}
    if not weights:
        n = len(FEATURE_COLUMNS)
        weights = {name: 1.0 / n for name in FEATURE_COLUMNS}
    return weights


def _feature_value(student, feature, attributes):
    """Resolve the numeric value for a feature from the latest attribute row + grades."""
    if feature in ("absences", "tardiness", "attendance_rate", "homework_completion", "participation", "conduct_grade") and attributes is not None:
        value = getattr(attributes, feature)
        return float(value)
    if feature == "failed_subjects":
        if attributes is None:
            return 0.0
        records = student.academic_records.filter(
            school_year=attributes.school_year, term=attributes.term
        )
        return float(sum(1 for r in records if r.grade < 75.0))
    if feature == "gwa":
        if attributes is None:
            return 0.0
        grades = student.academic_records.filter(
            school_year=attributes.school_year, term=attributes.term
        ).aggregate(avg=Avg("grade"))
        return float(grades["avg"]) if grades["avg"] else 0.0
    return 0.0


def student_risk_factors(student, attributes=None, limit=4):
    """Top contributing factors for a student's risk, weighted by model importance."""
    if attributes is None:
        attributes = student.attributes.order_by("-school_year", "-term").first()
    weights = feature_importances_map()
    contributions = []
    for feature in FEATURE_COLUMNS:
        value = _feature_value(student, feature, attributes)
        reference = _FEATURE_REFERENCE.get(feature, 0.0)
        span = _FEATURE_MAX_RISK.get(feature, 1.0)
        direction = _FEATURE_RISK_DIRECTION.get(feature, "LOWER")
        if direction == "LOWER":
            deviation = max(0.0, (reference - value) / max(span, 0.001))
        else:
            deviation = max(0.0, (value - reference) / max(span, 0.001))
        contribution = min(1.0, deviation) * weights.get(feature, 0.0)
        contributions.append(
            {
                "feature": feature,
                "label": _FEATURE_LABELS.get(feature, feature),
                "value": value,
                "importance": weights.get(feature, 0.0),
                "contribution": round(contribution, 4),
            }
        )
    contributions.sort(key=lambda row: -row["contribution"])
    return contributions[:limit]