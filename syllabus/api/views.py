from rest_framework.response import Response
from rest_framework.views import APIView

from syllabus import selectors

from .serializers import TemplateSerializer


class TemplateListView(APIView):
    def get(self, request):
        params = request.query_params
        templates = selectors.search_templates(
            params.get("q", "")[:200], params.get("category", "")
        )
        return Response(TemplateSerializer(templates, many=True).data)
