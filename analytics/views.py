import csv
import io
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import pandas as pd

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import (
    Case,
    Count,
    ExpressionWrapper,
    F,
    IntegerField,
    Max,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Greatest
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.generic import ListView, View
from django.views.generic.detail import DetailView
from django.views.generic.edit import CreateView, DeleteView, UpdateView

from accounts.decorators import RoleRequiredMixin, role_required
from accounts.models import User
from . import filters as query_filters
from . import permissions, services
from .activity import log_activity
from .forms import (
    AcademicRecordForm,
    CSVImportForm,
    CaseNoteForm,
    ClassActivityForm,
    ConsentForm,
    EscalationForm,
    InterventionForm,
    MeetingForm,
    MessageForm,
    RetrainForm,
    StudentAttributeForm,
    StudentForm,
    SystemSettingsForm,
)
from .ml import train
from .models import (
    AcademicRecord,
    ActivityLog,
    ActivitySubmission,
    AttendanceRecord,
    CaseNote,
    ClassActivity,
    Consent,
    Escalation,
    Intervention,
    Meeting,
    Message,
    Notification,
    RiskPrediction,
    Student,
    StudentAttribute,
    SystemSetting,
)

STAFF_ROLES = (User.Role.TEACHER, User.Role.GUIDANCE)
STAFF_MIXIN_ROLES = STAFF_ROLES


class StaffMixin(RoleRequiredMixin):
    roles = STAFF_MIXIN_ROLES


def activity_roster(user, activity):
    """Students in the activity's class, plus anyone who already has a record.

    Keeping students with existing submissions means historical activities
    stay readable after a school-year rollover changes their current year.
    """
    scope = permissions.visible_students(user)
    return scope.filter(
        Q(
            grade_level=activity.grade_level,
            strand=activity.strand,
            section=activity.section,
            school_year=activity.school_year,
        )
        | Q(activity_submissions__activity=activity)
    ).distinct()


class AccessStudentMixin:
    def dispatch(self, request, *args, **kwargs):
        student = self.get_object()
        if not permissions.can_view_student(request.user, student):
            if request.user.is_authenticated:
                raise PermissionDenied
            return redirect_to_login(request.get_full_path())
        return super().dispatch(request, *args, **kwargs)


class StudentFormAccessMixin:
    """Only advisers/admins may change which teachers teach a student."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if "teachers" in form.fields and not permissions.can_manage_all_students(
            self.request.user
        ):
            form.fields.pop("teachers")
        return form


class ScopedStudentFormMixin:
    """Limit student choices in forms to students the user may see."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if "student" in form.fields:
            form.fields["student"].queryset = permissions.visible_students(
                self.request.user
            )
        return form


class ScopedStudentObjectMixin:
    """Block editing records that belong to a student the user cannot see."""

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        student = getattr(obj, "student", obj)
        if not permissions.can_view_student(self.request.user, student):
            raise PermissionDenied
        return obj


class DashboardView(StaffMixin, View):
    def get(self, request):
        scope = permissions.visible_students(request.user)
        totals = services.risk_totals(scope)
        total_predicted = sum(totals.values())
        latest = services.latest_predictions(scope)
        top_risk = list(
            latest.filter(risk_level="HIGH")
            .order_by("-risk_score")
            .select_related("student")[:10]
        )

        risk_colors = {
            "LOW": "#2e9e5b",
            "MODERATE": "#e6a023",
            "HIGH": "#c0392b",
        }
        max_count = max(totals.values()) or 1
        risk_bars = [
            {
                "level": level,
                "color": risk_colors[level],
                "count": totals[level],
                "width": round(totals[level] / max_count * 100, 1),
            }
            for level in ("LOW", "MODERATE", "HIGH")
        ]

        open_escalations = permissions.scoped_queryset(
            request.user,
            Escalation.objects.filter(status__in=("OPEN", "IN_REVIEW")),
        )
        pending_consents = permissions.scoped_queryset(
            request.user,
            Consent.objects.filter(is_consented=False).select_related("student"),
        ).order_by("-updated_at")[:10]

        attendance_warning = 80.0
        try:
            attendance_warning = float(services.get_setting("attendance_warning", "80"))
        except ValueError:
            attendance_warning = 80.0
        latest_attendance = (
            StudentAttribute.objects.filter(student_id=OuterRef("student_id"))
            .order_by("-school_year", "-term")
        )
        low_attendance = (
            latest.filter(student__attributes__attendance_rate__lt=attendance_warning)
            .annotate(
                latest_attendance=Subquery(
                    latest_attendance.values("attendance_rate")[:1]
                )
            )
            .select_related("student")
            .order_by("-risk_score")[:8]
        )
        strand_overview = services.strand_risk_summary(scope)
        teacher_subjects = (
            services.teacher_subject_rows(request.user, scope)
            if permissions.is_teacher(request.user)
            else []
        )

        context = {
            "role_name": request.user.get_role_display(),
            "school_year": services.current_school_year(),
            "enrolled_count": scope.filter(enrollment_status="ENROLLED").count(),
            "student_count": scope.count(),
            "prediction_count": latest.count(),
            "total_predicted": total_predicted,
            "totals": totals,
            "risk_bars": risk_bars,
            "strand_overview": strand_overview,
            "teacher_subjects": teacher_subjects,
            "risk_interpretation": services.risk_interpretation(totals),
            "strand_interpretation": services.group_risk_interpretation(
                strand_overview, "label", "strand"
            ),
            "watchlist_interpretation": services.watchlist_interpretation(top_risk),
            "top_risk": top_risk,
            "recent_activity": ActivityLog.objects.select_related("user").order_by(
                "-created_at"
            )[:8],
            "open_escalations": open_escalations[:8],
            "open_escalation_count": open_escalations.count(),
            "pending_consents": pending_consents,
            "attendance_warning": attendance_warning,
            "low_attendance": low_attendance,
            "teacher_today": (
                services.teacher_today(request.user, scope)
                if permissions.is_teacher(request.user)
                else None
            ),
        }
        return render(request, "analytics/dashboard.html", context)


class MySubjectsView(StaffMixin, View):
    """The teacher's own subjects, with the evidence available today."""

    template_name = "analytics/subject_list.html"

    def get(self, request):
        if not permissions.is_teacher(request.user):
            raise PermissionDenied
        rows = services.teacher_subject_rows(
            request.user, permissions.visible_students(request.user)
        )
        context = {
            "teacher_subjects": rows,
            "activity_total": sum(row["activity_count"] for row in rows),
            "grade_subject_total": sum(1 for row in rows if row["has_grades"]),
            "school_year": services.current_school_year(),
        }
        return render(request, self.template_name, context)


class StudentListView(StaffMixin, ListView):
    model = Student
    template_name = "analytics/student_list.html"
    context_object_name = "students"
    paginate_by = 10

    SORT_FIELDS = {
        "lrn": ("lrn",),
        "name": ("last_name", "first_name"),
        "strand": ("strand", "last_name"),
        "grade_level": ("grade_level", "last_name"),
    }

    def get_queryset(self):
        queryset = (
            permissions.visible_students(self.request.user)
            .select_related()
            .prefetch_related("risk_predictions")
            .order_by("last_name", "first_name")
        )
        latest_risk = RiskPrediction.objects.filter(
            student_id=OuterRef("pk")
        ).order_by("-predicted_at")
        queryset = queryset.annotate(
            latest_risk_score=Subquery(latest_risk.values("risk_score")[:1])
        )
        filters = self._validated_filters()
        queryset = query_filters.apply_student_filters(queryset, filters)

        sort = filters["sort"]
        order = filters["order"]
        if sort == "risk":
            if order == "desc":
                queryset = queryset.order_by("-latest_risk_score", "last_name")
            else:
                queryset = queryset.order_by("latest_risk_score", "last_name")
        elif sort in self.SORT_FIELDS:
            fields = self.SORT_FIELDS[sort]
            if order == "desc":
                fields = tuple(f"-{f}" for f in fields)
            queryset = queryset.order_by(*fields)
        return queryset

    def _validated_filters(self):
        if not hasattr(self, "_clean_filters"):
            request = self.request
            sort, order = query_filters.clean_sort(
                request.GET.get("sort"),
                request.GET.get("order"),
                (*self.SORT_FIELDS.keys(), "risk"),
                request,
            )
            self._clean_filters = {
                "q": query_filters.clean_search(request.GET.get("q")),
                "strand": query_filters.clean_filter_value(
                    request.GET.get("strand"),
                    Student.Strand.choices,
                    request,
                    "Strand",
                ),
                "grade_level": query_filters.clean_filter_value(
                    request.GET.get("grade_level"),
                    Student.GradeLevel.choices,
                    request,
                    "Grade level",
                ),
                "section": query_filters.clean_filter_value(
                    request.GET.get("section"),
                    query_filters.distinct_values(
                        permissions.visible_students(request.user), "section"
                    ),
                    request,
                    "Section",
                ),
                "subject": query_filters.clean_filter_value(
                    request.GET.get("subject"),
                    query_filters.distinct_subjects(
                        permissions.visible_students(request.user)
                    ),
                    request,
                    "Subject",
                ),
                "sort": sort,
                "order": order,
            }
            self._clean_filters, self._filter_facets = (
                query_filters.resolve_student_filters(
                    permissions.visible_students(request.user), self._clean_filters
                )
            )
        return self._clean_filters

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filters = self._validated_filters()
        facets = self._filter_facets
        context["strands"] = query_filters.filtered_choices(
            Student.Strand.choices, facets["strand"]
        )
        context["grade_levels"] = query_filters.filtered_choices(
            Student.GradeLevel.choices, facets["grade_level"]
        )
        context["sections"] = facets["section"]
        context["subjects"] = facets["subject"]
        sort = filters["sort"]
        order = filters["order"]
        context["sort"] = sort
        context["order"] = order
        context["sort_arrow"] = "↓" if order == "desc" else "↑"
        context["order_label"] = (
            "highest risk first" if order == "desc" else "lowest risk first"
        )
        context["filters"] = {
            "q": filters["q"],
            "strand": filters["strand"],
            "grade_level": filters["grade_level"],
            "section": filters["section"],
            "subject": filters["subject"],
        }
        base_parts = []
        for key in ("q", "strand", "grade_level", "section", "subject"):
            value = context["filters"][key]
            if value:
                base_parts.append(f"{key}={value}")
        base_qs = "&".join(base_parts)
        context["sort_links"] = {}
        for key in ("name", "lrn", "strand", "grade_level", "risk"):
            if key == sort:
                toggle_order = "desc" if order == "asc" else "asc"
            else:
                toggle_order = "desc" if key == "risk" else "asc"
            parts = list(base_parts)
            parts.append(f"sort={key}")
            parts.append(f"order={toggle_order}")
            context["sort_links"][key] = "?" + "&".join(parts)
        page_params = self.request.GET.copy()
        page_params.pop("page", None)
        for key in ("q", "strand", "grade_level", "section", "subject"):
            if filters[key]:
                page_params[key] = filters[key]
            else:
                page_params.pop(key, None)
        page_params["sort"] = sort
        page_params["order"] = order
        context["list_query"] = page_params.urlencode()
        context["pagination_query"] = context["list_query"]
        context["risk_sort_links"] = {
            "high_low": "?" + "&".join(base_parts + ["sort=risk", "order=desc"]),
            "low_high": "?" + "&".join(base_parts + ["sort=risk", "order=asc"]),
        }
        latest = services.latest_predictions(
            permissions.visible_students(self.request.user)
        )
        risk_map = {
            pred["student_id"]: pred
            for pred in latest.values("student_id", "risk_level", "risk_score")
        }
        context["student_rows"] = [
            {"student": student, "prediction": risk_map.get(student.pk)}
            for student in context["students"]
        ]
        return context


class StudentCreateView(StudentFormAccessMixin, StaffMixin, CreateView):
    model = Student
    form_class = StudentForm
    template_name = "analytics/student_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        if permissions.is_teacher(self.request.user):
            self.object.teachers.add(self.request.user)
        log_activity(self.request.user, "student.created", f"{self.object.lrn} {self.object.full_name}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.pk})


class StudentUpdateView(AccessStudentMixin, StudentFormAccessMixin, StaffMixin, UpdateView):
    model = Student
    form_class = StudentForm
    template_name = "analytics/student_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "student.updated", f"{self.object.lrn} {self.object.full_name}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.pk})


