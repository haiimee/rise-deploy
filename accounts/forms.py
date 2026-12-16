import re

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, transaction

from .models import User


class PublicRegistrationForm(UserCreationForm):
    """Sign-up form for students and parents — identified by name, not username."""

    first_name = forms.CharField(label="First name", required=True, max_length=150)
    middle_name = forms.CharField(label="Middle name", required=False, max_length=150)
    last_name = forms.CharField(label="Last name", required=True, max_length=150)
    email = forms.EmailField(label="Email", required=True)
    role = forms.ChoiceField(
        label="I am a",
        choices=(
            (User.Role.STUDENT, "Student"),
            (User.Role.PARENT, "Parent / Guardian"),
        ),
        initial=User.Role.STUDENT,
    )

    class Meta:
        model = User
        fields = ["first_name", "middle_name", "last_name", "email", "role"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Sign-in uses email; the internal username is generated in save().
        self.fields.pop("username", None)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            # Keep this neutral so the form cannot confirm which emails are registered.
            raise forms.ValidationError(
                "Unable to create an account with these details. "
                "Please sign in if you already registered."
            )
        return email

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role not in (User.Role.STUDENT, User.Role.PARENT):
            raise forms.ValidationError("This role cannot be self-registered.")
        return role

    def _generate_username(self):
        parts = (
            self.cleaned_data.get("first_name", ""),
            self.cleaned_data.get("middle_name", ""),
            self.cleaned_data.get("last_name", ""),
        )
        base = re.sub(r"[^a-zA-Z0-9]+", "", "".join(parts)).lower()[:150]
        base = base or "riseuser"
        username, suffix = base, 2
        while User.objects.filter(username__iexact=username).exists():
            tail = str(suffix)
            username = "%s%s" % (base[: 150 - len(tail)], tail)
            suffix += 1
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self._generate_username()
        user.email = self.cleaned_data["email"].lower()
        user.middle_name = self.cleaned_data.get("middle_name", "")
        user.role = self.cleaned_data["role"]
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        if commit:
            for _ in range(10):
                try:
                    with transaction.atomic():
                        user.save()
                    break
                except IntegrityError:
                    # Another signup may have claimed the generated username.
                    user.pk = None
                    user.username = self._generate_username()
            else:
                raise
        return user


class AccountCreateForm(forms.ModelForm):
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
        min_length=8,
        help_text="At least 8 characters.",
    )
    confirm_password = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Replace Django's terse default strings with copy a school admin can
        # understand at a glance (the raw model help text leaked into the UI).
        self.fields["username"].help_text = (
            "Letters, numbers, and @/./+/-/_ only."
        )
        self.fields["is_active"].label = "Active account"
        self.fields["is_active"].help_text = (
            "User can sign in. Turn this off to suspend access without "
            "deleting the account."
        )
        self.fields["password"].help_text = (
            "Use at least 8 characters. Longer passwords are stronger."
        )

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user