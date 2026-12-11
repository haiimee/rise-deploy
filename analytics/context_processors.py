from .models import Notification


def notifications(request):
    user = request.user
    if not user.is_authenticated:
        return {
            "unread_notifications": 0,
            "recent_notifications": Notification.objects.none(),
        }
    unread = (
        Notification.objects.filter(user=user, is_read=False).count()
    )
    recent = Notification.objects.filter(user=user).order_by("-created_at")[
        :6
    ]
    return {
        "unread_notifications": unread,
        "recent_notifications": recent,
    }