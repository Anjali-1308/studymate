from rest_framework import serializers

from syllabus.models import SyllabusTemplate


class TemplateSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="local_title")
    subject = serializers.CharField(source="subject.local_title")
    topic_count = serializers.IntegerField()
    total_minutes = serializers.IntegerField()

    class Meta:
        model = SyllabusTemplate
        fields = ("id", "title", "subject", "category", "level", "topic_count", "total_minutes")
        read_only_fields = fields