class StudentDetailView(AccessStudentMixin, DetailView):
    model = Student
    template_name = "analytics/student_detail.html"
    context_object_name = "student"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.object
        latest_prediction = (
            student.risk_predictions.order_by("-predicted_at").first()
        )
        attributes = student.attributes.order_by(
            "-school_year", "-term"
        ).first()
        context["latest_prediction"] = latest_prediction
        context["predictions"] = student.risk_predictions.order_by("-predicted_at")
        context["attributes"] = attributes
        records = student.academic_records.order_by(
            "school_year", "term", "subject"
        )
        context["records"] = records
        context["subject_chips"] = list(
            dict.fromkeys(record.subject for record in records)
        )
        context["interventions"] = student.interventions.order_by("-created_at")
        context["recommendations"] = (
            services.recommended_interventions(latest_prediction.risk_level)
            if latest_prediction
            else None
        )
        context["trend"] = services.grade_trend_points(student)
        context["risk_factors"] = services.student_risk_factors(
            student, attributes
        )
        context["case_notes"] = student.case_notes.select_related("author")[:20]
        context["meetings"] = student.meetings.order_by("-scheduled_at")[:20]
        context["escalations"] = student.escalations.order_by("-created_at")[:20]
        context["consent"] = getattr(student, "consent", None)

        recent_cutoff = timezone.localdate() - timedelta(days=30)
        context["attendance_summary"] = services.summarize_attendance(
            student.attendance_records.filter(date__gte=recent_cutoff)
        )
        context["recent_attendance"] = student.attendance_records.select_related(
            "recorded_by"
        )[:5]
        submissions = list(
            student.activity_submissions.filter(activity__is_archived=False)
            .select_related("activity")
            .order_by("-activity__due_date", "-activity_id")
        )
        today = timezone.localdate()
        status_labels = dict(ActivitySubmission.Status.choices)
        status_labels[ActivitySubmission.Status.SUBMITTED] = "Done"
        status_classes = {
            ActivitySubmission.Status.MISSING: "badge-high",
            ActivitySubmission.Status.SUBMITTED: "badge-info",
            ActivitySubmission.Status.LATE: "badge-moderate",
            ActivitySubmission.Status.GRADED: "badge-low",
            ActivitySubmission.Status.EXCUSED: "badge-neutral",
        }
        pending_count = 0
        for submission in submissions:
            submission.pending = (
                submission.status == ActivitySubmission.Status.MISSING
                and submission.activity.due_date > today
            )
            if submission.pending:
                pending_count += 1
            submission.display_status = (
                "Not yet due"
                if submission.pending
                else status_labels.get(submission.status, submission.status)
            )
            submission.status_class = (
                "badge-neutral"
                if submission.pending
                else status_classes.get(submission.status, "badge-neutral")
            )
        activity_summary = services.summarize_submissions(
            student.activity_submissions.filter(activity__is_archived=False)
        )
        activity_summary["pending"] = pending_count
        activity_summary["missing"] = max(
            activity_summary["missing"] - pending_count, 0
        )
        due_total = max(activity_summary["total"] - pending_count, 0)
        activity_summary["rate"] = (
            round(activity_summary["completed"] / due_total * 100, 1)
            if due_total
            else 0
        )
        activity_summary["rate_display"] = (
            f"{activity_summary['rate']}%" if due_total else "—"
        )
        context["activity_summary"] = activity_summary
        context["missing_activities"] = [
            submission
            for submission in submissions
            if submission.status == ActivitySubmission.Status.MISSING
            and not submission.pending
        ][:5]
        context["recent_submissions"] = submissions[:5]
        return context


class GradeCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = AcademicRecord
    form_class = AcademicRecordForm
    template_name = "analytics/academic_record_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "grade.created", f"{self.object.student_id} {self.object.subject} {self.object.term}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class AttributeCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = StudentAttribute
    form_class = StudentAttributeForm
    template_name = "analytics/attribute_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "attribute.created", f"{self.object.student_id} {self.object.school_year} {self.object.term}")
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class InterventionListView(StaffMixin, ListView):
    model = Intervention
    template_name = "analytics/intervention_list.html"
    context_object_name = "interventions"
    paginate_by = 10

    def get_queryset(self):
        queryset = permissions.scoped_queryset(
            self.request.user, Intervention.objects.select_related("student")
        ).order_by("-created_at")
        status = self._validated_status()
        if status:
            queryset = queryset.filter(status=status)
        return queryset

    def _validated_status(self):
        if not hasattr(self, "_clean_status"):
            self._clean_status = query_filters.clean_filter_value(
                self.request.GET.get("status"),
                Intervention.Status.choices,
                self.request,
                "Status",
            )
        return self._clean_status

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Intervention.Status.choices
        context["current_status"] = self._validated_status()
        scope = permissions.visible_students(self.request.user)
        effectiveness = services.intervention_effectiveness(
            scope, context["current_status"]
        )
        outcomes = services.intervention_outcome_summary(
            scope, context["current_status"]
        )
        eff_page = Paginator(effectiveness, 10).get_page(
            self.request.GET.get("eff_page")
        )
        eff_params = self.request.GET.copy()
        eff_params.pop("eff_page", None)
        status = context["current_status"]
        if status:
            eff_params["status"] = status
        else:
            eff_params.pop("status", None)
        context["effectiveness"] = eff_page.object_list
        context["effectiveness_page"] = eff_page
        context["effectiveness_query"] = eff_params.urlencode()
        context["outcomes"] = outcomes
        context["outcome_interpretation"] = services.outcome_interpretation(outcomes)
        context["pagination_query"] = self._query_without_page()
        return context

    def _query_without_page(self):
        params = self.request.GET.copy()
        params.pop("page", None)
        status = self._validated_status()
        if status:
            params["status"] = status
        else:
            params.pop("status", None)
        return params.urlencode()


class InterventionCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = Intervention
    form_class = InterventionForm
    template_name = "analytics/intervention_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "intervention.created", f"#{self.object.pk} {self.object.student}")
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.INTERVENTION,
            f"New intervention for {self.object.student.full_name}",
            f"{self.object.get_intervention_type_display()}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("intervention_list")


class InterventionUpdateView(ScopedStudentFormMixin, ScopedStudentObjectMixin, StaffMixin, UpdateView):
    model = Intervention
    form_class = InterventionForm
    template_name = "analytics/intervention_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "intervention.updated", f"#{self.object.pk} {self.object.student}")
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.INTERVENTION,
            f"Intervention updated: {self.object.student.full_name}",
            f"{self.object.get_intervention_type_display()} ({self.object.get_status_display()})",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("intervention_list")


class StudentExportView(StaffMixin, View):
    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="students.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "LRN",
                "Full Name",
                "Sex",
                "Grade Level",
                "Strand",
                "Section",
                "School Year",
                "Enrollment Status",
                "Latest Risk Level",
                "Risk Score",
            ]
        )
        scope = permissions.visible_students(request.user)
        latest = services.latest_predictions(scope)
        risk_map = {
            pred["student_id"]: pred
            for pred in latest.values("student_id", "risk_level", "risk_score")
        }
        for student in scope.order_by("last_name", "first_name"):
            pred = risk_map.get(student.pk)
            writer.writerow(
                [
                    student.lrn,
                    student.full_name,
                    student.get_sex_display(),
                    student.grade_level,
                    student.strand,
                    student.section,
                    student.school_year,
                    student.get_enrollment_status_display(),
                    pred["risk_level"] if pred else "",
                    pred["risk_score"] if pred else "",
                ]
            )
        return response


class PredictionExportView(StaffMixin, View):
    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="risk_predictions.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "LRN",
                "Full Name",
                "Strand",
                "Section",
                "School Year",
                "Term",
                "Risk Level",
                "Risk Score",
                "Probability",
                "Model Version",
                "Predicted At",
            ]
        )
        for pred in (
            services.latest_predictions(permissions.visible_students(request.user))
            .select_related("student")
            .order_by("-risk_score")
        ):
            writer.writerow(
                [
                    pred.student.lrn,
                    pred.student.full_name,
                    pred.student.strand,
                    pred.student.section,
                    pred.school_year,
                    pred.term,
                    pred.risk_level,
                    pred.risk_score,
                    pred.probability,
                    pred.model_version,
                    pred.predicted_at.strftime("%Y-%m-%d %H:%M"),
                ]
            )
        return response


