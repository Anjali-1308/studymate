from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("syllabus", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="syllabustemplate",
            name="category",
            field=models.CharField(
                blank=True,
                choices=[
                    ("ai-data", "AI, data and cloud"),
                    ("government", "Government exams"),
                    ("entrance", "Entrance exams"),
                    ("school", "School"),
                    ("coding", "Coding and technology"),
                    ("college", "College"),
                    ("languages", "Languages"),
                    ("skills", "Career skills"),
                ],
                default="",
                max_length=20,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="syllabustemplate",
            name="needs_check",
            field=models.BooleanField(
                default=False,
                help_text="Not yet compared with the official source. Untick it after checking.",
            ),
        ),
    ]
