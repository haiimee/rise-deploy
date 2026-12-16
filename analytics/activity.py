from .models import ActivityLog


def log_activity(user, action, details="", *, activity=None, student=None):
    ActivityLog.objects.create(
        user=user if user and user.is_authenticated else None,
        activity=activity,
        student=student,
        action=action,
        details=details[:255],
    )