class StudentImportView(StaffMixin, View):
    def get(self, request):
        return render(
            request, "analytics/student_import.html", {"form": CSVImportForm()}
        )

    def post(self, request):
        form = CSVImportForm(request.POST, request.FILES)
        created = 0
        duplicates = 0
        missing = 0
        malformed = []
        if form.is_valid():
            text = request.FILES["csv_file"].read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            seen_lrns = set(
                Student.objects.values_list("lrn", flat=True)
            )
            for row_number, row in enumerate(reader, start=2):
                lrn = (row.get("lrn") or "").strip()
                if not lrn:
                    missing += 1
                    continue
                if lrn in seen_lrns:
                    duplicates += 1
                    continue

                # Use the same typed validation as the manual student form so
                # CSV rows cannot bypass LRN, date, or school-year rules.
                row_data = {
                    "lrn": lrn,
                    "first_name": (row.get("first_name") or "").strip(),
                    "middle_name": (row.get("middle_name") or "").strip(),
                    "last_name": (row.get("last_name") or "").strip(),
                    "sex": (row.get("sex") or "").strip().upper()[:1] or "M",
                    "birth_date": (row.get("birth_date") or "2007-01-01").strip(),
                    "grade_level": (row.get("grade_level") or "11").strip(),
                    "strand": (row.get("strand") or "GAS").strip().upper(),
                    "section": (row.get("section") or "N/A").strip(),
                    "school_year": (row.get("school_year") or "2025-2026").strip(),
                    "enrollment_status": (
                        row.get("enrollment_status") or "ENROLLED"
                    ).strip().upper(),
                }
                row_form = StudentForm(row_data)
                if not row_form.is_valid():
                    errors = "; ".join(
                        f"{field}: {' '.join(messages)}"
                        for field, messages in row_form.errors.items()
                    )
                    malformed.append(f"row {row_number}: {errors}")
                    continue
                try:
                    imported = row_form.save()
                except Exception as exc:
                    malformed.append(f"row {row_number}: {exc}")
                    continue
                if permissions.is_teacher(request.user):
                    imported.teachers.add(request.user)
                seen_lrns.add(lrn)
                created += 1
        return render(
            request,
            "analytics/student_import.html",
            {
                "form": form,
                "created": created,
                "duplicates": duplicates,
                "missing": missing,
                "malformed": malformed[:5],
            },
        )


@login_required
@role_required(User.Role.STUDENT)
def student_dashboard(request):
    student = Student.objects.filter(user=request.user).first()
    if student is None:
        return render(request, "analytics/student_dashboard.html", {"student": None})
    context = {
        "student": student,
        "latest_prediction": student.risk_predictions.order_by("-predicted_at").first(),
        "attributes": student.attributes.order_by("-school_year", "-term").first(),
        "records": student.academic_records.order_by("term", "subject"),
        "interventions": student.interventions.order_by("-created_at"),
        "trend": services.grade_trend_points(student),
    }
    return render(request, "analytics/student_dashboard.html", context)


@login_required
@role_required(User.Role.PARENT)
def parent_dashboard(request):
    guardian = getattr(request.user, "guardian_profile", None)
    if guardian is None:
        return render(
            request,
            "analytics/parent_dashboard.html",
            {"guardian": None, "students": None},
        )
    children = list(guardian.students.all())
    latest = services.latest_predictions()
    risk_map = {
        pred["student_id"]: pred
        for pred in latest.values("student_id", "risk_level", "risk_score")
    }
    rows = []
    today = timezone.localdate()
    for student in children:
        submissions = student.activity_submissions.filter(
            activity__is_archived=False
        )
        rows.append(
            {
                "student": student,
                "prediction": risk_map.get(student.pk),
                "consent": getattr(student, "consent", None),
                "missing_count": submissions.filter(
                    status=ActivitySubmission.Status.MISSING,
                    activity__due_date__lte=today,
                ).count(),
                "pending_count": submissions.filter(
                    status=ActivitySubmission.Status.MISSING,
                    activity__due_date__gt=today,
                ).count(),
            }
        )
    context = {
        "guardian": guardian,
        "student_rows": rows,
    }
    return render(request, "analytics/parent_dashboard.html", context)

class InsightsView(StaffMixin, View):
    def get(self, request):
        scope = permissions.visible_students(request.user)
        sections = list(services.section_risk_summary(scope))
        subjects = list(services.weakest_subjects(scope=scope))
        totals = services.risk_totals(scope)
        weakest = subjects[0] if subjects else None
        context = {
            "sections": sections,
            "subjects": subjects,
            "subject_max": max((row["at_risk_count"] for row in subjects), default=1),
            "school_year": services.current_school_year(),
            # Advisers (guidance) and admins get the subject-at-risk insight.
            "can_view_subject_insight": permissions.can_manage_all_students(
                request.user
            ),
            "weakest_subject": weakest,
            "risk_interpretation": services.risk_interpretation(totals),
            "section_interpretation": services.group_risk_interpretation(
                sections, "student__section", "section"
            ),
            "subject_interpretation": services.subject_interpretation(weakest),
        }
        return render(request, "analytics/insights.html", context)


class SubjectOverviewView(StaffMixin, View):
    """Overview of one subject, defined by how many students are at risk in it."""

    template_name = "analytics/subject_overview.html"

    def get(self, request, subject):
        overview = services.subject_overview(
            subject, permissions.visible_students(request.user)
        )
        if overview is None:
            raise Http404("Subject not found for this user.")
        page_obj = Paginator(overview["students"], 10).get_page(
            request.GET.get("page")
        )
        params = request.GET.copy()
        params.pop("page", None)
        context = {
            "overview": overview,
            "page_obj": page_obj,
            "student_rows": page_obj.object_list,
            "pagination_query": params.urlencode(),
            "school_year": services.current_school_year(),
        }
        return render(request, self.template_name, context)


class RecommendationRosterView(StaffMixin, View):
    paginate_by = 10

    def get(self, request):
        scope = permissions.visible_students(request.user)
        high_risk = (
            services.latest_predictions(scope)
            .filter(risk_level="HIGH")
            .select_related("student")
        )
        total_high = high_risk.count()
        all_sections = query_filters.distinct_values(scope, "section")
        raw_filters = {
            "q": query_filters.clean_search(request.GET.get("q")),
            "strand": query_filters.clean_filter_value(
                request.GET.get("strand"), Student.Strand.choices, request, "Strand"
            ),
            "section": query_filters.clean_filter_value(
                request.GET.get("section"), all_sections, request, "Section"
            ),
            "grade_level": query_filters.clean_filter_value(
                request.GET.get("grade_level"),
                Student.GradeLevel.choices,
                request,
                "Grade level",
            ),
        }
        extra = {"pk__in": high_risk.values("student_id")}
        filters, facets = query_filters.resolve_student_filters(
            scope, raw_filters, extra=extra
        )
        detail = high_risk
        if filters["q"]:
            detail = detail.filter(
                Q(student__first_name__icontains=filters["q"])
                | Q(student__last_name__icontains=filters["q"])
                | Q(student__lrn__icontains=filters["q"])
            )
        if filters["strand"]:
            detail = detail.filter(student__strand=filters["strand"])
        if filters["section"]:
            detail = detail.filter(student__section=filters["section"])
        if filters["grade_level"]:
            detail = detail.filter(student__grade_level=filters["grade_level"])
        detail = detail.order_by("student__strand", "student__section", "-risk_score")

        page_obj = Paginator(detail, self.paginate_by).get_page(
            request.GET.get("page")
        )
        params = request.GET.copy()
        params.pop("page", None)
        for key, value in filters.items():
            if value:
                params[key] = value
            else:
                params.pop(key, None)
        context = {
            "rows": page_obj.object_list,
            "page_obj": page_obj,
            "pagination_query": params.urlencode(),
            "filters": filters,
            "strands": query_filters.filtered_choices(
                Student.Strand.choices, facets["strand"]
            ),
            "sections": facets["section"],
            "grade_levels": query_filters.filtered_choices(
                Student.GradeLevel.choices, facets["grade_level"]
            ),
            "recommendations": services.recommended_interventions("HIGH"),
            "school_year": services.current_school_year(),
            "total_high": total_high,
        }
        return render(request, "analytics/recommendation_roster.html", context)


class StudentReportView(AccessStudentMixin, StaffMixin, DetailView):
    model = Student
    template_name = "analytics/student_report.html"
    context_object_name = "student"

    def get_context_data(self, **kwargs):
        # pyrefly: ignore [invalid-super-call]
        context = super().get_context_data(**kwargs)
        student = self.object
        latest_prediction = student.risk_predictions.order_by("-predicted_at").first()
        grades_by_subject = {}
        for record in student.academic_records.order_by("subject", "term"):
            grades_by_subject.setdefault(record.subject, {"Q1": None, "Q2": None, "Q3": None, "Q4": None})
            grades_by_subject[record.subject][record.term] = record.grade
        context["latest_prediction"] = latest_prediction
        context["predictions"] = student.risk_predictions.order_by("-predicted_at")[:4]
        context["risk_trend"] = services.risk_trend_points(student)
        context["attributes"] = student.attributes.order_by("-school_year", "-term").first()
        context["records"] = student.academic_records.order_by("school_year", "term", "subject")
        context["interventions"] = student.interventions.order_by("-created_at")
        context["grades_by_subject"] = grades_by_subject
        context["recommendations"] = (
            services.recommended_interventions(latest_prediction.risk_level)
            if latest_prediction
            else None
        )
        return context


