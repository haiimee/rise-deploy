import re
from datetime import date

from django import forms
from django.core.exceptions import ValidationError

from .models import (
    AcademicRecord,
    CaseNote,
    ClassActivity,
    Consent,
    Escalation,
    Intervention,
    Meeting,
    Message,
    Student,
    StudentAttribute,
)

SCHOOL_YEAR_RE = re.compile(r"^(\d{4})-(\d{4})$")
MAX_ABSENCE_DAYS = 365


def validate_school_year(value):
    """Accept only consecutive school years such as 2025-2026."""
    if not value:
        return
    match = SCHOOL_YEAR_RE.fullmatch(str(value).strip())
    if not match:
        raise ValidationError("Use the format YYYY-YYYY (for example 2025-2026).")
    start, end = (int(part) for part in match.groups())
    if end != start + 1:
        raise ValidationError("The school year must be two consecutive years.")


def validate_number_range(label, value, low, high):
    """Reject numbers outside an inclusive range, returning the clean value."""
    if value is None or value == "":
        return value
    if value < low or value > high:
        raise ValidationError(f"{label} must be between {low} and {high}.")
    return value


def validate_percentage(field_name, value):
    """Reject percentages outside the 0-100 range, including negatives."""
    return validate_number_range(field_name, value, 0, 100)


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "lrn",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "sex",
            "birth_date",
            "grade_level",
            "strand",
            "section",
            "school_year",
            "enrollment_status",
            "teachers",
        ]
        widgets = {
            "birth_date": forms.DateInput(
                attrs={"type": "date", "min": "1900-01-01", "max": date.today().isoformat()}
            ),
            "lrn": forms.TextInput(
                attrs={
                    "inputmode": "numeric",
                    "pattern": "[0-9]{12}",
                    "maxlength": 12,
                    "title": "Exactly 12 digits",
                }
            ),
            "school_year": forms.TextInput(
                attrs={"pattern": "[0-9]{4}-[0-9]{4}", "placeholder": "2025-2026"}
            ),
        }

    def clean_lrn(self):
        lrn = str(self.cleaned_data.get("lrn") or "").strip()
        if not re.fullmatch(r"\d{12}", lrn):
            raise ValidationError("LRN must contain exactly 12 digits.")
        return lrn

    def clean_birth_date(self):
        birth_date = self.cleaned_data.get("birth_date")
        if birth_date and birth_date > date.today():
            raise ValidationError("Birth date cannot be in the future.")
        return birth_date

    def clean_school_year(self):
        value = self.cleaned_data.get("school_year")
        validate_school_year(value)
        return value


class AcademicRecordForm(forms.ModelForm):
    class Meta:
        model = AcademicRecord
        fields = ["student", "subject", "school_year", "term", "grade"]
        widgets = {
            "student": forms.HiddenInput(),
            "grade": forms.NumberInput(
                attrs={"min": 0, "max": 100, "step": "0.01"}
            ),
            "school_year": forms.TextInput(
                attrs={"pattern": "[0-9]{4}-[0-9]{4}", "placeholder": "2025-2026"}
            ),
        }

    def clean_grade(self):
        return validate_number_range("Grade", self.cleaned_data.get("grade"), 0, 100)

    def clean_school_year(self):
        value = self.cleaned_data.get("school_year")
        validate_school_year(value)
        return value


class StudentAttributeForm(forms.ModelForm):
    class Meta:
        model = StudentAttribute
        fields = [
            "student",
            "school_year",
            "term",
            "absences",
            "tardiness",
            "attendance_rate",
            "homework_completion",
            "participation",
            "conduct_grade",
        ]
        widgets = {
            "student": forms.HiddenInput(),
            "school_year": forms.TextInput(
                attrs={"pattern": "[0-9]{4}-[0-9]{4}", "placeholder": "2025-2026"}
            ),
            "absences": forms.NumberInput(attrs={"min": 0, "max": MAX_ABSENCE_DAYS, "step": 1}),
            "tardiness": forms.NumberInput(attrs={"min": 0, "max": MAX_ABSENCE_DAYS, "step": 1}),
            "attendance_rate": forms.NumberInput(attrs={"min": 0, "max": 100, "step": "0.01"}),
            "homework_completion": forms.NumberInput(
                attrs={"min": 0, "max": 100, "step": "0.01"}
            ),
            "participation": forms.NumberInput(attrs={"min": 0, "max": 100, "step": "0.01"}),
            "conduct_grade": forms.NumberInput(attrs={"min": 0, "max": 100, "step": "0.01"}),
        }

    def clean_absences(self):
        return validate_number_range("Absences", self.cleaned_data.get("absences"), 0, MAX_ABSENCE_DAYS)

    def clean_tardiness(self):
        return validate_number_range("Tardiness", self.cleaned_data.get("tardiness"), 0, MAX_ABSENCE_DAYS)

    def clean_attendance_rate(self):
        return validate_percentage("Attendance rate", self.cleaned_data.get("attendance_rate"))

    def clean_homework_completion(self):
        return validate_percentage(
            "Homework completion", self.cleaned_data.get("homework_completion")
        )

    def clean_participation(self):
        return validate_percentage("Participation", self.cleaned_data.get("participation"))

    def clean_conduct_grade(self):
        return validate_percentage("Conduct grade", self.cleaned_data.get("conduct_grade"))

    def clean_school_year(self):
        value = self.cleaned_data.get("school_year")
        validate_school_year(value)
        return value


