from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications import services
from notifications.models import Kind
from notifications.texts import render


class ReadSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, min_value=1)


class PreferenceSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=Kind.choices)
    in_app = serializers.BooleanField()
    email = serializers.BooleanField()


class NotificationListView(APIView):
    """The latest 50."""

    def get(self, request):
        items = []
        for notification in services.notifications_for_user(request.user)[:50]:
            title, text = render(notification)
            items.append(
                {
                    "id": notification.pk,
                    "kind": notification.kind,
                    "title": title,
                    "text": text,
                    "path": notification.path,
                    "is_read": notification.read_at is not None,
                    "created_at": notification.created_at,
                }
            )
        return Response({"unread": services.unread_count(request.user), "items": items})


class ReadView(APIView):
    """Marks one notification as read, or all of them without an id."""

    def post(self, request):
        serializer = ReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.mark_read(request.user, serializer.validated_data.get("id"))
        return Response({"unread": services.unread_count(request.user)})


class PreferencesView(APIView):
    def get(self, request):
        preferences = services.preferences_for_user(request.user)
        return Response(PreferenceSerializer(preferences, many=True).data)

    def patch(self, request):
        """A list with the kinds to change."""
        serializer = PreferenceSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        services.set_preferences(
            request.user,
            {item["kind"]: (item["in_app"], item["email"]) for item in serializer.validated_data},
        )
        return self.get(request)
