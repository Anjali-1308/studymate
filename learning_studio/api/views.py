from rest_framework.response import Response
from rest_framework.views import APIView

from goals.selectors import topic_for_user
from learning_studio import selectors, services
from learning_studio.exceptions import StudioError

from .serializers import AnswersSerializer, LessonListSerializer, SectionSerializer


class StudioAPIView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, StudioError):
            return Response({"code": exc.code, "detail": str(exc)}, status=exc.status_code)
        return super().handle_exception(exc)


class LessonListView(StudioAPIView):
    def get(self, request, goal_id, topic_id):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lessons = selectors.lesson_statuses(request.user, topic)
        return Response(LessonListSerializer(lessons, many=True).data)


class LessonView(StudioAPIView):
    def get(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lesson = selectors.lesson_for_topic(topic, slug)
        sections = SectionSerializer(lesson.sections.all(), many=True).data
        return Response(
            {
                "slug": lesson.slug,
                "title": lesson.title,
                "language": lesson.language,
                "sections": sections,
            }
        )

    def post(self, request, goal_id, topic_id, slug):
        topic = topic_for_user(request.user, goal_id, topic_id)
        lesson = selectors.lesson_for_topic(topic, slug)
        serializer = AnswersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results, passed = services.submit_lesson(
            request.user, topic, lesson, serializer.validated_data.get("answers", {})
        )
        return Response(
            {
                "is_completed": passed,
                "results": [
                    {
                        "section": result.section.pk,
                        "is_right": result.is_right,
                        "explanation": result.section.explanation,
                    }
                    for result in results
                ],
            }
        )
