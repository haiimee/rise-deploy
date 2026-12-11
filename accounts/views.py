from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.generic import CreateView, ListView

from analytics.activity import log_activity

from .decorators import RoleRequiredMixin
from .forms import AccountCreateForm, PublicRegistrationForm
from .models import User


def home(request):
    if request.user.is_authenticated:
        if request.user.role == User.Role.STUDENT:
            return redirect("student_dashboard")
        if request.user.role == User.Role.PARENT:
            return redirect("parent_dashboard")
        return redirect("dashboard")
    return render(request, "home.html")


def register(request):
    """Public, low-privilege sign-up. Staff accounts stay admin-created."""
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = PublicRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
            log_activity(
                user,
                "user.registered",
                f"{user.username} ({user.get_role_display()})",
            )
            return redirect("home")
    else:
        form = PublicRegistrationForm()

    return render(request, "registration/register.html", {"form": form})


def _build_reset_url(request, form):
    """Build a one-time reset link for the demo fallback (DEBUG only)."""
    user = next(iter(form.get_users(form.cleaned_data["email"])), None)
    if user is None:
        return ""
    protocol = "https" if request.is_secure() else "http"
    path = reverse(
        "password_reset_confirm",
        kwargs={
            "uidb64": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user),
        },
    )
    return "%s://%s%s" % (protocol, request.get_host(), path)


class DemoPasswordResetView(auth_views.PasswordResetView):
    """Send the reset email; in development, also show a usable link on screen.

    Django 6's PasswordResetForm swallows mail errors, so rather than trying to
    detect them, DEBUG mode always exposes the one-time link. That keeps
    Forgot password demonstrable even with no working mail server. Production
    (DEBUG off) behaves exactly like Django's default view.
    """

    html_email_template_name = "registration/password_reset_email_html.html"

    def form_valid(self, form):
        if settings.DEBUG:
            demo_link = _build_reset_url(self.request, form)
            if demo_link:
                self.request.session["demo_reset_url"] = demo_link
        return super().form_valid(form)


class DemoPasswordResetDoneView(auth_views.PasswordResetDoneView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["demo_reset_url"] = self.request.session.pop("demo_reset_url", "")
        return context


class UserAdminMixin(RoleRequiredMixin):
    roles = (User.Role.ADMIN,)


class UserListView(UserAdminMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 40

    def get_queryset(self):
        return User.objects.order_by("-is_active", "role", "username")


class UserCreateView(UserAdminMixin, CreateView):
    model = User
    form_class = AccountCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("user_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            self.request.user,
            "user.created",
            f"{self.object.username} ({self.object.get_role_display()})",
        )
        return response