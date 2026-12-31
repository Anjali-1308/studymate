from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from goals import selectors, services, topic_services
from goals.exceptions import GoalError
from syllabus.selectors import published_template

from .serializers import (
    GoalSerializer,
    StatusActionSerializer,
    TemplateChoiceSerializer,
    TopicMoveSerializer,
    TopicSerializer,
    TopicStatusSerializer,
)


def validated(serializer_class, request, **kwargs):
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def chosen_template(request, *, required):
    template_id = validated(TemplateChoiceSerializer, request).get("template")
    if template_id is None and not required:
        return None
    template = published_template(template_id)
    if template is None:
        raise ValidationError({"template": [_("This syllabus is not available.")]})
    return template


class GoalAPIView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, GoalError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class GoalListView(GoalAPIView):
    def get(self, request):
        goals = selectors.goals_for_user(request.user, request.query_params.get("status"))
        return Response(GoalSerializer(goals, many=True).data)

    def post(self, request):
        serializer = GoalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        goal = services.create_goal(
            request.user,
            serializer.validated_data,
            template=chosen_template(request, required=False),
        )
        return Response(GoalSerializer(goal).data, status=status.HTTP_201_CREATED)


class GoalDetailView(GoalAPIView):
    def get(self, request, pk):
        return Response(GoalSerializer(selectors.goal_for_user(request.user, pk)).data)

    def patch(self, request, pk):
        goal = selectors.goal_for_user(request.user, pk)
        serializer = GoalSerializer(goal, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        goal = services.update_goal(request.user, pk, serializer.validated_data)
        return Response(GoalSerializer(goal).data)

    def delete(self, request, pk):
        services.delete_goal(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GoalStatusView(GoalAPIView):
    def post(self, request, pk):
        selectors.goal_for_user(request.user, pk)
        serializer = StatusActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        goal = services.change_status(request.user, pk, serializer.validated_data["action"])
        return Response(GoalSerializer(goal).data)


class GoalTemplateView(GoalAPIView):
    def post(self, request, pk):
        selectors.goal_for_user(request.user, pk)
        template = chosen_template(request, required=True)
        added = topic_services.apply_template(request.user, pk, template)
        return Response({"added": added})


class TopicListView(GoalAPIView):
    def get(self, request, pk):
        selectors.goal_for_user(request.user, pk)
        topics = selectors.topics_for_goal(request.user, pk)
        return Response(TopicSerializer(topics, many=True).data)

    def post(self, request, pk):
        selectors.goal_for_user(request.user, pk)
        topic = topic_services.add_topic(request.user, pk, validated(TopicSerializer, request))
        return Response(TopicSerializer(topic).data, status=status.HTTP_201_CREATED)


class TopicDetailView(GoalAPIView):
    def get(self, request, pk, topic_id):
        return self.show(request, pk, topic_id)

    def patch(self, request, pk, topic_id):
        selectors.topic_for_user(request.user, pk, topic_id)
        data = validated(TopicSerializer, request, partial=True)
        topic_services.update_topic(request.user, pk, topic_id, data)
        return self.show(request, pk, topic_id)

    def delete(self, request, pk, topic_id):
        topic_services.delete_topic(request.user, pk, topic_id)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def show(self, request, pk, topic_id):
        topic = selectors.topic_for_user(request.user, pk, topic_id)
        return Response(TopicSerializer(topic).data)


class TopicStatusView(TopicDetailView):
    http_method_names = ["post", "options"]

    def post(self, request, pk, topic_id):
        selectors.topic_for_user(request.user, pk, topic_id)
        data = validated(TopicStatusSerializer, request)
        topic_services.set_status(request.user, pk, topic_id, data["status"])
        return self.show(request, pk, topic_id)


class TopicMoveView(TopicDetailView):
    http_method_names = ["post", "options"]

    def post(self, request, pk, topic_id):
        selectors.topic_for_user(request.user, pk, topic_id)
        data = validated(TopicMoveSerializer, request)
        topic_services.move_topic(request.user, pk, topic_id, data["direction"])
        return self.show(request, pk, topic_id)