class AttendanceListView(StaffMixin, View):
    """Daily attendance register with a per-page bulk save."""

    template_name = "analytics/attendance_list.html"
    paginate_by = 10

    def get(self, request):
        return self._render(request)

    def post(self, request):
        selected_date = parse_date((request.POST.get("date") or "").strip())
        if selected_date is None:
            messages.error(request, "Enter a valid attendance date before saving.")
            return redirect(self._return_url(request))

        valid_statuses = set(AttendanceRecord.Status.values)
        visible = permissions.visible_students(request.user)
        posted_ids = request.POST.getlist("student_ids")
        students = list(visible.filter(pk__in=posted_ids))
        if not students:
            messages.warning(
                request, "No students were selected, so nothing was saved."
            )
            return redirect(self._return_url(request))
        saved = 0
        with transaction.atomic():
            for student in students:
                raw_status = (request.POST.get(f"status_{student.pk}") or "").strip()
                remarks = (request.POST.get(f"remarks_{student.pk}") or "").strip()[:200]
                if not raw_status:
                    AttendanceRecord.objects.filter(
                        student=student, date=selected_date
                    ).delete()
                    continue
                if raw_status not in valid_statuses:
                    continue
                AttendanceRecord.objects.update_or_create(
                    student=student,
                    date=selected_date,
                    defaults={
                        "status": raw_status,
                        "remarks": remarks,
                        "recorded_by": request.user,
                    },
                )
                saved += 1
        log_activity(
            request.user,
            "attendance.saved",
            f"{selected_date} - {saved} students",
        )
        messages.success(
            request,
            f"Attendance saved for {saved} student(s) on {selected_date:%b %d, %Y}.",
        )
        return redirect(self._return_url(request))

    def _return_url(self, request):
        url = reverse("attendance_list")
        query = (request.POST.get("return_query") or "").strip()
        return f"{url}?{query}" if query else url

    def _selected_date(self):
        raw = (self.request.GET.get("date") or "").strip()
        if not raw:
            return timezone.localdate()
        parsed = parse_date(raw)
        if parsed is None:
            messages.warning(
                self.request,
                "Invalid date value was ignored. Showing today's attendance.",
            )
            return timezone.localdate()
        return parsed

    def _validated_filters(self):
        scope = permissions.visible_students(self.request.user)
        raw = {
            "q": query_filters.clean_search(self.request.GET.get("q")),
            "strand": query_filters.clean_filter_value(
                self.request.GET.get("strand"),
                Student.Strand.choices,
                self.request,
                "Strand",
            ),
            "section": query_filters.clean_filter_value(
                self.request.GET.get("section"),
                query_filters.distinct_values(scope, "section"),
                self.request,
                "Section",
            ),
            "grade_level": query_filters.clean_filter_value(
                self.request.GET.get("grade_level"),
                Student.GradeLevel.choices,
                self.request,
                "Grade level",
            ),
        }
        return query_filters.resolve_student_filters(scope, raw)

    def _validated_status(self):
        allowed = [*AttendanceRecord.Status.values, "UNRECORDED"]
        return query_filters.clean_filter_value(
            self.request.GET.get("status"),
            allowed,
            self.request,
            "Attendance status",
        )

    def _render(self, request):
        selected_date = self._selected_date()
        filters, facets = self._validated_filters()
        base = query_filters.apply_student_filters(
            permissions.visible_students(request.user), filters
        ).order_by("last_name", "first_name")

        records = AttendanceRecord.objects.filter(
            student_id=OuterRef("pk"), date=selected_date
        )
        students = base.annotate(
            attendance_status=Subquery(records.values("status")[:1]),
            attendance_remarks=Subquery(records.values("remarks")[:1]),
        )

        status_filter = self._validated_status()
        summary = {value: 0 for value in AttendanceRecord.Status.values}
        summary["UNRECORDED"] = 0
        day_records = AttendanceRecord.objects.filter(
            student__in=base, date=selected_date
        )
        for row in day_records.values("status").annotate(count=Count("id")):
            if row["status"] in summary:
                summary[row["status"]] = row["count"]
        total = base.count()
        recorded_total = sum(
            summary[value] for value in AttendanceRecord.Status.values
        )
        summary["UNRECORDED"] = max(total - recorded_total, 0)
        attendance_rate = (
            round(
                (summary["PRESENT"] + summary["LATE"]) / recorded_total * 100, 1
            )
            if recorded_total
            else 0
        )

        if status_filter == "UNRECORDED":
            students = students.filter(attendance_status__isnull=True)
        elif status_filter:
            students = students.filter(attendance_status=status_filter)

        page_obj = Paginator(students, self.paginate_by).get_page(
            request.GET.get("page")
        )
        params = request.GET.copy()
        params.pop("page", None)
        for key in ("q", "grade_level", "strand", "section"):
            if filters[key]:
                params[key] = filters[key]
            else:
                params.pop(key, None)
        if status_filter:
            params["status"] = status_filter
        else:
            params.pop("status", None)
        params["date"] = selected_date.isoformat()
        pagination_query = params.urlencode()
        return_params = params.copy()
        return_params["page"] = page_obj.number
        return_query = return_params.urlencode()

        context = {
            "students": page_obj.object_list,
            "page_obj": page_obj,
            "pagination_query": pagination_query,
            "return_query": return_query,
            "selected_date": selected_date,
            "today": timezone.localdate(),
            "attendance_statuses": AttendanceRecord.Status.choices,
            "summary": summary,
            "summary_total": total,
            "recorded_total": recorded_total,
            "unrecorded": summary["UNRECORDED"],
            "attendance_rate": attendance_rate,
            "current_status": status_filter,
            "filters": {
                "q": filters["q"],
                "strand": filters["strand"],
                "section": filters["section"],
                "grade_level": filters["grade_level"],
            },
            "strands": query_filters.filtered_choices(
                Student.Strand.choices, facets["strand"]
            ),
            "sections": facets["section"],
            "grade_levels": query_filters.filtered_choices(
                Student.GradeLevel.choices, facets["grade_level"]
            ),
        }
        return render(request, self.template_name, context)


class ActivityListView(StaffMixin, View):
    """Section-level activities with completed and missing submission counts."""

    template_name = "analytics/activity_list.html"
    paginate_by = 10

    def _base_and_filters(self):
        scope = permissions.visible_students(self.request.user)
        base = ClassActivity.objects.all()
        if permissions.is_teacher(self.request.user):
            base = base.filter(submissions__student__in=scope).distinct()
        raw = {
            "q": query_filters.clean_search(self.request.GET.get("q")),
            "term": query_filters.clean_filter_value(
                self.request.GET.get("term"),
                AcademicRecord.Term.choices,
                self.request,
                "Term",
            ),
            "kind": query_filters.clean_filter_value(
                self.request.GET.get("kind"),
                ClassActivity.Kind.choices,
                self.request,
                "Activity type",
            ),
            "strand": query_filters.clean_filter_value(
                self.request.GET.get("strand"),
                Student.Strand.choices,
                self.request,
                "Strand",
            ),
            "section": query_filters.clean_filter_value(
                self.request.GET.get("section"),
                query_filters.distinct_values(base, "section"),
                self.request,
                "Section",
            ),
            "grade_level": query_filters.clean_filter_value(
                self.request.GET.get("grade_level"),
                Student.GradeLevel.choices,
                self.request,
                "Grade level",
            ),
            "subject": query_filters.clean_filter_value(
                self.request.GET.get("subject"),
                query_filters.distinct_values(base, "subject"),
                self.request,
                "Subject",
            ),
        }
        filters, facets = query_filters.resolve_activity_filters(base, raw)
        return scope, base, filters, facets

    def get(self, request):
        scope, base, filters, facets = self._base_and_filters()
        activities = query_filters.apply_activity_filters(base, filters)

        roster = (
            permissions.visible_students(request.user)
            .filter(
                grade_level=OuterRef("grade_level"),
                strand=OuterRef("strand"),
                section=OuterRef("section"),
                school_year=OuterRef("school_year"),
            )
            .order_by()
            .values("grade_level")
            .annotate(total=Count("pk"))
            .values("total")
        )

        def submission_count(*statuses):
            rows = ActivitySubmission.objects.filter(
                activity_id=OuterRef("pk"), student__in=scope
            )
            if statuses:
                rows = rows.filter(status__in=statuses)
            return (
                rows.order_by()
                .values("activity_id")
                .annotate(total=Count("pk"))
                .values("total")
            )

        today = timezone.localdate()
        activities = activities.annotate(
            roster_count=Coalesce(Subquery(roster), 0),
            completed_count=Coalesce(
                Subquery(
                    submission_count(*ClassActivity.COMPLETED_STATUSES)
                ),
                0,
            ),
            excused_count=Coalesce(
                Subquery(submission_count(ActivitySubmission.Status.EXCUSED)),
                0,
            ),
            late_count=Coalesce(
                Subquery(submission_count(ActivitySubmission.Status.LATE)),
                0,
            ),
            pending_count=Case(
                When(
                    due_date__gt=today,
                    then=Greatest(
                        ExpressionWrapper(
                            F("roster_count")
                            - F("completed_count")
                            - F("excused_count"),
                            output_field=IntegerField(),
                        ),
                        Value(0),
                    ),
                ),
                default=Value(0),
                output_field=IntegerField(),
            ),
        ).annotate(
            missing_count=Greatest(
                ExpressionWrapper(
                    F("roster_count")
                    - F("completed_count")
                    - F("excused_count")
                    - F("pending_count"),
                    output_field=IntegerField(),
                ),
                Value(0),
            )
        ).order_by("-due_date", "-id")

        only_missing = request.GET.get("missing") == "1"
        if only_missing:
            activities = activities.filter(missing_count__gt=0)

        totals = activities.aggregate(
            roster=Sum("roster_count"),
            completed=Sum("completed_count"),
            excused=Sum("excused_count"),
            late=Sum("late_count"),
            pending=Sum("pending_count"),
        )
        total = totals["roster"] or 0
        completed = totals["completed"] or 0
        excused = totals["excused"] or 0
        late = totals["late"] or 0
        pending = totals["pending"] or 0
        missing = max(total - completed - excused - pending, 0)
        due_total = max(total - pending, 0)
        summary = {
            "total": total,
            "completed": completed,
            "missing": missing,
            "excused": excused,
            "late": late,
            "pending": pending,
            "rate": round(completed / due_total * 100, 1) if due_total else 0,
            "rate_display": (
                f"{round(completed / due_total * 100, 1)}%" if due_total else "—"
            ),
        }

        page_obj = Paginator(activities, self.paginate_by).get_page(
            request.GET.get("page")
        )
        rows = list(page_obj.object_list)
        for activity in rows:
            due_count = max(activity.roster_count - activity.pending_count, 0)
            activity.completion_rate = (
                round(activity.completed_count / due_count * 100, 1)
                if due_count
                else 0
            )
            activity.rate_display = (
                f"{activity.completion_rate}%" if due_count else "—"
            )
            activity.can_manage = (
                request.user.is_superuser
                or request.user.role == User.Role.ADMIN
                or activity.created_by_id == request.user.id
            )

        params = request.GET.copy()
        params.pop("page", None)
        for key in ("q", "term", "kind", "strand", "section", "grade_level", "subject"):
            if filters[key]:
                params[key] = filters[key]
            else:
                params.pop(key, None)
        if only_missing:
            params["missing"] = "1"
        else:
            params.pop("missing", None)
        pagination_query = params.urlencode()

        context = {
            "activities": rows,
            "page_obj": page_obj,
            "pagination_query": pagination_query,
            "summary": summary,
            "filters": filters,
            "only_missing": only_missing,
            "terms": AcademicRecord.Term.choices,
            "kinds": ClassActivity.Kind.choices,
            "strands": query_filters.filtered_choices(
                Student.Strand.choices, facets["strand"]
            ),
            "sections": facets["section"],
            "subjects": facets["subject"],
            "grade_levels": query_filters.filtered_choices(
                Student.GradeLevel.choices, facets["grade_level"]
            ),
        }
        return render(request, self.template_name, context)


