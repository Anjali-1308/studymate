from .services import unread_count


def notifications(request):
    """The number beside the bell. Only asked for when a template shows it."""
    user = getattr(request, "user", None)

    def count():
        return unread_count(user) if user is not None and user.is_authenticated else 0

    return {"unread_notifications": count}
