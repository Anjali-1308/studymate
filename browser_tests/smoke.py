"""Opens the pages in a real browser, at the width of a phone and of a computer.

Not part of the normal test run. See "Browser test" in README.md.
"""

import datetime
import re
from pathlib import Path

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from accounts.models import User
from accounts.profile_services import set_language
from goals import services as goal_services
from goals import topic_services
from learning_studio import exercises, notes, services
from learning_studio.library import read_library
from learning_studio.library.exercises import read_exercises
from learning_studio.library.practice import read_practice
from planner import services as planner
from planner.selectors import local_today
from progress.services import record_activity
from syllabus.models import SyllabusTemplate
from syllabus.tests.library import load_small_library
from tutor.tests.base import save_note

SIZES = {"phone": (360, 740), "computer": (1280, 900)}
SCREENSHOTS = Path("browser-screenshots")

TOO_WIDE = """() => {
  const limit = document.documentElement.clientWidth + 1;
  if (document.documentElement.scrollWidth <= limit) return "";
  const wide = [...document.querySelectorAll("body *")].filter(
    (item) => item.getBoundingClientRect().right > limit);
  return wide.slice(0, 3).map((item) => item.outerHTML.slice(0, 160)).join(" | ");
}"""

WITHOUT_NAME = """() => [...document.querySelectorAll("input, select, textarea, button, a")]
  .filter((item) => item.type !== "hidden" && item.offsetParent !== null)
  .filter((item) => !(item.labels?.length || item.ariaLabel || item.textContent.trim()
    || item.getAttribute("aria-labelledby")))
  .map((item) => item.outerHTML.slice(0, 160)).join(" | ")"""


