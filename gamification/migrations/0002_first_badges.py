from django.db import migrations

# slug, English, Hindi, metric, threshold
BADGES = [
    ("first-lesson", "First lesson", "पहला पाठ", "lesson", 1),
    ("ten-lessons", "Ten lessons", "दस पाठ", "lesson", 10),
    ("first-quiz", "First quiz passed", "पहली क्विज़ पास", "quiz", 1),
    ("ten-quizzes", "Quiz expert", "क्विज़ के उस्ताद", "quiz", 10),
    ("ten-exercises", "Problem solver", "सवाल सुलझाने वाले", "exercise", 10),
    ("fifty-exercises", "Practice champion", "अभ्यास के चैंपियन", "exercise", 50),
    ("first-topic", "First topic finished", "पहला टॉपिक पूरा", "topic", 1),
    ("ten-topics", "Ten topics finished", "दस टॉपिक पूरे", "topic", 10),
    ("fifty-topics", "Fifty topics finished", "पचास टॉपिक पूरे", "topic", 50),
    ("three-days", "Three days in a row", "लगातार तीन दिन", "daily_streak", 3),
    ("seven-days", "Seven days in a row", "लगातार सात दिन", "daily_streak", 7),
    ("thirty-days", "Thirty days in a row", "लगातार तीस दिन", "daily_streak", 30),
    ("four-weeks", "Four weeks in a row", "लगातार चार हफ़्ते", "weekly_streak", 4),
    ("ten-hours", "Ten hours of study", "दस घंटे की पढ़ाई", "hours", 10),
    ("fifty-hours", "Fifty hours of study", "पचास घंटे की पढ़ाई", "hours", 50),
    ("five-hundred-points", "500 points", "500 अंक", "points", 500),
]


def add_badges(apps, schema_editor):
    achievement = apps.get_model("gamification", "Achievement")
    for slug, title, title_hi, metric, threshold in BADGES:
        achievement.objects.get_or_create(
            slug=slug,
            defaults={
                "title": title,
                "title_hi": title_hi,
                "metric": metric,
                "threshold": threshold,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("gamification", "0001_initial")]

    operations = [migrations.RunPython(add_badges, migrations.RunPython.noop)]