class ActivityCreateView(StaffMixin, CreateView):
    model = ClassActivity
    form_class = ClassActivityForm
    template_name = "analytics/activity_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["visible_students"] = permissions.visible_students(self.request.user)
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = permissions.visible_students(self.request.user)
        subjects = set(query_filters.distinct_subjects(scope))
        subjects.update(
            ClassActivity.objects.filter(created_by=self.request.user)
            .exclude(subject="")
            .values_list("subject", flat=True)
        )
        context["subject_suggestions"] = sorted(subjects, key=str.lower)
        context["default_grace_days"] = services.get_setting("late_grace_days", "0")
        return context

    def get_initial(self):
        initial = super().get_initial()
        initial.setdefault("school_year", services.current_school_year())
        initial.setdefault("term", AcademicRecord.Term.Q2)
        initial.setdefault("kind", ClassActivity.Kind.ASSIGNMENT)
        initial.setdefault("due_date", timezone.localdate())
        for key in ("grade_level", "strand", "section", "subject", "term", "school_year"):
            value = self.request.GET.get(key)
            if value:
                initial[key] = value
        return initial

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        with transaction.atomic():
            response = super().form_valid(form)
            roster = list(
                permissions.visible_students(self.request.user).filter(
                    grade_level=self.object.grade_level,
                    strand=self.object.strand,
                    section=self.object.section,
                    school_year=self.object.school_year,
                )
            )
            ActivitySubmission.objects.bulk_create(
                [
                    ActivitySubmission(activity=self.object, student=student)
                    for student in roster
                ],
                ignore_conflicts=True,
            )
            log_activity(
                self.request.user,
                "activity.created",
                f"#{self.object.pk} {self.object.title}",
                activity=self.object,
            )
            services.notify_activity_created(self.object, roster)
        messages.success(
            self.request,
            f"Activity created. {len(roster)} student(s) start as Missing.",
        )
        return response

    def get_success_url(self):
        return reverse("activity_detail", kwargs={"pk": self.object.pk})


class ActivityManageMixin(StaffMixin):
    """Allow only the activity creator or an administrator to change it."""

    def get_activity(self):
        activity = get_object_or_404(ClassActivity, pk=self.kwargs["pk"])
        allowed = (
            self.request.user.is_superuser
            or self.request.user.role == User.Role.ADMIN
            or activity.created_by_id == self.request.user.id
        )
        if not allowed:
            raise PermissionDenied
        return activity

    def get_object(self, queryset=None):
        return self.get_activity()


class ActivityUpdateView(ActivityManageMixin, UpdateView):
    model = ClassActivity
    form_class = ClassActivityForm
    template_name = "analytics/activity_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["visible_students"] = permissions.visible_students(self.request.user)
        kwargs["lock_class"] = True
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["highest_recorded_score"] = self.object.submissions.aggregate(
            highest=Max("score")
        )["highest"]
        context["default_grace_days"] = services.get_setting("late_grace_days", "0")
        return context

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            log_activity(
                self.request.user,
                "activity.updated",
                f"#{self.object.pk} {self.object.title}",
                activity=self.object,
            )
        messages.success(self.request, "Activity updated.")
        return response

    def get_success_url(self):
        return reverse("activity_detail", kwargs={"pk": self.object.pk})


class ActivityDeleteView(ActivityManageMixin, DeleteView):
    model = ClassActivity
    template_name = "analytics/activity_delete.html"
    context_object_name = "activity"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["submission_count"] = self.object.submissions.count()
        return context

    def form_valid(self, form):
        activity = self.object
        activity.is_archived = True
        activity.archived_at = timezone.now()
        activity.save(update_fields=["is_archived", "archived_at", "updated_at"])
        log_activity(
            self.request.user,
            "activity.archived",
            f"#{activity.pk} {activity.title} ({activity.section})",
            activity=activity,
        )
        messages.success(
            self.request,
            f"Activity “{activity.title}” archived. You can restore it from Archived.",
        )
        return redirect(self.get_success_url())

    def get_success_url(self):
        return reverse("activity_list")


class ActivityRestoreView(StaffMixin, View):
    """Restore an archived activity without touching its submissions."""

    def post(self, request, pk):
        activity = get_object_or_404(ClassActivity.all_objects, pk=pk)
        allowed = (
            request.user.is_superuser
            or request.user.role == User.Role.ADMIN
            or activity.created_by_id == request.user.id
        )
        if not allowed:
            raise PermissionDenied
        activity.is_archived = False
        activity.archived_at = None
        activity.save(update_fields=["is_archived", "archived_at", "updated_at"])
        log_activity(
            request.user,
            "activity.restored",
            f"#{activity.pk} {activity.title} ({activity.section})",
            activity=activity,
        )
        messages.success(request, f"Activity “{activity.title}” restored.")
        return redirect("activity_detail", pk=activity.pk)


class ActivityArchivedListView(StaffMixin, View):
    template_name = "analytics/activity_archived.html"

    def get(self, request):
        activities = ClassActivity.all_objects.filter(is_archived=True)
        if not (
            request.user.is_superuser or request.user.role == User.Role.ADMIN
        ):
            activities = activities.filter(created_by=request.user)
        rows = [
            {
                "activity": activity,
                "submission_count": activity.submissions.count(),
                "can_restore": (
                    request.user.is_superuser
                    or request.user.role == User.Role.ADMIN
                    or activity.created_by_id == request.user.id
                ),
            }
            for activity in activities.select_related("created_by").order_by(
                "-archived_at", "-id"
            )
        ]
        return render(
            request, self.template_name, {"rows": rows, "count": len(rows)}
        )


class ActivityExportView(StaffMixin, View):
    """Download every submission for one activity as a CSV score sheet."""

    def get(self, request, pk):
        activity = get_object_or_404(ClassActivity, pk=pk)
        roster = activity_roster(request.user, activity)
        if not roster.exists():
            raise PermissionDenied
        submissions = {
            submission.student_id: submission
            for submission in ActivitySubmission.objects.filter(
                activity=activity, student__in=roster
            ).select_related("student")
        }
        status_labels = dict(ActivitySubmission.Status.choices)
        status_labels[ActivitySubmission.Status.SUBMITTED] = "Done"

        def safe(value):
            text = "" if value is None else str(value)
            if text[:1] in ("=", "+", "-", "@"):
                return "'" + text
            return text

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        filename = f"activity-{activity.pk}-{activity.due_date:%Y%m%d}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [
                "Student",
                "LRN",
                "Status",
                "Score",
                "Max score",
                "Submitted at",
                "Remarks",
            ]
        )
        for student in roster.order_by("last_name", "first_name"):
            submission = submissions.get(student.pk)
            status = submission.status if submission else ActivitySubmission.Status.MISSING
            submitted_at = ""
            if submission and submission.submitted_at:
                submitted_at = timezone.localtime(submission.submitted_at).strftime(
                    "%Y-%m-%d %H:%M"
                )
            writer.writerow(
                [
                    safe(student.full_name),
                    safe(student.lrn),
                    status_labels.get(status, status),
                    safe(submission.score if submission else ""),
                    safe(activity.max_score),
                    submitted_at,
                    safe(submission.remarks if submission else ""),
                ]
            )
        return response


