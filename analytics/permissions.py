from accounts.models import User
from .models import Student


STAFF_ROLES = (User.Role.ADMIN, User.Role.TEACHER, User.Role.GUIDANCE)
UNRESTRICTED_STAFF_ROLES = (User.Role.ADMIN, User.Role.GUIDANCE)


def is_staff(user):
    return user.is_authenticated and user.role in STAFF_ROLES


def is_teacher(user):
    return user.is_authenticated and user.role == User.Role.TEACHER


def can_manage_all_students(user):
    """Admins and guidance/advisers see the whole school."""
    return user.is_authenticated and user.role in UNRESTRICTED_STAFF_ROLES


def visible_students(user):
    """Students the given user is allowed to see.

    A teacher may only see students explicitly assigned to them. Admins and
    guidance/advisers see every student. Parents see their own children and
    students see only their own record.
    """
    if not user or not user.is_authenticated:
        return Student.objects.none()
    if is_teacher(user):
        return Student.objects.filter(teachers=user).distinct()
    if can_manage_all_students(user):
        return Student.objects.all()
    if user.role == User.Role.PARENT:
        guardian = getattr(user, "guardian_profile", None)
        if guardian is not None:
            return guardian.students.all()
        return Student.objects.none()
    if user.role == User.Role.STUDENT:
        return Student.objects.filter(user=user)
    return Student.objects.none()


def can_view_student(user, student):
    if student is None:
        return False
    if not user or not user.is_authenticated:
        return False
    if is_teacher(user):
        return visible_students(user).filter(pk=student.pk).exists()
    if can_manage_all_students(user):
        return True
    if user.role == User.Role.PARENT:
        guardian = getattr(user, "guardian_profile", None)
        return guardian is not None and guardian.students.filter(pk=student.pk).exists()
    if user.role == User.Role.STUDENT:
        return student.user_id == user.pk
    return False


def scoped_queryset(user, queryset, student_field="student"):
    """Limit an arbitrary queryset to the students the user may see."""
    if can_manage_all_students(user):
        return queryset
    if is_teacher(user):
        return queryset.filter(**{f"{student_field}__in": visible_students(user)})
    return queryset.none()
