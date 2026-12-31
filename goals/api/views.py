from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from goals import selectors, services
from goals.exceptions import GoalError

from .serializers import GoalSerializer, StatusActionSerializer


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
        goal = services.create_goal(request.user, serializer.validated_data)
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
