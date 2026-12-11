from .models import ActivityLog


def log_activity(user, action, details=""):
    ActivityLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        details=details[:255],
    )