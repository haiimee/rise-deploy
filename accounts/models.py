from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        TEACHER = "TEACHER", "Teacher"
        GUIDANCE = "GUIDANCE", "Guidance"
        PARENT = "PARENT", "Parent/Guardian"
        STUDENT = "STUDENT", "Student"

    middle_name = models.CharField(max_length=150, blank=True)

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.TEACHER,
    )