class ActivityDetailView(StaffMixin, View):
    template_name = "analytics/activity_detail.html"
    paginate_by = 10

    def _activity_and_roster(self):
        activity = get_object_or_404(ClassActivity, pk=self.kwargs["pk"])
        roster = activity_roster(self.request.user, activity)
        if not roster.exists():
            raise PermissionDenied
        return activity, roster

    def _return_url(self, request):
        url = reverse("activity_detail", kwargs={"pk": self.kwargs["pk"]})
        query = (request.POST.get("return_query") or "").strip()
        return f"{url}?{query}" if query else url

    def get(self, request, pk):
        activity, roster = self._activity_and_roster()
        all_roster = roster
        roster_total = all_roster.count()
        submissions = ActivitySubmission.objects.filter(
            activity=activity, student__in=all_roster
        )

        summary = services.summarize_submissions(submissions)
        roster_missing = summary["missing"] + max(roster_total - summary["total"], 0)
        today = timezone.localdate()
        pending_count = 0
        if activity.due_date > today:
            pending_count = max(
                roster_total - summary["completed"] - summary["excused"], 0
            )
        summary["pending"] = pending_count
        summary["missing"] = max(roster_missing - pending_count, 0)
        summary["total"] = roster_total
        due_total = max(roster_total - pending_count, 0)
        summary["rate"] = (
            round(summary["completed"] / due_total * 100, 1) if due_total else 0
        )
        summary["rate_display"] = f"{summary['rate']}%" if due_total else "—"

        status_filter = query_filters.clean_filter_value(
            request.GET.get("status"),
            ActivitySubmission.Status.choices,
            request,
            "Submission status",
        )
        search = query_filters.clean_search(request.GET.get("q"))
        if search:
            roster = roster.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(lrn__icontains=search)
            )
        if status_filter == "MISSING":
            already_complete = submissions.exclude(status="MISSING").values(
                "student_id"
            )
            roster = roster.exclude(pk__in=already_complete)
        elif status_filter:
            roster = roster.filter(
                pk__in=submissions.filter(status=status_filter).values("student_id")
            )

        page_obj = Paginator(
            roster.order_by("last_name", "first_name"), self.paginate_by
        ).get_page(request.GET.get("page"))
        page_students = list(page_obj.object_list)
        submission_map = {
            submission.student_id: submission
            for submission in submissions.filter(student__in=page_students)
        }
        status_labels = dict(ActivitySubmission.Status.choices)
        status_labels[ActivitySubmission.Status.SUBMITTED] = "Done"
        status_classes = {
            ActivitySubmission.Status.MISSING: "badge-high",
            ActivitySubmission.Status.SUBMITTED: "badge-info",
            ActivitySubmission.Status.LATE: "badge-moderate",
            ActivitySubmission.Status.GRADED: "badge-low",
            ActivitySubmission.Status.EXCUSED: "badge-neutral",
        }
        rows = []
        for student in page_students:
            submission = submission_map.get(student.pk)
            status = (
                submission.status
                if submission is not None
                else ActivitySubmission.Status.MISSING
            )
            is_pending = activity.due_date > today and status == (
                ActivitySubmission.Status.MISSING
            )
            received_on = None
            if submission is not None:
                if submission.submitted_at is not None:
                    received_on = timezone.localdate(submission.submitted_at)
                elif status in ActivitySubmission.COMPLETED_STATUSES:
                    # Legacy rows saved before submitted_at was tracked keep
                    # their original on-time/late interpretation when edited.
                    received_on = activity.due_date
                    if status == ActivitySubmission.Status.LATE:
                        received_on += timedelta(days=1)
            rows.append(
                {
                    "student": student,
                    "submission": submission,
                    "status": status,
                    "status_label": (
                        "Not yet due"
                        if is_pending
                        else status_labels.get(status, status)
                    ),
                    "status_class": (
                        "badge-neutral"
                        if is_pending
                        else status_classes.get(status, "badge-neutral")
                    ),
                    "received": status in ActivitySubmission.COMPLETED_STATUSES,
                    "received_on": received_on,
                    "excused": status == ActivitySubmission.Status.EXCUSED,
                    "pending": is_pending,
                }
            )

        params = request.GET.copy()
        params.pop("page", None)
        if search:
            params["q"] = search
        else:
            params.pop("q", None)
        if status_filter:
            params["status"] = status_filter
        else:
            params.pop("status", None)
        pagination_query = params.urlencode()
        return_params = params.copy()
        return_params["page"] = page_obj.number
        return_query = return_params.urlencode()

        context = {
            "activity": activity,
            "rows": rows,
            "page_obj": page_obj,
            "pagination_query": pagination_query,
            "return_query": return_query,
            "summary": summary,
            "statuses": [
                (value, status_labels[value])
                for value, _label in ActivitySubmission.Status.choices
            ],
            "current_status": status_filter,
            "current_status_label": (
                status_labels.get(status_filter, status_filter)
                if status_filter
                else ""
            ),
            "search": search,
            "today": today,
            "late_grace_days": str(services.activity_grace_days(activity)),
            "history": ActivityLog.objects.filter(activity=activity)
            .select_related("user", "student")[:12],
            "can_manage": (
                request.user.is_superuser
                or request.user.role == User.Role.ADMIN
                or activity.created_by_id == request.user.id
            ),
        }
        return render(request, self.template_name, context)

    def post(self, request, pk):
        activity, roster = self._activity_and_roster()
        posted_ids = request.POST.getlist("student_ids")
        students = list(roster.filter(pk__in=posted_ids))
        if not students:
            messages.warning(request, "No students were selected, so nothing was saved.")
            return redirect(self._return_url(request))

        existing = {
            submission.student_id: submission
            for submission in ActivitySubmission.objects.filter(
                activity=activity, student__in=students
            )
        }
        parsed = []
        errors = []
        for student in students:
            remarks = (request.POST.get(f"remarks_{student.pk}") or "").strip()[:200]
            raw_score = (request.POST.get(f"score_{student.pk}") or "").strip()
            raw_state = (request.POST.get(f"state_{student.pk}") or "").strip().upper()
            if raw_state == "DONE":
                received = True
                excused = False
            elif raw_state == "MISSING":
                received = False
                excused = False
                raw_score = ""
            elif raw_state == "EXCUSED":
                received = False
                excused = True
                raw_score = ""
            else:
                received = f"received_{student.pk}" in request.POST
                excused = f"excused_{student.pk}" in request.POST
            if excused and not remarks:
                errors.append(
                    f"{student.full_name}: write a reason in Remarks for Excused"
                )
                continue
            current = existing.get(student.pk)
            old_status = current.status if current is not None else None
            old_score = current.score if current is not None else None
            old_remarks = current.remarks if current is not None else ""

            score = None
            if not excused and raw_score:
                try:
                    score = Decimal(raw_score)
                except InvalidOperation:
                    errors.append(f"{student.full_name}: invalid score")
                    continue
                if score < 0 or score > activity.max_score:
                    errors.append(
                        f"{student.full_name}: score must be between 0 and {activity.max_score}"
                    )
                    continue

            received_on = None
            if current is not None:
                if current.submitted_at is not None:
                    received_on = timezone.localdate(current.submitted_at)
                elif current.status in ActivitySubmission.COMPLETED_STATUSES:
                    received_on = activity.due_date
                    if current.status == ActivitySubmission.Status.LATE:
                        received_on += timedelta(days=1)

            status = services.automatic_submission_status(
                activity,
                score=score,
                received=received,
                excused=excused,
                received_on=received_on,
            )
            parsed.append(
                (
                    student,
                    status,
                    score,
                    remarks,
                    old_status,
                    old_score,
                    old_remarks,
                )
            )

        if errors:
            messages.error(
                request,
                "No changes saved. " + "; ".join(errors[:3]),
            )
            return redirect(self._return_url(request))

        status_text = dict(ActivitySubmission.Status.choices)
        status_text[ActivitySubmission.Status.SUBMITTED] = "Done"

        def describe_status(value):
            if value is None:
                return "New"
            return status_text.get(value, value)

        with transaction.atomic():
            for (
                student,
                status,
                score,
                remarks,
                old_status,
                old_score,
                old_remarks,
            ) in parsed:
                submission, _created = ActivitySubmission.objects.get_or_create(
                    activity=activity, student=student
                )
                submission.status = status
                submission.remarks = remarks
                submission.updated_by = request.user
                if status in ActivitySubmission.COMPLETED_STATUSES:
                    submission.score = score
                    if submission.submitted_at is None:
                        submission.submitted_at = timezone.now()
                else:
                    submission.score = None
                    submission.submitted_at = None
                submission.save()

                if (
                    old_status != status
                    or old_score != score
                    or old_remarks != remarks
                ):
                    parts = [
                        f"{student.full_name}: "
                        f"{describe_status(old_status)} → {describe_status(status)}"
                    ]
                    if old_score != score:
                        parts.append(
                            f"score {old_score if old_score is not None else '—'}"
                            f" → {score if score is not None else '—'}"
                            f" / {activity.max_score}"
                        )
                    if old_remarks != remarks:
                        parts.append(
                            f"remarks: {old_remarks or '—'} → {remarks or '—'}"
                        )
                    log_activity(
                        request.user,
                        "submission.updated",
                        "; ".join(parts),
                        activity=activity,
                        student=student,
                    )

        log_activity(
            request.user,
            "activity.updated",
            f"#{activity.pk} - {len(parsed)} submissions",
            activity=activity,
        )
        messages.success(
            request,
            f"Saved {len(parsed)} submission(s) for {activity.title}. "
            "Statuses were updated automatically.",
        )
        return redirect(self._return_url(request))


class ReportCardView(AccessStudentMixin, DetailView):
    """Printable DepEd-style report card built from grades, attendance, and activities."""

    model = Student
    template_name = "analytics/report_card.html"
    context_object_name = "student"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.object
        school_year = student.school_year
        terms, subject_rows, general_average = services.report_card_rows(
            student, school_year
        )

        submissions = student.activity_submissions.select_related("activity").filter(
            activity__school_year=school_year,
            activity__is_archived=False,
        )
        activity_by_subject = {}
        for submission in submissions:
            subject = submission.activity.subject
            row = activity_by_subject.setdefault(
                subject,
                {
                    "subject": subject,
                    "total": 0,
                    "completed": 0,
                    "missing": 0,
                    "excused": 0,
                },
            )
            row["total"] += 1
            if submission.status == ActivitySubmission.Status.MISSING:
                row["missing"] += 1
            elif submission.status == ActivitySubmission.Status.EXCUSED:
                row["excused"] += 1
            else:
                row["completed"] += 1

        context.update(
            {
                "school_year": school_year,
                "terms": terms,
                "subject_rows": subject_rows,
                "general_average": general_average,
                "passed": general_average is not None and general_average >= Decimal("75"),
                "attendance": services.summarize_attendance(
                    student.attendance_records.all()
                ),
                "activity_summary": services.summarize_submissions(submissions),
                "activity_by_subject": sorted(
                    activity_by_subject.values(), key=lambda row: row["subject"]
                ),
                "attributes": student.attributes.filter(
                    school_year=school_year
                ).order_by("-term").first(),
                "latest_prediction": student.risk_predictions.order_by(
                    "-predicted_at"
                ).first(),
            }
        )
        return context


class ReportCardExportView(AccessStudentMixin, StaffMixin, View):
    """Download the report card as a CSV spreadsheet."""

    def get_object(self, queryset=None):
        return get_object_or_404(Student, pk=self.kwargs["pk"])

    def get(self, request, pk):
        student = self.get_object()
        school_year = student.school_year
        terms, subject_rows, general_average = services.report_card_rows(
            student, school_year
        )
        attendance = services.summarize_attendance(student.attendance_records.all())

        def safe(value):
            text = "" if value is None else str(value)
            if text[:1] in ("=", "+", "-", "@"):
                return "'" + text
            return text

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        filename = f"report-card-{student.lrn}-{school_year}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(["Student", safe(student.full_name)])
        writer.writerow(["LRN", safe(student.lrn)])
        writer.writerow(
            [
                "Grade and section",
                f"Grade {student.grade_level} - {student.strand} {student.section}",
            ]
        )
        writer.writerow(["School year", safe(school_year)])
        writer.writerow([])
        writer.writerow(
            ["Learning Area", *terms, "Final", "Remarks"]
        )
        for row in subject_rows:
            writer.writerow(
                [
                    safe(row["subject"]),
                    *[safe(row[term.lower()]) for term in terms],
                    safe(row["final"]),
                    "Passed" if row["passed"] else "Failed",
                ]
            )
        writer.writerow([])
        writer.writerow(["General average", safe(general_average)])
        writer.writerow(["Attendance rate", f"{attendance['rate']}%"])
        writer.writerow(
            [
                "Attendance counts",
                f"Present {attendance['present']}, Late {attendance['late']}, "
                f"Absent {attendance['absent']}, Excused {attendance['excused']}",
            ]
        )
        return response


class RecommendationRosterExportView(StaffMixin, View):
    """Download all visible high-risk students and the first suggested step."""

    def get(self, request):
        scope = permissions.visible_students(request.user)
        high_risk = (
            services.latest_predictions(scope)
            .filter(risk_level="HIGH")
            .select_related("student")
            .order_by("student__last_name", "student__first_name")
        )
        recommendations = services.recommended_interventions("HIGH")
        first_step = recommendations[0][1] if recommendations else ""

        def safe(value):
            text = "" if value is None else str(value)
            if text[:1] in ("=", "+", "-", "@"):
                return "'" + text
            return text

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        filename = f"recommendation-roster-{services.current_school_year()}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(
            [
                "Student",
                "LRN",
                "Grade level",
                "Strand",
                "Section",
                "Risk score",
                "Risk level",
                "Suggested first step",
            ]
        )
        for prediction in high_risk:
            student = prediction.student
            writer.writerow(
                [
                    safe(student.full_name),
                    safe(student.lrn),
                    safe(student.grade_level),
                    safe(student.strand),
                    safe(student.section),
                    safe(prediction.risk_score),
                    safe(prediction.risk_level),
                    safe(first_step),
                ]
            )
        return response


