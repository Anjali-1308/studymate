from rest_framework.response import Response
from rest_framework.views import APIView

from syllabus import selectors

from .serializers import TemplateSerializer


class TemplateListView(APIView):
    def get(self, request):
        templates = selectors.search_templates(request.query_params.get("q", "")[:200])
        return Response(TemplateSerializer(templates, many=True).data)
