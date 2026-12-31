from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("progress", "0002_quiz_and_flashcards")]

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
                    ("game", "Game"),
                    ("practice", "Practice"),
                ],
                max_length=20,
            ),
        ),
    ]
