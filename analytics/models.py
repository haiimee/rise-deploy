from django.conf import settings
from django.db import models


class Student(models.Model):
    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    class GradeLevel(models.TextChoices):
        GRADE_11 = "11", "Grade 11"
        GRADE_12 = "12", "Grade 12"

    class Strand(models.TextChoices):
        STEM = "STEM", "STEM"
        ABM = "ABM", "ABM"
        HUMSS = "HUMSS", "HUMSS"
        GAS = "GAS", "GAS"
        TVL = "TVL", "TVL"

    class EnrollmentStatus(models.TextChoices):
        ENROLLED = "ENROLLED", "Enrolled"
        GRADUATED = "GRADUATED", "Graduated"
        DROPPED = "DROPPED", "Dropped"
        TRANSFERRED = "TRANSFERRED", "Transferred"

    lrn = models.CharField("Learner Reference Number", max_length=12, unique=True)
    first_name = models.CharField(max_length=50)
    middle_name = models.CharField("Middle name", max_length=50, blank=True)
    last_name = models.CharField(max_length=50)
    suffix = models.CharField(max_length=10, blank=True)
    sex = models.CharField(max_length=1, choices=Sex.choices)
    birth_date = models.DateField()
    grade_level = models.CharField(max_length=2, choices=GradeLevel.choices)
    strand = models.CharField(max_length=5, choices=Strand.choices)
    section = models.CharField(max_length=20)
    school_year = models.CharField("School year", max_length=9)
    enrollment_status = models.CharField(
        max_length=12,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ENROLLED,
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="student_profile",
        null=True,
        blank=True,
    )
    teachers = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="taught_students",
        blank=True,
        limit_choices_to={"role": "TEACHER"},
        verbose_name="Assigned teachers",
        help_text="Teachers who teach this student. Only these students are visible to each teacher.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.lrn})"

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return " ".join(part for part in parts if part)


class AcademicRecord(models.Model):
    class Term(models.TextChoices):
        Q1 = "Q1", "Quarter 1"
        Q2 = "Q2", "Quarter 2"
        Q3 = "Q3", "Quarter 3"
        Q4 = "Q4", "Quarter 4"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="academic_records",
    )
    subject = models.CharField(max_length=100)
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=Term.choices)
    grade = models.DecimalField(max_digits=5, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "term"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject", "school_year", "term"],
                name="unique_academic_record",
            )
        ]

    def __str__(self):
        return f"{self.student} - {self.subject} {self.term} ({self.school_year})"


class StudentAttribute(models.Model):
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="attributes",
    )
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=AcademicRecord.Term.choices)
    absences = models.PositiveIntegerField(default=0)
    tardiness = models.PositiveIntegerField(default=0)
    attendance_rate = models.DecimalField(
        "Attendance rate (%)",
        max_digits=5,
        decimal_places=2,
    )
    homework_completion = models.DecimalField(
        "Homework completion (%)",
        max_digits=5,
        decimal_places=2,
    )
    participation = models.DecimalField(
        "Class participation (%)",
        max_digits=5,
        decimal_places=2,
    )
    conduct_grade = models.DecimalField(
        "Conduct grade",
        max_digits=5,
        decimal_places=2,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student", "school_year", "term"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "school_year", "term"],
                name="unique_student_attribute",
            )
        ]

    def __str__(self):
        return f"{self.student} attributes ({self.school_year} {self.term})"


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        EXCUSED = "EXCUSED", "Excused"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=8,
        choices=Status.choices,
        default=Status.PRESENT,
    )
    remarks = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="attendance_recorded",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "student__last_name", "student__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "date"],
                name="unique_attendance_per_day",
            )
        ]
        indexes = [
            models.Index(fields=["date", "status"], name="attendance_date_status_idx"),
        ]

    def __str__(self):
        return f"{self.student} - {self.get_status_display()} ({self.date})"


class ClassActivityManager(models.Manager):
    """Default manager that hides archived activities."""

    def get_queryset(self):
        return super().get_queryset().filter(is_archived=False)


