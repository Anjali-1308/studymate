from dataclasses import asdict

from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from dashboard import management
from dashboard.progress import overview


class ProgressView(APIView):
    """Everything on the progress page."""

    def get(self, request):
        data = overview(request.user)
        return Response(
            {
                "totals": data["totals"],
                "streaks": asdict(data["streaks"]),
                "week": data["week"],
                "quizzes": [
                    {
                        "topic": attempt.topic_id,
                        "percent": attempt.percent,
                        "finished_at": attempt.finished_at,
                    }
                    for attempt in data["quizzes"]
                ],
                "weak_topics": [attempt.topic_id for attempt in data["weak_attempts"]],
                "goals": [
                    {"id": goal.pk, "title": goal.title, "percent": goal.progress_percent}
                    for goal in data["goals"]
                ],
                "badges": [
                    {
                        "slug": badge.achievement.slug,
                        "title": badge.achievement.local_title,
                        "value": badge.value,
                        "threshold": badge.achievement.threshold,
                        "earned_at": badge.earned_at,
                    }
                    for badge in data["badges"]
                ],
            }
        )


class ManagementView(APIView):
    """Totals for administrators."""

    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(
            {**management.overview(), "active_by_day": management.active_learners_by_day()}
        )
