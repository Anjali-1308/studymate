import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

LANGUAGES = [("en", "English"), ("hi", "हिन्दी")]


def number():
    return models.BigAutoField(
        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
    )


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("goals", "0002_topics"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Course",
            fields=[
                ("id", number()),
                ("key", models.CharField(max_length=64)),
                ("language", models.CharField(choices=LANGUAGES, max_length=8)),
                ("ai_model", models.CharField(max_length=100)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("title", models.CharField(max_length=100)),
                ("summary", models.TextField(blank=True)),
                ("is_exam", models.BooleanField(default=False)),
                ("topics", models.JSONField()),
            ],
            options={
                "ordering": ["title", "id"],
                "constraints": [
                    models.UniqueConstraint(fields=("key", "language"), name="course_once")
                ],
            },
        ),
        migrations.CreateModel(
            name="TopicNote",
            fields=[
                ("id", number()),
                ("key", models.CharField(max_length=64)),
                ("language", models.CharField(choices=LANGUAGES, max_length=8)),
                ("ai_model", models.CharField(max_length=100)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "style",
                    models.CharField(
                        choices=[("notes", "Notes"), ("easy", "Easier explanation")], max_length=10
                    ),
                ),
                ("course_title", models.CharField(max_length=200)),
                ("topic_title", models.CharField(max_length=200)),
                ("sections", models.JSONField()),
            ],
            options={
                "ordering": ["course_title", "topic_title", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("key", "language", "style"), name="topic_note_once"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="CourseGoal",
            fields=[
                ("id", number()),
                (
                    "course",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="tutor.course",
                    ),
                ),
                (
                    "goal",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_course",
                        to="goals.learninggoal",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="Question",
            fields=[
                ("id", number()),
                ("text", models.TextField(max_length=1000)),
                ("language", models.CharField(choices=LANGUAGES, max_length=8)),
                ("sections", models.JSONField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_questions",
                        to="goals.learningtopic",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_questions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="AiRequest",
            fields=[
                ("id", number()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ai_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "indexes": [models.Index(fields=["user", "created_at"], name="ai_requests_by_day")]
            },
        ),
    ]
