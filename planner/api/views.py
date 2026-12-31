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
)


def validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def with_warnings(session, warnings):
    return {**SessionSerializer(session).data, "warnings": [str(item) for item in warnings]}


class PlannerAPIView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, PlannerError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class TimetableView(PlannerAPIView):
    def get(self, request):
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
        topic = (
            LearningTopic.objects.filter(pk=data.pop("topic"), goal__user=request.user)
            .select_related("goal")
            .first()
        )
        if topic is None:
            raise TopicNotActive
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
        done = validated(DoneSerializer, request.data)["done"]
        return Response(SessionSerializer(services.set_done(request.user, pk, done)).data)
