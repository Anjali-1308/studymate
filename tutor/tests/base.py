from django.utils import timezone

from accounts.models import User
from tutor import selectors
from tutor.models import TopicNote

COURSE = {
    "can_teach": True,
    "title": "Photography",
    "summary": "Take better pictures.",
    "is_exam": False,
    "topics": [
        {"title": "Light", "about": "How light works", "minutes": 45, "importance": 3},
        {"title": "Lenses", "about": "Choosing one", "minutes": 30, "importance": 2},
        {"title": "Editing", "about": "On the computer", "minutes": 60, "importance": 1},
    ],
}
NOTE = {
    "sections": [
        {"kind": "text", "title": "What is it?", "body": "It is **easy**.\n- one\n- two"},
        {"kind": "example", "title": "Example", "body": "", "code": "print(1)"},
        {"kind": "key_points", "title": "Remember", "body": "- <script>x</script>"},
    ]
}


def make_user(email="asha@example.com", **extra):
    return User.objects.create_user(
        email=email, password="x", email_verified_at=timezone.now(), **extra
    )


def save_note(topic, language="en", style="notes"):
    course = selectors.course_title(topic.goal)
    return TopicNote.objects.create(
        key=selectors.key_for(course, topic.title),
        language=language,
        style=style,
        course_title=course,
        topic_title=topic.title,
        sections=[{"code": "", **section} for section in NOTE["sections"]],
        ai_model="test",
    )
