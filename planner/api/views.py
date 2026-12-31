import datetime

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from goals.models import LearningTopic
from planner import selectors, services
from planner.exceptions import PlannerError, TopicNotActive

from .serializers import (
    DoneSerializer,
    ForecastSerializer,
    NewSessionSerializer,
    PeriodSerializer,
    SessionSerializer,
    SessionTimeSerializer,
    StartSerializer,
    SuggestionSerializer,
    TopicSerializer,
)


def validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def with_warnings(session, warnings):
    return {**SessionSerializer(session).data, "warnings": [str(item) for item in warnings]}


def own_topic(user, topic_id):
    topic = LearningTopic.objects.filter(pk=topic_id, goal__user=user).select_related("goal")
    if found := topic.first():
        return found
    raise TopicNotActive


class PlannerAPIView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, PlannerError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class TimetableView(PlannerAPIView):
    def get(self, request):
        services.mark_missed(request.user)
        period = validated(PeriodSerializer, request.query_params)
        first = period.get("first", selectors.local_today(request.user))
        try:
            last = first + datetime.timedelta(days=period["days"] - 1)
            sessions = list(selectors.sessions_between(request.user, first, last))
        except OverflowError:
            sessions = []
        forecasts = selectors.forecasts(request.user)
        return Response(
            {
                "sessions": SessionSerializer(sessions, many=True).data,
                "forecasts": ForecastSerializer(forecasts, many=True).data,
                "needs_update": selectors.needs_update(request.user, forecasts),
            }
        )


class GenerateView(PlannerAPIView):
    def post(self, request):
        return Response({"sessions": services.generate_timetable(request.user)})


class SessionListView(PlannerAPIView):
    def post(self, request):
        data = dict(validated(NewSessionSerializer, request.data))
        topic = own_topic(request.user, data.pop("topic"))
        session, warnings = services.add_session(request.user, topic=topic, **data)
        return Response(with_warnings(session, warnings), status=status.HTTP_201_CREATED)


class SessionDetailView(PlannerAPIView):
    def get(self, request, pk):
        return Response(SessionSerializer(selectors.session_for_user(request.user, pk)).data)

    def put(self, request, pk):
        selectors.session_for_user(request.user, pk)
        data = validated(SessionTimeSerializer, request.data)
        session, warnings = services.move_session(request.user, pk, **data)
        return Response(with_warnings(session, warnings))

    def delete(self, request, pk):
        services.delete_session(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionDoneView(PlannerAPIView):
    def post(self, request, pk):
        selectors.session_for_user(request.user, pk)
        data = validated(DoneSerializer, request.data)
        session = services.set_done(
            request.user, pk, data["done"], studied_minutes=data.get("minutes")
        )
        return Response(SessionSerializer(session).data)


class SessionStartView(PlannerAPIView):
    def post(self, request, pk):
        return Response(SessionSerializer(services.start_study(request.user, pk)).data)


class StudyNowView(PlannerAPIView):
    def post(self, request):
        topic = own_topic(request.user, validated(TopicSerializer, request.data)["topic"])
        session = services.study_now(request.user, topic)
        return Response(SessionSerializer(session).data, status=status.HTTP_201_CREATED)


class MissedListView(PlannerAPIView):
    def get(self, request):
        services.mark_missed(request.user)
        return Response(SuggestionSerializer(services.suggestions(request.user), many=True).data)


class AcceptAllView(PlannerAPIView):
    def post(self, request):
        return Response({"moved": services.accept_all_suggestions(request.user)})


class AcceptView(PlannerAPIView):
    def post(self, request, pk):
        selectors.session_for_user(request.user, pk)
        start = validated(StartSerializer, request.data)["start"]
        session = services.accept_suggestion(request.user, pk, start)
        return Response(SessionSerializer(session).data)


class RescheduleView(PlannerAPIView):
    def post(self, request, pk):
        selectors.session_for_user(request.user, pk)
        data = validated(SessionTimeSerializer, request.data)
        session, warnings = services.reschedule(request.user, pk, **data)
        return Response(with_warnings(session, warnings))


class RejectView(PlannerAPIView):
    def post(self, request, pk):
        services.reject_suggestion(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
