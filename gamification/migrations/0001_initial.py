import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="Achievement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("slug", models.SlugField(max_length=80, unique=True)),
                ("title", models.CharField(max_length=100)),
                ("title_hi", models.CharField(blank=True, max_length=100)),
                (
                    "metric",
                    models.CharField(
                        choices=[
                            ("points", "Points"),
                            ("lesson", "Lessons finished"),
                            ("quiz", "Quizzes passed"),
                            ("exercise", "Exercises solved"),
                            ("topic", "Topics finished"),
                            ("hours", "Study hours"),
                            ("daily_streak", "Daily streak"),
                            ("weekly_streak", "Weekly streak"),
                        ],
                        max_length=20,
                    ),
                ),
                ("threshold", models.PositiveIntegerField()),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["metric", "threshold", "id"]},
        ),
        migrations.CreateModel(
            name="PointTransaction",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("session", "Study session"),
                            ("lesson", "Lesson"),
                            ("quiz", "Quiz passed"),
                            ("flashcards", "Flashcards"),
                            ("exercise", "Exercise"),
                            ("topic", "Topic finished"),
                        ],
                        max_length=20,
                    ),
                ),
                ("points", models.PositiveSmallIntegerField()),
                ("event_key", models.CharField(max_length=160)),
                ("local_date", models.DateField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="point_transactions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(fields=["user", "reason", "local_date"], name="points_by_reason")
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("user", "event_key"), name="points_only_once")
                ],
            },
        ),
        migrations.CreateModel(
            name="UserAchievement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("earned_at", models.DateTimeField(auto_now_add=True)),
                (
                    "achievement",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="user_achievements",
                        to="gamification.achievement",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="achievements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-earned_at", "-id"],
                "constraints": [
                    models.UniqueConstraint(fields=("user", "achievement"), name="badge_only_once")
                ],
            },
        ),
    ]
