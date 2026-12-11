from urllib.parse import unquote

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.template.response import TemplateResponse

from .models import (
    AcademicRecord,
    ActivityLog,
    ActivitySubmission,
    AttendanceRecord,
    ClassActivity,
    Consent,
    Guardian,
    Intervention,
    RiskPrediction,
    Student,
    StudentAttribute,
)


class SensitiveDeleteMixin:
    """Require a checkbox plus typed DELETE before removing sensitive records."""

    delete_confirmation_template = "admin/sensitive_delete_confirmation.html"

    def get_actions(self, request):
        # The generic "Delete selected" action has only a one-step confirmation.
        # Sensitive records must go through the per-object double confirmation.
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def delete_view(self, request, object_id, extra_context=None):
        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            raise Http404
        if not self.has_delete_permission(request, obj):
            raise PermissionDenied

        opts = self.model._meta
        context = {
            **self.admin_site.each_context(request),
            "title": f"Delete {opts.verbose_name}",
            "object": obj,
            "original": obj,
            "opts": opts,
            "is_popup": False,
        }
        if request.method == "POST":
            checked = request.POST.get("confirm_delete") == "on"
            typed = request.POST.get("confirmation", "").strip()
            if checked and typed == "DELETE":
                return super().delete_view(request, object_id, extra_context)
            context["error"] = (
                "Both the acknowledgement checkbox and the typed word DELETE are required."
            )
        return TemplateResponse(request, self.delete_confirmation_template, context)


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("lrn", "full_name", "grade_level", "strand", "section", "school_year", "enrollment_status")
    list_filter = ("grade_level", "strand", "section", "enrollment_status", "school_year", "teachers")
    search_fields = ("lrn", "first_name", "last_name")
    filter_horizontal = ("teachers",)

    @admin.display(description="Full name")
    def full_name(self, obj):
        return obj.full_name


@admin.register(AcademicRecord)
class AcademicRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "term", "grade", "school_year")
    list_filter = ("school_year", "term", "subject")
    search_fields = ("student__lrn", "student__last_name", "subject")


@admin.register(StudentAttribute)
class StudentAttributeAdmin(admin.ModelAdmin):
    list_display = ("student", "school_year", "term", "absences", "attendance_rate", "homework_completion")
    list_filter = ("school_year", "term")
    search_fields = ("student__lrn", "student__last_name")


@admin.register(Consent)
class ConsentAdmin(SensitiveDeleteMixin, admin.ModelAdmin):
    list_display = ("student", "is_consented", "giver", "updated_at")
    list_filter = ("is_consented",)
    search_fields = ("student__lrn", "student__last_name")


@admin.register(RiskPrediction)
class RiskPredictionAdmin(SensitiveDeleteMixin, admin.ModelAdmin):
    list_display = ("student", "risk_level", "risk_score", "probability", "school_year", "term", "predicted_at")
    list_filter = ("risk_level", "school_year", "term")
    search_fields = ("student__lrn", "student__last_name")


@admin.register(Intervention)
class InterventionAdmin(admin.ModelAdmin):
    list_display = ("student", "intervention_type", "status", "assigned_to", "start_date", "end_date")
    list_filter = ("intervention_type", "status")
    search_fields = ("student__lrn", "student__last_name", "assigned_to")


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("user", "relationship", "phone")
    filter_horizontal = ("students",)
    search_fields = ("user__username", "user__first_name", "user__last_name")


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "status", "remarks", "recorded_by")
    list_filter = ("status", "date")
    search_fields = ("student__lrn", "student__last_name", "student__first_name")
    date_hierarchy = "date"
    autocomplete_fields = ("student",)


@admin.register(ClassActivity)
class ClassActivityAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "subject",
        "kind",
        "term",
        "grade_level",
        "strand",
        "section",
        "due_date",
    )
    list_filter = ("kind", "term", "school_year", "grade_level", "strand")
    search_fields = ("title", "subject", "section")


@admin.register(ActivitySubmission)
class ActivitySubmissionAdmin(admin.ModelAdmin):
    list_display = ("activity", "student", "status", "score", "submitted_at")
    list_filter = ("status",)
    search_fields = (
        "activity__title",
        "student__lrn",
        "student__last_name",
        "student__first_name",
    )
    autocomplete_fields = ("activity", "student")


@admin.register(ActivityLog)
class ActivityLogAdmin(SensitiveDeleteMixin, admin.ModelAdmin):
    list_display = ("user", "action", "details", "created_at")
    list_filter = ("action",)
    search_fields = ("user__username", "action", "details")
    date_hierarchy = "created_at"