class ClassActivityForm(forms.ModelForm):
    class Meta:
        model = ClassActivity
        fields = [
            "title",
            "subject",
            "kind",
            "term",
            "school_year",
            "grade_level",
            "strand",
            "section",
            "due_date",
            "max_score",
            "description",
        ]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "max_score": forms.NumberInput(
                attrs={"min": "0.01", "max": "1000", "step": "0.01"}
            ),
            "description": forms.Textarea(attrs={"rows": 3}),
            "school_year": forms.TextInput(
                attrs={"pattern": "[0-9]{4}-[0-9]{4}", "placeholder": "2025-2026"}
            ),
        }

    def __init__(self, *args, **kwargs):
        self.visible_students = kwargs.pop("visible_students", None)
        super().__init__(*args, **kwargs)
        base = (
            self.visible_students
            if self.visible_students is not None
            else Student.objects.all()
        )
        sections = list(
            base.order_by("section").values_list("section", flat=True).distinct()
        )
        self.fields["section"] = forms.ChoiceField(
            label="Section",
            choices=[("", "Select section")]
            + [(section, section) for section in sections],
        )

    def clean_school_year(self):
        value = self.cleaned_data.get("school_year")
        validate_school_year(value)
        return value

    def clean_max_score(self):
        value = self.cleaned_data.get("max_score")
        if value is not None and value <= 0:
            raise ValidationError("Maximum score must be greater than zero.")
        return value

    def clean(self):
        cleaned = super().clean()
        required = ("grade_level", "strand", "section", "school_year")
        if all(cleaned.get(field) for field in required):
            base = (
                self.visible_students
                if self.visible_students is not None
                else Student.objects.all()
            )
            exists = base.filter(
                grade_level=cleaned["grade_level"],
                strand=cleaned["strand"],
                section=cleaned["section"],
                school_year=cleaned["school_year"],
            ).exists()
            if not exists:
                self.add_error(
                    "section",
                    "No students match this grade, strand, section, and school year.",
                )
        return cleaned


class InterventionForm(forms.ModelForm):
    class Meta:
        model = Intervention
        fields = [
            "student",
            "intervention_type",
            "assigned_to",
            "status",
            "notes",
            "start_date",
            "end_date",
        ]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "End date cannot be earlier than the start date.")
        return cleaned


class CSVImportForm(forms.Form):
    csv_file = forms.FileField(
        label="CSV file",
        help_text="Header row required. Columns: lrn, first_name, last_name, sex, "
        "birth_date (YYYY-MM-DD), grade_level, strand, section, school_year.",
    )


class RetrainForm(forms.Form):
    csv_file = forms.FileField(
        label="Training CSV",
        help_text="Header row required with feature columns: absences, tardiness, "
        "attendance_rate, homework_completion, participation, conduct_grade plus "
        "at_risk (or gwa + failed_subjects to derive the label).",
    )


class CaseNoteForm(forms.ModelForm):
    class Meta:
        model = CaseNote
        fields = ["student", "category", "note"]
        widgets = {"student": forms.HiddenInput()}


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["student", "advisor", "scheduled_at", "purpose", "status", "notes"]
        widgets = {
            "scheduled_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "student": forms.HiddenInput(),
        }
        help_texts = {"advisor": "Counselor/advisor to run the meeting (optional)."}


class EscalationForm(forms.ModelForm):
    class Meta:
        model = Escalation
        fields = ["student", "reason", "status", "resolution_notes"]
        widgets = {"student": forms.HiddenInput()}


class ConsentForm(forms.ModelForm):
    class Meta:
        model = Consent
        fields = ["is_consented", "scope"]
        widgets = {
            "scope": forms.Textarea(
                attrs={"rows": 3, "placeholder": "e.g. Consent to store and share academic records for risk monitoring."}
            )
        }
        labels = {
            "is_consented": "I consent to the school storing and processing this student's academic data for risk monitoring and intervention",
            "scope": "Scope / details of consent",
        }


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["recipient", "student", "subject", "body"]
        widgets = {
            "student": forms.Select(attrs={"class": "select"}),
        }
        help_texts = {
            "student": "Optionally link this message to a student.",
            "recipient": "Who should receive this message?",
        }

    def __init__(self, *args, **kwargs):
        self.visible_students = kwargs.pop("visible_students", None)
        super().__init__(*args, **kwargs)
        if self.visible_students is not None:
            queryset = self.visible_students
            self.fields["student"].queryset = queryset
            self.fields["student"].required = False


SYSTEM_SETTING_FIELDS = {
    "risk_threshold_high": "HIGH risk threshold (probability)",
    "risk_threshold_moderate": "MODERATE risk threshold (probability)",
    "attendance_warning": "Attendance warning cutoff (%)",
}


class SystemSettingsForm(forms.Form):
    risk_threshold_high = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["risk_threshold_high"],
        min_value=0.0,
        max_value=1.0,
        decimal_places=2,
        help_text="Probability at or above this is labelled HIGH risk.",
    )
    risk_threshold_moderate = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["risk_threshold_moderate"],
        min_value=0.0,
        max_value=1.0,
        decimal_places=2,
        help_text="Probability at or above this (below HIGH) is labelled MODERATE risk.",
    )
    attendance_warning = forms.DecimalField(
        label=SYSTEM_SETTING_FIELDS["attendance_warning"],
        min_value=0.0,
        max_value=100.0,
        decimal_places=1,
        help_text="Students with attendance below this are highlighted.",
    )

    def clean(self):
        cleaned = super().clean()
        high = cleaned.get("risk_threshold_high")
        moderate = cleaned.get("risk_threshold_moderate")
        if high is not None and moderate is not None and high < moderate:
            self.add_error(
                "risk_threshold_moderate",
                "MODERATE threshold must be below the HIGH threshold.",
            )
        return cleaned