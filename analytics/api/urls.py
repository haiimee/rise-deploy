from django.urls import path

from . import views

app_name = "api"

urlpatterns = [
    path("students/", views.StudentListView.as_view(), name="students-list"),
    path(
        "students/<int:pk>/",
        views.StudentDetailView.as_view(),
        name="students-detail",
    ),
    path("predictions/", views.PredictionsListView.as_view(), name="predictions-list"),
    path("school-summary/", views.SchoolSummaryView.as_view(), name="school-summary"),
    path("score/", views.ScoreView.as_view(), name="score"),
]