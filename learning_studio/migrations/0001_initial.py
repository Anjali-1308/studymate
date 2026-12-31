import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("goals", "0002_topics"),
        ("syllabus", "0002_category_and_check"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TopicContent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("slug", models.SlugField(max_length=80)),
                (
                    "language",
                    models.CharField(choices=[("en", "English"), ("hi", "हिन्दी")], max_length=8),
                ),
                ("title", models.CharField(max_length=200)),
                (
                    "level",
                    models.CharField(
                        choices=[
                            ("beginner", "Beginner"),
                            ("intermediate", "Intermediate"),
                            ("advanced", "Advanced"),
                        ],
                        default="beginner",
                        max_length=20,
                    ),
                ),
                ("sequence", models.PositiveSmallIntegerField(default=1)),
                ("source", models.TextField(blank=True, help_text="Who wrote it, and from what.")),
                (
                    "review_status",
                    models.CharField(
                        choices=[("draft", "Draft"), ("reviewed", "Reviewed")],
                        default="draft",
                        max_length=20,
                    ),
                ),
                ("is_published", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="lessons",
                        to="syllabus.catalogtopic",
                    ),
                ),
            ],
            options={
                "ordering": ["topic", "sequence", "slug", "language"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("topic", "slug", "language"), name="one_lesson_per_language"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ContentSection",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("sequence", models.PositiveSmallIntegerField(default=1)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("text", "Explanation"),
                            ("example", "Example"),
                            ("diagram", "Diagram"),
                            ("key_points", "Key points"),
                            ("summary", "Summary"),
                            ("check", "Check yourself"),
                        ],
                        default="text",
                        max_length=20,
                    ),
                ),
                ("title", models.CharField(blank=True, max_length=200)),
                (
                    "body",
                    models.TextField(
                        blank=True,
                        help_text="Use **bold**, `code` and lines that start with - for a list.",
                    ),
                ),
                ("code", models.TextField(blank=True)),
                ("output", models.TextField(blank=True)),
                (
                    "options",
                    models.JSONField(
                        blank=True,
                        default=list,
                        help_text='For a check: a list of answers, such as ["2", "3"].',
                    ),
                ),
                (
                    "answer",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="For a check: the right answer. The first one is 0.",
                        null=True,
                    ),
                ),
                ("explanation", models.TextField(blank=True)),
                (
                    "content",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sections",
                        to="learning_studio.topiccontent",
                    ),
                ),
            ],
            options={"ordering": ["sequence", "id"]},
        ),
        migrations.CreateModel(
            name="LearningActivity",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("lesson_slug", models.SlugField(max_length=80)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lesson_activities",
                        to="goals.learningtopic",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lesson_activities",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "topic", "lesson_slug"), name="one_activity_per_lesson"
                    )
                ]
            },
        ),
    ]