class ClassActivity(models.Model):
    class Kind(models.TextChoices):
        QUIZ = "QUIZ", "Quiz"
        ASSIGNMENT = "ASSIGNMENT", "Assignment"
        PROJECT = "PROJECT", "Project"
        PERFORMANCE = "PERFORMANCE", "Performance task"
        RECITATION = "RECITATION", "Recitation"
        OTHER = "OTHER", "Other"

    COMPLETED_STATUSES = ("SUBMITTED", "LATE", "GRADED")

    subject = models.CharField(max_length=100)
    title = models.CharField(max_length=150)
    kind = models.CharField(
        max_length=12,
        choices=Kind.choices,
        default=Kind.ASSIGNMENT,
    )
    term = models.CharField(max_length=2, choices=AcademicRecord.Term.choices)
    school_year = models.CharField("School year", max_length=9)
    grade_level = models.CharField(max_length=2, choices=Student.GradeLevel.choices)
    strand = models.CharField(max_length=5, choices=Student.Strand.choices)
    section = models.CharField(max_length=20)
    due_date = models.DateField()
    max_score = models.DecimalField(
        "Maximum score",
        max_digits=6,
        decimal_places=2,
        default=100,
    )
    late_grace_days = models.PositiveSmallIntegerField(
        "Late grace period",
        null=True,
        blank=True,
        help_text=(
            "Days after the due date that still count as on time. "
            "Leave blank to use the school-wide setting."
        ),
    )
    is_archived = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="activities_created",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ClassActivityManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ["-due_date", "-id"]
        verbose_name_plural = "class activities"
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "title",
                    "subject",
                    "school_year",
                    "term",
                    "grade_level",
                    "strand",
                    "section",
                ],
                condition=models.Q(is_archived=False),
                name="unique_class_activity",
            )
        ]

    def __str__(self):
        return f"{self.title} - {self.subject} ({self.section}, {self.school_year} {self.term})"


class ActivitySubmission(models.Model):
    class Status(models.TextChoices):
        MISSING = "MISSING", "Missing"
        SUBMITTED = "SUBMITTED", "Submitted"
        LATE = "LATE", "Late"
        GRADED = "GRADED", "Graded"
        EXCUSED = "EXCUSED", "Excused"

    COMPLETED_STATUSES = ClassActivity.COMPLETED_STATUSES

    activity = models.ForeignKey(
        ClassActivity,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="activity_submissions",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.MISSING,
    )
    score = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="activity_submissions_updated",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student__last_name", "student__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["activity", "student"],
                name="unique_activity_submission",
            )
        ]
        indexes = [
            models.Index(fields=["status"], name="submission_status_idx"),
        ]

    def __str__(self):
        return f"{self.activity} - {self.student} ({self.status})"

    @property
    def is_completed(self):
        return self.status in self.COMPLETED_STATUSES

    @property
    def is_missing(self):
        return self.status == self.Status.MISSING


class RiskPrediction(models.Model):
    class RiskLevel(models.TextChoices):
        LOW = "LOW", "Low"
        MODERATE = "MODERATE", "Moderate"
        HIGH = "HIGH", "High"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="risk_predictions",
    )
    school_year = models.CharField("School year", max_length=9)
    term = models.CharField(max_length=2, choices=AcademicRecord.Term.choices)
    risk_level = models.CharField(max_length=8, choices=RiskLevel.choices)
    risk_score = models.DecimalField("Risk score", max_digits=5, decimal_places=2)
    probability = models.DecimalField(
        "Predicted probability",
        max_digits=5,
        decimal_places=4,
    )
    model_version = models.CharField(max_length=20)
    predicted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-predicted_at"]

    def __str__(self):
        return f"{self.student} - {self.risk_level} ({self.predicted_at:%Y-%m-%d})"


class Intervention(models.Model):
    class InterventionType(models.TextChoices):
        COUNSELING = "COUNSELING", "One-on-one counseling"
        TUTORING = "TUTORING", "Academic tutoring"
        PARENT_CONFERENCE = "PARENT_CONFERENCE", "Parent conference"
        SUPPORT = "SUPPORT", "Academic support program"
        REFERRAL = "REFERRAL", "Referral to guidance office"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        RESOLVED = "RESOLVED", "Resolved"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="interventions",
    )
    prediction = models.ForeignKey(
        RiskPrediction,
        on_delete=models.SET_NULL,
        related_name="interventions",
        null=True,
        blank=True,
    )
    intervention_type = models.CharField(
        max_length=20,
        choices=InterventionType.choices,
    )
    assigned_to = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.OPEN,
    )
    notes = models.TextField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student} - {self.get_intervention_type_display()} ({self.status})"