class SchoolReportView(StaffMixin, View):
    paginate_by = 10

    def get(self, request):
        scope = permissions.visible_students(request.user)
        latest = services.latest_predictions(scope).select_related("student")

        # Summaries always cover every visible student. Only the detail table
        # below is filtered and paginated.
        summary = {}
        section_summary = {}
        for pred in latest:
            strand = pred.student.strand
            bucket = summary.setdefault(strand, {"low": 0, "moderate": 0, "high": 0, "total": 0})
            bucket[pred.risk_level.lower()] += 1
            bucket["total"] += 1
            section_key = f"{pred.student.grade_level}-{pred.student.strand}-{pred.student.section}"
            sec = section_summary.setdefault(section_key, {"label": f"{pred.student.strand} {pred.student.section}", "grade_level": pred.student.grade_level, "low": 0, "moderate": 0, "high": 0, "total": 0})
            sec[pred.risk_level.lower()] += 1
            sec["total"] += 1

        all_sections = query_filters.distinct_values(scope, "section")
        raw_filters = {
            "q": query_filters.clean_search(request.GET.get("q")),
            "risk": query_filters.clean_filter_value(
                request.GET.get("risk"),
                RiskPrediction.RiskLevel.choices,
                request,
                "Risk level",
            ),
            "strand": query_filters.clean_filter_value(
                request.GET.get("strand"), Student.Strand.choices, request, "Strand"
            ),
            "section": query_filters.clean_filter_value(
                request.GET.get("section"), all_sections, request, "Section"
            ),
            "grade_level": query_filters.clean_filter_value(
                request.GET.get("grade_level"),
                Student.GradeLevel.choices,
                request,
                "Grade level",
            ),
        }
        risk_ids = latest
        if raw_filters["risk"]:
            risk_ids = risk_ids.filter(risk_level=raw_filters["risk"])
        extra = {"pk__in": risk_ids.values("student_id")}
        filters, facets = query_filters.resolve_student_filters(
            scope, raw_filters, extra=extra
        )

        detail = latest
        if filters["risk"]:
            detail = detail.filter(risk_level=filters["risk"])
        if filters["strand"]:
            detail = detail.filter(student__strand=filters["strand"])
        if filters["section"]:
            detail = detail.filter(student__section=filters["section"])
        if filters["grade_level"]:
            detail = detail.filter(student__grade_level=filters["grade_level"])
        if filters["q"]:
            detail = detail.filter(
                Q(student__first_name__icontains=filters["q"])
                | Q(student__last_name__icontains=filters["q"])
                | Q(student__lrn__icontains=filters["q"])
            )
        detail = detail.order_by("student__strand", "student__section", "-risk_score")
        page_obj = Paginator(detail, self.paginate_by).get_page(request.GET.get("page"))
        params = request.GET.copy()
        params.pop("page", None)
        for key, value in filters.items():
            if value:
                params[key] = value
            else:
                params.pop(key, None)

        totals = services.risk_totals(scope)
        context = {
            "totals": totals,
            "school_year": services.current_school_year(),
            "summary": summary,
            "section_summary": section_summary,
            "rows": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
            "report_filters": filters,
            "report_query": params.urlencode(),
            "pagination_query": params.urlencode(),
            "risk_levels": RiskPrediction.RiskLevel.choices,
            "strands": query_filters.filtered_choices(
                Student.Strand.choices, facets["strand"]
            ),
            "sections": facets["section"],
            "grade_levels": query_filters.filtered_choices(
                Student.GradeLevel.choices, facets["grade_level"]
            ),
            "risk_interpretation": services.risk_interpretation(totals),
            "section_interpretation": services.group_risk_interpretation(
                list(section_summary.values()), "label", "section"
            ),
        }
        return render(request, "analytics/school_report.html", context)


class RetrainView(StaffMixin, View):
    def get(self, request):
        return render(
            request,
            "analytics/retrain.html",
            {
                "form": RetrainForm(),
                "current_importance": train.current_feature_importances(),
            },
        )

    def post(self, request):
        form = RetrainForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "analytics/retrain.html", {"form": form})
        try:
            text = request.FILES["csv_file"].read().decode("utf-8-sig")
            frame = pd.read_csv(io.StringIO(text))
            metrics = train.retrain_from_frame(frame)
            log_activity(request.user, "model.retrained", f"v{metrics['model_version']} acc {metrics['accuracy'] * 100:.2f}%")
            return render(request, "analytics/retrain.html", {"form": form, "metrics": metrics, "success": True})
        except ValueError as exc:
            form.add_error(None, str(exc))
            return render(request, "analytics/retrain.html", {"form": form})


class ActivityLogView(RoleRequiredMixin, ListView):
    model = ActivityLog
    template_name = "analytics/activity_log.html"
    context_object_name = "logs"
    paginate_by = 10

    roles = (User.Role.ADMIN,)

    def get_queryset(self):
        return ActivityLog.objects.select_related(
            "user", "activity", "student"
        ).order_by("-created_at")


def how_it_works(request):
    """Public explainer page -- linked from the landing page hero."""
    return render(request, "analytics/how_it_works.html")


class NotificationListView(LoginRequiredMixin, ListView):
    model = Notification
    template_name = "analytics/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 10

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = (
            Notification.objects.filter(user=self.request.user, is_read=False).count()
        )
        return context


@login_required
def notification_mark_read(request, pk):
    notification = get_object_or_404(
        Notification, pk=pk, user=request.user
    )
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    if notification.link:
        return redirect(notification.link)
    return redirect("notifications")


@login_required
def notification_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(
        is_read=True
    )
    return redirect("notifications")


def _visible_student_queryset(user):
    return permissions.visible_students(user)


class CaseNoteCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = CaseNote
    form_class = CaseNoteForm
    template_name = "analytics/casenote_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.kwargs.get("pk") or self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.author = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "casenote.created",
            f"#{self.object.pk} {self.object.student}",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.CONSENT,
            f"New case note for {self.object.student.full_name}",
            f"{self.object.get_category_display()}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("student_detail", kwargs={"pk": self.object.student_id})


class MeetingListView(StaffMixin, ListView):
    model = Meeting
    template_name = "analytics/meeting_list.html"
    context_object_name = "meetings"
    paginate_by = 10

    def get_queryset(self):
        queryset = permissions.scoped_queryset(
            self.request.user,
            Meeting.objects.select_related("student", "advisor", "created_by"),
        )
        status = self.request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by("scheduled_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Meeting.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        return context


class MeetingCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = Meeting
    form_class = MeetingForm
    template_name = "analytics/meeting_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "meeting.created",
            f"{self.object.student} {self.object.scheduled_at:%Y-%m-%d}",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.MEETING,
            f"Meeting scheduled for {self.object.student.full_name}",
            self.object.purpose,
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        if self.object.advisor and self.object.advisor != self.request.user:
            services.notify_user(
                self.object.advisor,
                Notification.Kind.MEETING,
                f"Meeting scheduled: {self.object.student.full_name}",
                self.object.purpose,
                reverse("meeting_list"),
            )
        return response

    def get_success_url(self):
        return reverse("meeting_list")


class MeetingUpdateView(ScopedStudentFormMixin, ScopedStudentObjectMixin, StaffMixin, UpdateView):
    model = Meeting
    form_class = MeetingForm
    template_name = "analytics/meeting_form.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "meeting.updated",
            f"#{self.object.pk} {self.object.student} ({self.object.status})",
        )
        services.notify_role(
            User.Role.PARENT,
            Notification.Kind.MEETING,
            f"Meeting updated: {self.object.student.full_name}",
            f"{self.object.get_status_display()} - {self.object.purpose}",
            reverse("student_detail", kwargs={"pk": self.object.student_id}),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("meeting_list")


class EscalationListView(StaffMixin, ListView):
    model = Escalation
    template_name = "analytics/escalation_list.html"
    context_object_name = "escalations"
    paginate_by = 10

    def get_queryset(self):
        queryset = permissions.scoped_queryset(
            self.request.user,
            Escalation.objects.select_related("student", "raised_by", "handled_by"),
        )
        status = self.request.GET.get("status")
        if status:
            queryset = queryset.filter(status=status)
        return queryset.order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Escalation.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        return context


class EscalationCreateView(ScopedStudentFormMixin, StaffMixin, CreateView):
    model = Escalation
    form_class = EscalationForm
    template_name = "analytics/escalation_form.html"

    def get_initial(self):
        initial = super().get_initial()
        student_id = self.request.GET.get("student")
        if student_id:
            initial["student"] = student_id
        return initial

    def form_valid(self, form):
        form.instance.raised_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "escalation.created",
            f"#{self.object.pk} {self.object.student}",
        )
        services.notify_role(
            User.Role.ADMIN,
            Notification.Kind.ESCALATION,
            f"Escalation raised: {self.object.student.full_name}",
            self.object.reason[:240],
            reverse("escalation_list"),
            self.object.student,
        )
        return response

    def get_success_url(self):
        return reverse("escalation_list")


class EscalationUpdateView(ScopedStudentFormMixin, ScopedStudentObjectMixin, StaffMixin, UpdateView):
    model = Escalation
    form_class = EscalationForm
    template_name = "analytics/escalation_form.html"

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.original_status = self.object.status
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        if self.original_status in ("OPEN", "IN_REVIEW") and form.cleaned_data["status"] == "RESOLVED":
            form.instance.handled_by = self.request.user
            form.instance.resolved_at = timezone.now()
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "escalation.updated",
            f"#{self.object.pk} {self.object.student} ({self.object.status})",
        )
        return response

    def get_success_url(self):
        return reverse("escalation_list")


class DataHealthView(RoleRequiredMixin, View):
    """Admin view of missing or stale records that weaken analytics."""

    template_name = "analytics/data_health.html"
    roles = (User.Role.ADMIN,)

    def get(self, request):
        students = Student.objects.filter(
            enrollment_status=Student.EnrollmentStatus.ENROLLED
        )
        school_year = services.current_school_year()
        latest = services.latest_predictions(students)
        predicted_ids = set(latest.values_list("student_id", flat=True))
        all_ids = set(students.values_list("pk", flat=True))
        stale_cutoff = timezone.now() - timedelta(days=30)
        stale_ids = set(
            latest.filter(predicted_at__lt=stale_cutoff).values_list(
                "student_id", flat=True
            )
        )

        metrics = [
            {
                "key": "grades",
                "title": "No grades this school year",
                "description": "Students with no academic record for the current school year.",
                "queryset": students.exclude(
                    academic_records__school_year=school_year
                ),
            },
            {
                "key": "attendance",
                "title": "No attendance records",
                "description": "Students with no attendance entry on file.",
                "queryset": students.filter(attendance_records__isnull=True),
            },
            {
                "key": "activities",
                "title": "No activity records this school year",
                "description": "Students with no submission for any activity in the current school year.",
                "queryset": students.exclude(
                    activity_submissions__activity__school_year=school_year
                ),
            },
            {
                "key": "teachers",
                "title": "No teacher assigned",
                "description": "Students who are not linked to any teacher and are invisible to teacher accounts.",
                "queryset": students.filter(teachers__isnull=True),
            },
            {
                "key": "predictions",
                "title": "No risk prediction yet",
                "description": "Students missing from the latest prediction run.",
                "queryset": students.exclude(pk__in=predicted_ids),
            },
            {
                "key": "stale",
                "title": "Stale risk prediction",
                "description": "Latest prediction is more than 30 days old.",
                "queryset": students.filter(pk__in=stale_ids),
            },
        ]
        rows = []
        for metric in metrics:
            queryset = metric["queryset"]
            rows.append(
                {
                    "key": metric["key"],
                    "title": metric["title"],
                    "description": metric["description"],
                    "count": queryset.count(),
                    "students": list(
                        queryset.order_by("last_name", "first_name")[:6]
                    ),
                }
            )

        context = {
            "school_year": school_year,
            "rows": rows,
            "student_count": len(all_ids),
            "predicted_count": len(predicted_ids),
            "archived_count": ClassActivity.all_objects.filter(
                is_archived=True
            ).count(),
            "issue_count": sum(1 for row in rows if row["count"]),
        }
        return render(request, self.template_name, context)


