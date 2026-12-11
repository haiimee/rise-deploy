import math
from collections import Counter, defaultdict

from django.db.models import OuterRef, Prefetch, Subquery
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from analytics import permissions
from analytics.ml.features import FEATURE_COLUMNS
from analytics.ml.predictor import Predictor
from analytics.models import RiskPrediction, Student

from .serializers import PredictionListSerializer, StudentListSerializer

STAFF_ROLES = (User.Role.ADMIN, User.Role.TEACHER, User.Role.GUIDANCE)
FEATURE_LIMITS = {
    "absences": (0, 365),
    "tardiness": (0, 365),
    "attendance_rate": (0, 100),
    "homework_completion": (0, 100),
    "participation": (0, 100),
    "conduct_grade": (0, 100),
    "gwa": (0, 100),
    "failed_subjects": (0, 50),
}


class IsStaffRole(BasePermission):
    message = "Staff access only."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in STAFF_ROLES)


def _latest_prediction_subquery():
    return RiskPrediction.objects.filter(student_id=OuterRef("student_id")).order_by(
        "-predicted_at", "-pk"
    ).values("pk")[:1]


class StudentListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, IsStaffRole]
    serializer_class = StudentListSerializer

    def get_queryset(self):
        latest = RiskPrediction.objects.order_by("-predicted_at", "-pk")
        return (
            permissions.visible_students(self.request.user)
            .prefetch_related(
                Prefetch("risk_predictions", queryset=latest, to_attr="latest_prediction")
            )
            .order_by("last_name", "first_name")
        )


class StudentDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated, IsStaffRole]
    serializer_class = StudentListSerializer

    def get_queryset(self):
        latest = RiskPrediction.objects.order_by("-predicted_at", "-pk")
        return permissions.visible_students(self.request.user).prefetch_related(
            Prefetch("risk_predictions", queryset=latest, to_attr="latest_prediction")
        )


class PredictionsListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, IsStaffRole]
    serializer_class = PredictionListSerializer

    def get_queryset(self):
        valid_levels = [choice for choice, _ in RiskPrediction.RiskLevel.choices]
        risk = self.request.query_params.get("risk")
        if risk:
            if risk not in valid_levels:
                message = "risk must be one of: " + ", ".join(valid_levels)
                raise ValidationError({"risk": message})
            queryset = RiskPrediction.objects.filter(risk_level=risk)
        else:
            queryset = RiskPrediction.objects.all()

        return (
            permissions.scoped_queryset(self.request.user, queryset)
            .filter(pk__in=Subquery(_latest_prediction_subquery()))
            .select_related("student")
            .order_by("-probability")
        )


class SchoolSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsStaffRole]

    def get(self, request):
        scope = permissions.visible_students(request.user)
        total_students = scope.filter(
            enrollment_status=Student.EnrollmentStatus.ENROLLED
        ).count()

        latest = (
            permissions.scoped_queryset(
                request.user,
                RiskPrediction.objects.filter(
                    pk__in=Subquery(_latest_prediction_subquery()),
                    student__enrollment_status=Student.EnrollmentStatus.ENROLLED,
                ),
            )
            .select_related("student")
            .order_by("-probability")
        )

        by_risk = dict(Counter(prediction.risk_level for prediction in latest))

        strand_counts = defaultdict(Counter)
        for prediction in latest:
            strand_counts[prediction.student.strand][prediction.risk_level] += 1
        by_strand = [
            {
                "strand": strand,
                "total": sum(counts.values()),
                "high": counts.get("HIGH", 0),
                "moderate": counts.get("MODERATE", 0),
                "low": counts.get("LOW", 0),
            }
            for strand, counts in sorted(strand_counts.items())
        ]

        return Response(
            {
                "total_students": total_students,
                "by_risk": by_risk,
                "by_strand": by_strand,
            },
            status=status.HTTP_200_OK,
        )


class ScoreView(APIView):
    permission_classes = [IsAuthenticated, IsStaffRole]

    def post(self, request):
        features = request.data.get("features")
        if not isinstance(features, dict):
            raise ValidationError({"features": "A JSON object is required."})

        missing = set(FEATURE_COLUMNS) - set(features)
        if missing:
            raise ValidationError({"features": f"Missing fields: {sorted(missing)}"})

        try:
            vector = {column: float(features[column]) for column in FEATURE_COLUMNS}
        except (TypeError, ValueError):
            raise ValidationError({"features": "All feature values must be numeric."})

        for column, value in vector.items():
            low, high = FEATURE_LIMITS[column]
            if not math.isfinite(value) or value < low or value > high:
                raise ValidationError(
                    {"features": f"{column} must be a finite number between {low} and {high}."}
                )

        probability, risk_level, risk_score = Predictor().predict_record(vector)
        return Response(
            {
                "probability": probability,
                "risk_level": risk_level,
                "risk_score": risk_score,
            },
            status=status.HTTP_200_OK,
        )