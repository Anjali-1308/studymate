import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("learning_studio", "0002_quiz_and_flashcards"),
        ("goals", "0002_topics"),
        ("syllabus", "0002_category_and_check"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PracticeExercise",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("fill", "Fill in the blank"),
                            ("match", "Match the pairs"),
                            ("arrange", "Arrange the steps"),
                            ("output", "Guess the output"),
                            ("error", "Find the mistake"),
                        ],
                        max_length=20,
                    ),
                ),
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
                ("text", models.TextField()),
                (
                    "code",
                    models.TextField(blank=True, help_text="The gap of a fill exercise is ___."),
                ),
                (
                    "data",
                    models.JSONField(
                        help_text=(
                            'fill: {"answers": ["print"]}, match: {"pairs": [["left", "right"]]}, a'
                            'rrange: {"lines": ["first", "second"]}, output: {"output": "5"}, error'
                            ': {"line": 2, "fixed": "the right code"}'
                        )
                    ),
                ),
                ("hint", models.TextField(blank=True)),
                ("explanation", models.TextField()),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="exercises",
                        to="syllabus.catalogtopic",
                    ),
                ),
            ],
            options={
                "ordering": ["topic", "slug", "language"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("topic", "slug", "language"), name="one_exercise_per_language"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="GameRound",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "game",
                    models.CharField(
                        choices=[
                            ("fill", "Fill in the blank"),
                            ("match", "Match the pairs"),
                            ("arrange", "Arrange the steps"),
                            ("output", "Guess the output"),
                            ("error", "Find the mistake"),
                            ("challenge", "Timed challenge"),
                        ],
                        max_length=20,
                    ),
                ),
                ("score", models.PositiveSmallIntegerField(default=0)),
                ("total", models.PositiveSmallIntegerField()),
                ("points", models.PositiveIntegerField(default=0)),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="game_rounds",
                        to="goals.learningtopic",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="game_rounds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-started_at", "-id"],
                "indexes": [
                    models.Index(fields=["user", "topic", "finished_at"], name="round_by_topic")
                ],
            },
        ),
        migrations.CreateModel(
            name="ExerciseSubmission",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("sequence", models.PositiveSmallIntegerField(default=1)),
                ("response", models.JSONField(blank=True, null=True)),
                ("used_hint", models.BooleanField(default=False)),
                ("is_correct", models.BooleanField(default=False)),
                ("points", models.PositiveSmallIntegerField(default=0)),
                ("answered_at", models.DateTimeField(blank=True, null=True)),
                (
                    "exercise",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="learning_studio.practiceexercise",
                    ),
                ),
                (
                    "round",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="submissions",
                        to="learning_studio.gameround",
                    ),
                ),
                (
                    "topic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="submissions",
                        to="goals.learningtopic",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="submissions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["sequence", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("round", "sequence"), name="place_in_round_once"
                    )
                ],
            },
        ),
    ]