class SchoolYearRolloverView(RoleRequiredMixin, View):
    """Promote Grade 11 and graduate Grade 12 for the next school year."""

    template_name = "analytics/rollover.html"
    roles = (User.Role.ADMIN,)

    def _preview(self, next_year):
        enrolled = Student.objects.filter(
            enrollment_status=Student.EnrollmentStatus.ENROLLED
        )
        promote = enrolled.filter(grade_level=Student.GradeLevel.GRADE_11)
        graduate = enrolled.filter(grade_level=Student.GradeLevel.GRADE_12)
        return {
            "next_year": next_year,
            "promote_count": promote.count(),
            "graduate_count": graduate.count(),
            "enrolled_count": enrolled.count(),
            "promote_samples": list(
                promote.order_by("last_name", "first_name")[:6]
            ),
            "graduate_samples": list(
                graduate.order_by("last_name", "first_name")[:6]
            ),
        }

    def get(self, request):
        next_year = (
            (request.GET.get("next_year") or "").strip()
            or services.next_school_year()
        )
        context = self._preview(next_year)
        context["current_year"] = services.current_school_year()
        return render(request, self.template_name, context)

    def post(self, request):
        next_year = (request.POST.get("next_year") or "").strip()
        confirm = (request.POST.get("confirm") or "").strip()
        context = self._preview(next_year)
        context["current_year"] = services.current_school_year()
        if confirm != "ROLLOVER":
            messages.error(
                request, "Type ROLLOVER in the confirmation box to continue."
            )
            return render(request, self.template_name, context)
        parts = next_year.split("-")
        valid = (
            len(parts) == 2
            and all(len(part) == 4 and part.isdigit() for part in parts)
            and int(parts[1]) == int(parts[0]) + 1
        )
        if not valid:
            messages.error(
                request, "Enter the next school year in the form 2026-2027."
            )
            return render(request, self.template_name, context)
        if next_year == services.current_school_year():
            messages.error(request, "The next school year must be different.")
            return render(request, self.template_name, context)
        if not context["promote_count"] and not context["graduate_count"]:
            messages.warning(
                request,
                "No enrolled Grade 11 or Grade 12 students were found. Nothing changed.",
            )
            return render(request, self.template_name, context)

        promote_ids = list(
            Student.objects.filter(
                enrollment_status=Student.EnrollmentStatus.ENROLLED,
                grade_level=Student.GradeLevel.GRADE_11,
            ).values_list("pk", flat=True)
        )
        graduate_ids = list(
            Student.objects.filter(
                enrollment_status=Student.EnrollmentStatus.ENROLLED,
                grade_level=Student.GradeLevel.GRADE_12,
            ).values_list("pk", flat=True)
        )
        with transaction.atomic():
            if promote_ids:
                Student.objects.filter(pk__in=promote_ids).update(
                    grade_level=Student.GradeLevel.GRADE_12,
                    school_year=next_year,
                    updated_at=timezone.now(),
                )
            if graduate_ids:
                Student.objects.filter(pk__in=graduate_ids).update(
                    enrollment_status=Student.EnrollmentStatus.GRADUATED,
                    updated_at=timezone.now(),
                )
            SystemSetting.objects.update_or_create(
                key="school_year",
                defaults={
                    "value": next_year,
                    "description": "Current school year used across dashboards and reports",
                },
            )
            log_activity(
                request.user,
                "system.rollover",
                f"SY {next_year}: {len(promote_ids)} promoted, "
                f"{len(graduate_ids)} graduated",
            )
        messages.success(
            request,
            f"Rollover to {next_year} complete: {len(promote_ids)} promoted to Grade 12, "
            f"{len(graduate_ids)} marked Graduated.",
        )
        return redirect("data_health")


class NotificationSettingsView(RoleRequiredMixin, View):
    template_name = "analytics/settings.html"
    roles = (User.Role.ADMIN,)

    def get(self, request):
        services.ensure_settings()
        form = SystemSettingsForm(
            initial={
                "risk_threshold_high": services.get_setting("risk_threshold_high", "0.70"),
                "risk_threshold_moderate": services.get_setting("risk_threshold_moderate", "0.40"),
                "attendance_warning": services.get_setting("attendance_warning", "80"),
                "late_grace_days": services.get_setting("late_grace_days", "0"),
            }
        )
        return render(request, self.template_name, {"form": form, "current": services.get_setting})

    def post(self, request):
        form = SystemSettingsForm(request.POST)
        if form.is_valid():
            for key in ("risk_threshold_high", "risk_threshold_moderate", "attendance_warning"):
                value = form.cleaned_data[key]
                SystemSetting.objects.update_or_create(
                    key=key,
                    defaults={"value": str(value)},
                )
            SystemSetting.objects.update_or_create(
                key="late_grace_days",
                defaults={"value": str(form.cleaned_data.get("late_grace_days") or 0)},
            )
            log_activity(
                request.user,
                "settings.updated",
                "Risk thresholds and late grace period updated",
            )
            messages.success(
                request, "Risk thresholds and late grace period updated."
            )
            return redirect("settings")
        return render(request, self.template_name, {"form": form, "current": services.get_setting})


@login_required
@role_required(User.Role.PARENT)
def consent_view(request):
    guardian = getattr(request.user, "guardian_profile", None)
    if guardian is None:
        return render(
            request,
            "analytics/consent.html",
            {"guardian": None, "students": None},
        )

    children = list(guardian.students.all())

    def consent_initial(child):
        consent = getattr(child, "consent", None)
        return {
            "is_consented": consent.is_consented if consent else True,
            "scope": consent.scope if consent else "",
        }

    for child in children:
        child.consent_form = ConsentForm(initial=consent_initial(child))

    if request.method == "POST":
        student_id = str(request.POST.get("student") or "")
        student = next((child for child in children if str(child.pk) == student_id), None)
        if student is None:
            raise Http404("Student is not linked to this guardian.")

        form = ConsentForm(request.POST, initial=consent_initial(student))
        if form.is_valid():
            consent, created = Consent.objects.update_or_create(
                student=student,
                defaults={
                    "giver": request.user,
                    "is_consented": form.cleaned_data["is_consented"],
                    "scope": form.cleaned_data["scope"],
                    "agreed_at": timezone.now() if form.cleaned_data["is_consented"] else None,
                },
            )
            log_activity(
                request.user,
                "consent.given" if consent.is_consented else "consent.revoked",
                f"{student}",
            )
            services.notify_role(
                User.Role.ADMIN,
                Notification.Kind.CONSENT,
                f"Consent {consent.display_state.lower()} for {student.full_name}",
                f"{request.user.get_full_name()} updated consent via parent portal.",
                reverse("student_detail", kwargs={"pk": student.pk}),
                student,
            )
            messages.success(
                request,
                f"Consent {consent.display_state.lower()} for {student.full_name}.",
            )
            return redirect("consent")

        for child in children:
            if child.pk == student.pk:
                child.consent_form = form

    return render(
        request,
        "analytics/consent.html",
        {"guardian": guardian, "students": children},
    )


class ParentConsentListView(StaffMixin, ListView):
    model = Consent
    template_name = "analytics/parent_consents.html"
    context_object_name = "consents"
    paginate_by = 10

    def get_queryset(self):
        queryset = permissions.scoped_queryset(
            self.request.user, Consent.objects.select_related("student", "giver")
        )
        pending = self.request.GET.get("pending")
        if pending:
            queryset = queryset.filter(is_consented=False)
        return queryset.order_by("-updated_at")


class MessageListView(LoginRequiredMixin, ListView):
    model = Message
    template_name = "analytics/message_list.html"
    context_object_name = "messages"
    paginate_by = 10

    def get_queryset(self):
        return (
            Message.objects.filter(
                Q(sender=self.request.user) | Q(recipient=self.request.user)
            )
            .select_related("sender", "recipient", "student")
            .order_by("-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = Message.objects.filter(
            recipient=self.request.user, is_read=False
        ).count()
        return context


class MessageComposeView(LoginRequiredMixin, View):
    def get(self, request):
        form = MessageForm(visible_students=_visible_student_queryset(request.user))
        return render(
            request, "analytics/message_form.html", {"form": form, "is_compose": True}
        )

    def post(self, request):
        form = MessageForm(
            request.POST, visible_students=_visible_student_queryset(request.user)
        )
        if form.is_valid():
            message = form.save(commit=False)
            message.sender = request.user
            message.save()
            services.notify_user(
                message.recipient,
                Notification.Kind.MESSAGE,
                f"New message from {request.user.get_full_name() or request.user.username}",
                message.subject,
                reverse("message_list"),
                message.student,
            )
            messages.success(request, "Message sent.")
            return redirect("message_list")
        return render(
            request, "analytics/message_form.html", {"form": form, "is_compose": True}
        )


@login_required
def message_detail(request, pk):
    message = get_object_or_404(
        Message,
        pk=pk,
    )
    if request.user not in (message.sender, message.recipient):
        raise PermissionDenied
    if message.recipient == request.user and not message.is_read:
        message.is_read = True
        message.save(update_fields=["is_read"])
    return render(
        request,
        "analytics/message_detail.html",
        {"message": message},
    )


@login_required
def contact_staff(request, pk):
    """Quick-compose a message to a staff member about a student."""
    from accounts.models import User

    staff = (
        User.objects.filter(
            role__in=(User.Role.TEACHER, User.Role.GUIDANCE, User.Role.ADMIN),
            is_active=True,
        )
        .order_by("role", "username")[:50]
    )
    student = get_object_or_404(Student, pk=pk)
    if not permissions.can_view_student(request.user, student):
        raise PermissionDenied
    form = MessageForm(
        visible_students=Student.objects.filter(pk=pk),
        initial={"student": student.pk},
    )
    return render(
        request,
        "analytics/message_form.html",
        {"form": form, "student": student, "staff_list": staff, "is_compose": True},
    )


def _message_recipient_choices():
    return User.objects.filter(is_active=True).order_by("role", "username")
