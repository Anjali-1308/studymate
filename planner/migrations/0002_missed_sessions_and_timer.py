import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("planner", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="studysession", name="is_extra", field=models.BooleanField(default=False)
        ),
        migrations.AddField(
            model_name="studysession",
            name="started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="studysession",
            name="studied_minutes",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="studysession",
            name="status",
            field=models.CharField(
                choices=[("planned", "Planned"), ("completed", "Completed"), ("missed", "Missed")],
                default="planned",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="RescheduleHistory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("accepted", "Suggestion accepted"),
                            ("edited", "Own time chosen"),
                            ("rejected", "Not needed"),
                            ("replaced", "New timetable made"),
                        ],
                        max_length=20,
                    ),
                ),
                ("old_start", models.DateTimeField()),
                ("new_start", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "new_session",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="planner.studysession",
                    ),
                ),
                (
                    "session",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="reschedule",
                        to="planner.studysession",
                    ),
                ),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