class Guardian(models.Model):
    class Relationship(models.TextChoices):
        FATHER = "FATHER", "Father"
        MOTHER = "MOTHER", "Mother"
        GUARDIAN = "GUARDIAN", "Legal guardian"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="guardian_profile",
    )
    relationship = models.CharField(
        max_length=10,
        choices=Relationship.choices,
        default=Relationship.GUARDIAN,
    )
    phone = models.CharField(max_length=20)
    students = models.ManyToManyField(
        Student,
        related_name="guardians",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        name = self.user.get_full_name() or self.user.username
        return f"{name} ({self.get_relationship_display()})"


class ActivityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="activity_logs",
        null=True,
    )
    activity = models.ForeignKey(
        ClassActivity,
        on_delete=models.SET_NULL,
        related_name="log_entries",
        null=True,
        blank=True,
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        related_name="activity_log_entries",
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=50)
    details = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def action_label(self):
        return self.action.replace(".", " ").replace("_", " ").capitalize()

    def __str__(self):
        who = self.user.username if self.user else "system"
        return f"{who} - {self.action} ({self.created_at:%Y-%m-%d %H:%M})"


class Notification(models.Model):
    class Kind(models.TextChoices):
        RISK = "RISK", "Risk alert"
        INTERVENTION = "INTERVENTION", "Intervention"
        MEETING = "MEETING", "Meeting"
        ESCALATION = "ESCALATION", "Escalation"
        MESSAGE = "MESSAGE", "Message"
        CONSENT = "CONSENT", "Consent"
        ACTIVITY = "ACTIVITY", "Activity"
        SYSTEM = "SYSTEM", "System"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SYSTEM)
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        related_name="notifications",
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=150)
    message = models.CharField(max_length=500, blank=True)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user.username} - {self.title}"


class CaseNote(models.Model):
    class Category(models.TextChoices):
        OBSERVATION = "OBSERVATION", "Observation"
        COUNSELING = "COUNSELING", "Counseling session"
        FOLLOW_UP = "FOLLOW_UP", "Follow-up"
        REFERRAL = "REFERRAL", "Referral"
        OTHER = "OTHER", "Other"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="case_notes",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="case_notes",
        null=True,
    )
    category = models.CharField(
        max_length=12,
        choices=Category.choices,
        default=Category.OBSERVATION,
    )
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.student} - {self.get_category_display()} ({self.created_at:%Y-%m-%d})"


class Meeting(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="meetings",
    )
    advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="meetings_as_advisor",
        null=True,
        blank=True,
    )
    scheduled_at = models.DateTimeField()
    purpose = models.CharField(max_length=200)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="meetings_created",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_at"]

    def __str__(self):
        return f"{self.student} - {self.purpose} ({self.scheduled_at:%Y-%m-%d %H:%M})"


class Escalation(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_REVIEW = "IN_REVIEW", "In review"
        RESOLVED = "RESOLVED", "Resolved"

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="escalations",
    )
    raised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="escalations_raised",
        null=True,
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="escalations_handled",
        null=True,
        blank=True,
    )
    reason = models.TextField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.OPEN,
    )
    resolution_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.student} - {self.status} ({self.created_at:%Y-%m-%d})"


class SystemSetting(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.CharField(max_length=255)
    description = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]

    def __str__(self):
        return f"{self.key} = {self.value}"


class Consent(models.Model):
    student = models.OneToOneField(
        Student,
        on_delete=models.CASCADE,
        related_name="consent",
    )
    giver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="consents_given",
        null=True,
    )
    is_consented = models.BooleanField(default=False)
    scope = models.CharField(max_length=300, blank=True)
    agreed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        state = "consented" if self.is_consented else "not consented"
        return f"{self.student} - {state}"

    @property
    def display_state(self):
        return "Consented" if self.is_consented else "Pending"


class Message(models.Model):
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_messages",
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        related_name="messages",
        null=True,
        blank=True,
    )
    subject = models.CharField(max_length=150)
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}: {self.subject}"