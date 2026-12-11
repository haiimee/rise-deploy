from rest_framework import serializers

from analytics.models import RiskPrediction, Student


class PredictionSerializer(serializers.ModelSerializer):
    risk_score = serializers.FloatField(read_only=True)
    probability = serializers.FloatField(read_only=True)

    class Meta:
        model = RiskPrediction
        fields = [
            "id",
            "risk_level",
            "risk_score",
            "probability",
            "school_year",
            "term",
            "model_version",
            "predicted_at",
        ]


class StudentListSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    latest_prediction = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "lrn",
            "full_name",
            "grade_level",
            "strand",
            "section",
            "school_year",
            "enrollment_status",
            "latest_prediction",
        ]

    def get_latest_prediction(self, obj):
        predictions = getattr(obj, "latest_prediction", None) or []
        if not predictions:
            return None
        return PredictionSerializer(predictions[0]).data


class PredictionListSerializer(serializers.ModelSerializer):
    student = serializers.PrimaryKeyRelatedField(read_only=True)
    student_full_name = serializers.CharField(source="student.full_name", read_only=True)
    lrn = serializers.CharField(source="student.lrn", read_only=True)
    risk_score = serializers.FloatField(read_only=True)
    probability = serializers.FloatField(read_only=True)

    class Meta:
        model = RiskPrediction
        fields = [
            "id",
            "student",
            "student_full_name",
            "lrn",
            "risk_level",
            "risk_score",
            "probability",
            "school_year",
            "term",
            "model_version",
            "predicted_at",
        ]