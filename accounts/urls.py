from django.contrib.auth import views as auth_views
from django.urls import path

from . import views


# Password reset uses the demo-aware view: the emailed link is always sent,
# and a visible fallback link is shown only in DEBUG when mail is unavailable.

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("register/", views.register, name="register"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # Self-service password reset (link is emailed; console backend in dev).
    # The HTML alternative is sent alongside the plain-text template when SMTP
    # is configured; the text version always contains the reset link.
    path("password_reset/", views.DemoPasswordResetView.as_view(), name="password_reset"),
    path(
        "password_reset/done/",
        views.DemoPasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path("users/", views.UserListView.as_view(), name="user_list"),
    path("users/create/", views.UserCreateView.as_view(), name="user_create"),
]