@override_settings(GEMINI_API_KEY="not-a-real-key")
class BrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        load_small_library()
        services.load_lessons(read_library(), publish=True)
        services.load_practice(read_practice(), publish=True)
        services.load_exercises(read_exercises(), publish=True)
        self.learner = self.make_user("asha@example.com")
        self.staff = self.make_user("staff@example.com", is_staff=True, is_superuser=True)
        today = local_today(self.learner)
        self.goal = goal_services.create_goal(
            self.learner,
            {
                "title": "Learn Python",
                "description": "",
                "subject": "Python",
                "level": "beginner",
                "start_date": today,
                "target_date": today + datetime.timedelta(days=60),
                "daily_minutes": 60,
                "planning_mode": "manual",
            },
        )
        template = SyllabusTemplate.objects.get(slug="python-beginner")
        topic_services.apply_template(self.learner, self.goal.pk, template)
        planner.generate_timetable(self.learner)
        self.topic = self.goal.topics.first()
        self.note = notes.create_note(
            self.learner, title="Loops", body="**for** and `while`\n- one\n- two", topic=self.topic
        )
        for language in ("en", "hi"):
            save_note(self.topic, language)
            save_note(self.topic, language, style="easy")
        record_activity(self.learner, kind="session", event_key="session:0", minutes=30)

    def make_user(self, email, **extra):
        return User.objects.create_user(
            email=email,
            password="correct-Horse-battery-9",
            first_name="Asha",
            email_verified_at=timezone.now(),
            **extra,
        )

    def studio(self, name, *args, topic=None):
        topic = topic or self.topic
        return reverse(f"learning_studio:{name}", args=[self.goal.pk, topic.pk, *args])

    def learner_pages(self):
        practice = exercises.exercises_for_topic(self.topic)
        return [
            reverse("dashboard:home"),
            reverse("dashboard:progress"),
            reverse("goals:list"),
            reverse("goals:start"),
            reverse("goals:detail", args=[self.goal.pk]),
            reverse("planner:timetable"),
            reverse("accounts:profile"),
            reverse("notifications:list"),
            reverse("notifications:preferences"),
            reverse("learning_studio:notes"),
            reverse("learning_studio:note", args=[self.note.pk]),
            reverse("learning_studio:note_add"),
            self.studio("topic"),
            reverse("tutor:notes", args=[self.goal.pk, self.topic.pk]) + "?easy=1",
            self.studio("lesson", "lesson-1"),
            self.studio("lesson", "lesson-1", topic=self.goal.topics.last()),
            self.studio("quiz"),
            self.studio("flashcards"),
            self.studio("games"),
            self.studio("practice"),
            *(self.studio("exercise", item.slug) for item in practice),
        ]

    def test_pages(self):
        visitor_pages = [
            reverse("dashboard:landing"),
            reverse("accounts:login"),
            reverse("accounts:register"),
            reverse("accounts:password_reset"),
        ]
        staff_pages = [
            reverse("dashboard:management"),
            reverse("dashboard:content"),
            reverse("dashboard:content_topic", args=[self.topic.catalog_topic_id]),
        ]
        with sync_playwright() as playwright:
            self.browser = playwright.chromium.launch()
            for size in SIZES:
                self.visit(size, "visitor", None, visitor_pages)
                self.visit(size, "learner-en", self.learner, self.learner_pages())
                self.visit(size, "staff", self.staff, staff_pages)
            set_language(self.learner, "hi")
            self.visit("phone", "learner-hi", self.learner, self.learner_pages())
            set_language(self.learner, "en")
            self.use_the_page()
            self.browser.close()

    def open(self, size, user):
        width, height = SIZES[size]
        context = self.browser.new_context(viewport={"width": width, "height": height})
        if user:
            client = Client()
            client.force_login(user)
            cookie = client.cookies["sessionid"].value
            context.add_cookies(
                [{"name": "sessionid", "value": cookie, "url": self.live_server_url}]
            )
        page = context.new_page()
        self.problems = []
        page.on("console", self.note_console)
        page.on("pageerror", lambda error: self.problems.append(str(error)))
        return context, page

    def note_console(self, message):
        if message.type == "error":
            self.problems.append(message.text)

    def visit(self, size, name, user, paths):
        context, page = self.open(size, user)
        folder = SCREENSHOTS / f"{name}-{size}"
        for number, path in enumerate(paths, start=1):
            with self.subTest(size=size, name=name, path=path):
                self.problems.clear()
                response = page.goto(self.live_server_url + path, wait_until="networkidle")
                self.assertEqual(response.status, 200)
                slug = re.sub(r"\W+", "-", path).strip("-") or "start"
                page.screenshot(path=folder / f"{number:02}-{slug}.png", full_page=True)
                self.assertEqual(self.problems, [])
                self.assertEqual(page.evaluate(TOO_WIDE), "")
                self.assertEqual(page.evaluate(WITHOUT_NAME), "")
        context.close()

    def use_the_page(self):
        """The parts that need JavaScript, and one quiz from start to end."""
        context, page = self.open("phone", self.learner)
        base = self.live_server_url

        with self.subTest("chart"):
            page.goto(base + reverse("dashboard:progress"), wait_until="networkidle")
            self.assertTrue(page.evaluate("Boolean(Chart.getChart('week-chart'))"))

        with self.subTest("menu"):
            page.locator(".navbar-toggler").click()
            page.get_by_role("link", name="Timetable", exact=True).first.click()
            page.wait_for_url(f"**{reverse('planner:timetable')}")

        with self.subTest("speaker"):
            page.goto(base + reverse("tutor:notes", args=[self.goal.pk, self.topic.pk]))
            page.get_by_role("button", name="Listen").wait_for()

        with self.subTest("one name makes a course"):
            page.goto(base + reverse("dashboard:home"))
            page.locator("#ask-text").fill("sql")
            page.get_by_role("button", name="Make my course").click()
            page.get_by_role("heading", level=1, name="SQL").wait_for()

        with self.subTest("flashcard"):
            page.goto(base + self.studio("flashcards"))
            known = page.get_by_role("button", name="I know it")
            self.assertFalse(known.is_visible())
            page.locator(".flashcard summary").click()
            known.click()
            page.get_by_text("Cards for today: 3").wait_for()

        with self.subTest("quiz with a timer"):
            page.goto(base + self.studio("quiz"))
            page.locator("#timed").check()
            page.get_by_role("button", name="Start the quiz").click()
            first = page.locator("#quiz-timer").inner_text()
            page.wait_for_timeout(2100)
            self.assertLess(int(page.locator("#quiz-timer").inner_text()), int(first))
            for number in range(1, 7):
                page.get_by_text(f"Question {number} of 6").wait_for()
                page.locator("input[name=option]").first.check()
                page.get_by_role("button", name="Check the answer").click()
                page.get_by_text(re.compile("^(Next question|See the result)$")).click()
            page.get_by_role("heading", name="Quiz result").wait_for()

        self.assertEqual(self.problems, [])
        context.close()
