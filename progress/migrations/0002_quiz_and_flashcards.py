from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("progress", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="studyactivitylog",
            name="kind",
            field=models.CharField(
                choices=[
                    ("session", "Study session"),
                    ("lesson", "Lesson"),
                    ("quiz", "Quiz"),
                    ("flashcards", "Flashcards"),
                ],
                max_length=20,
            ),
        ),
    ]
