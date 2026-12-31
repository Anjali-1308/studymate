import datetime
import subprocess
import sys
from unittest import mock

from django.http import Http404
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone, translation
from rest_framework.test import APITestCase

from accounts.models import User
from learning_studio import flashcards, quiz, services
from learning_studio.exceptions import ChooseAnAnswer, NoQuestions
from learning_studio.library.practice import read_practice
from learning_studio.models import (
    Flashcard,
    FlashcardProgress,
    FlashcardReview,
    QuizAnswer,
    QuizAttempt,
    QuizQuestion,
)
from progress.models import StudyActivityLog
from progress.services import local_date

from .test_lessons import StudioTestMixin


class PracticeTestMixin(StudioTestMixin):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        services.load_practice(read_practice(), publish=True)

    def answer(self, attempt, *, right=True, user=None):
        """Answer the open question."""
        user = user or self.user
        answer = quiz.current_answer(user, attempt)
        option = answer.question.options.filter(is_correct=right).first()
        return quiz.answer_question(user, attempt, answer.pk, option.pk)

    def play(self, right_count, **options):
        attempt = quiz.start_quiz(self.user, self.topic, **options)
        for number in range(attempt.total):
            self.answer(attempt, right=number < right_count)
        return attempt

    def page(self, name, *args):
        return reverse(f"learning_studio:{name}", args=[self.goal.pk, self.topic.pk, *args])

    def later(self, **delta):
        return mock.patch(
            "django.utils.timezone.now", return_value=timezone.now() + datetime.timedelta(**delta)
        )


class PracticeLibraryTests(SimpleTestCase):
    def test_right_answers_match_the_real_output(self):
        for topic in read_practice():
            for question in topic["questions"]:
                self.assertIsNotNone(question["answer"])
                if not question["is_output"]:
                    continue
                with self.subTest(topic=topic["topic"], code=question["code"]):
                    done = subprocess.run(
                        [sys.executable, "-I", "-c", question["code"]],
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=True,
                    )
                    right = question["options"][question["answer"]]["en"]
                    self.assertEqual(done.stdout.strip(), right)


class LoadPracticeTests(StudioTestMixin, TestCase):
    def test_load_twice(self):
        self.assertEqual(services.load_practice(read_practice()), (120, 80))
        self.assertEqual(services.load_practice(read_practice(), publish=True), (0, 0))
        self.assertFalse(QuizQuestion.objects.filter(is_published=True).exists())
        self.assertFalse(Flashcard.objects.filter(is_published=True).exists())
        for question in QuizQuestion.objects.prefetch_related("options"):
            self.assertEqual(sum(option.is_correct for option in question.options.all()), 1)

    def test_unpublished_practice_is_hidden(self):
        services.load_practice(read_practice())
        self.assertEqual(quiz.levels_for_topic(self.topic), [])
        self.assertEqual(flashcards.card_states(self.user, self.topic), [])
        with self.assertRaises(NoQuestions):
            quiz.start_quiz(self.user, self.topic)


class QuizTests(PracticeTestMixin, TestCase):
    def test_score_and_history(self):
        attempt = self.play(4)
        self.assertEqual((attempt.score, attempt.total, attempt.percent), (4, 6, 67))
        self.assertTrue(attempt.is_passed)
        self.play(1)
        attempts = quiz.finished_attempts(self.user, self.topic)
        self.assertEqual([item.score for item in attempts], [1, 4])
        self.assertEqual(StudyActivityLog.objects.filter(kind="quiz").count(), 2)

    def test_level_and_language(self):
        attempt = quiz.start_quiz(self.user, self.topic, level="intermediate")
        self.assertEqual(attempt.total, 2)
        with translation.override("hi"):
            attempt = quiz.start_quiz(self.user, self.topic)
        languages = set(attempt.answers.values_list("question__language", flat=True))
        self.assertEqual(languages, {"hi"})
        with self.assertRaises(NoQuestions):
            quiz.start_quiz(self.user, self.topic, level="advanced")

    def test_a_new_quiz_replaces_an_unfinished_one(self):
        quiz.start_quiz(self.user, self.topic)
        second = quiz.start_quiz(self.user, self.topic)
        self.assertEqual(QuizAttempt.objects.get(), second)

    def test_an_answer_counts_once(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        first = self.answer(attempt, right=False)
        right = first.question.options.get(is_correct=True)
        self.assertIsNone(quiz.answer_question(self.user, attempt, first.pk, right.pk))
        first.refresh_from_db()
        self.assertFalse(first.is_correct)

    def test_an_option_of_the_question_is_needed(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        answer = quiz.current_answer(self.user, attempt)
        foreign = QuizQuestion.objects.exclude(pk=answer.question_id).first().options.first()
        for option_id in (None, foreign.pk):
            with self.subTest(option=option_id), self.assertRaises(ChooseAnAnswer):
                quiz.answer_question(self.user, attempt, answer.pk, option_id)

    def test_time_runs_on_after_reloading(self):
        attempt = quiz.start_quiz(self.user, self.topic, is_timed=True)
        shown = quiz.current_answer(self.user, attempt).shown_at
        with self.later(seconds=30):
            answer = quiz.current_answer(self.user, attempt)
            self.assertEqual(answer.shown_at, shown)
            self.assertLessEqual(quiz.seconds_left(answer), 31)

    def test_a_late_answer_is_wrong(self):
        attempt = quiz.start_quiz(self.user, self.topic, is_timed=True)
        quiz.current_answer(self.user, attempt)
        with self.later(seconds=90):
            answer = self.answer(attempt)
        self.assertEqual((answer.is_late, answer.is_correct), (True, False))

    def test_no_answer_when_the_time_is_over(self):
        attempt = quiz.start_quiz(self.user, self.topic, is_timed=True)
        pk = quiz.current_answer(self.user, attempt).pk
        with self.later(seconds=61):
            answer = quiz.answer_question(self.user, attempt, pk, None)
        self.assertEqual((answer.is_late, answer.option), (True, None))

    def test_without_a_timer_there_is_no_hurry(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        quiz.current_answer(self.user, attempt)
        with self.later(hours=5):
            self.assertTrue(self.answer(attempt).is_correct)


class CompletionTests(PracticeTestMixin, TestCase):
    def status(self):
        self.topic.refresh_from_db()
        return self.topic.status

    def test_lessons_and_a_passed_quiz_finish_the_topic(self):
        self.submit()
        self.play(1)
        self.assertEqual(self.status(), "in_progress")
        self.play(6)
        self.assertEqual(self.status(), "completed")

    def test_the_order_does_not_matter(self):
        self.play(6)
        self.assertEqual(self.status(), "in_progress")
        self.submit()
        self.assertEqual(self.status(), "completed")

    def test_weak_topics_follow_the_latest_quiz(self):
        self.play(6)
        self.assertEqual(quiz.weak_topics(self.user), [])
        weak = self.play(1)
        self.assertEqual(quiz.weak_topics(self.user), [weak])
        self.assertEqual(quiz.weak_topics(self.other), [])
        self.assertContains(self.client.get(reverse("dashboard:home")), "Worth revising")
        self.play(6)
        self.assertEqual(quiz.weak_topics(self.user), [])


class FlashcardTests(PracticeTestMixin, TestCase):
    def review(self, slug="card-1", *, is_known=True):
        return flashcards.review_card(self.user, self.topic, slug, is_known=is_known)

    def days(self, progress):
        return (progress.due_date - local_date(self.user)).days

    def test_pauses_grow_and_revision_starts_again(self):
        for pause in (1, 3, 7, 14, 30, 30):
            progress = self.review()
            self.assertEqual(self.days(progress), pause)
            FlashcardProgress.objects.update(due_date=local_date(self.user))
        progress = self.review(is_known=False)
        self.assertEqual((self.days(progress), progress.box), (0, 0))
        self.assertEqual(FlashcardReview.objects.count(), 7)

    def test_extra_practice_does_not_make_the_pause_longer(self):
        due = self.review().due_date
        progress = self.review()
        self.assertEqual((progress.due_date, progress.known_count, progress.box), (due, 2, 1))

    def test_order(self):
        self.review("card-1", is_known=False)
        self.review("card-2")
        states = flashcards.card_states(self.user, self.topic)
        self.assertEqual(
            [(state.card.slug, state.is_due) for state in states],
            [("card-3", True), ("card-4", True), ("card-1", True), ("card-2", False)],
        )

    def test_difficult_cards(self):
        self.review(is_known=False)
        self.assertFalse(self.review(is_known=True).is_difficult)
        self.assertTrue(self.review(is_known=False).is_difficult)

    def test_activity_is_logged_once_a_day(self):
        self.review("card-1")
        self.review("card-2")
        self.assertEqual(StudyActivityLog.objects.filter(kind="flashcards").count(), 1)

    def test_unknown_card(self):
        with self.assertRaises(Http404):
            self.review("nothing")

    def test_progress_counts_in_every_language(self):
        self.review()
        with translation.override("hi"):
            state = flashcards.card_states(self.user, self.topic)[-1]
        self.assertEqual((state.card.language, state.card.slug), ("hi", "card-1"))


class PracticePageTests(PracticeTestMixin, TestCase):
    def test_play_a_quiz(self):
        self.assertContains(self.client.get(self.page("topic")), self.page("quiz"))
        self.assertContains(self.client.get(self.page("quiz")), "Start the quiz")
        response = self.client.post(self.page("quiz"), {"timed": "on"})
        attempt = QuizAttempt.objects.get()
        url = self.page("quiz_attempt", attempt.pk)
        self.assertRedirects(response, url)
        for _number in range(attempt.total):
            page = self.client.get(url)
            answer = page.context["answer"]
            self.assertContains(page, "quiz-timer.js")
            self.assertNotContains(page, "Right answer")
            option = answer.question.options.get(is_correct=True)
            page = self.client.post(url, {"question": answer.pk, "option": option.pk})
            self.assertContains(page, "Right answer")
        self.assertContains(self.client.get(url), "you passed the quiz")
        self.assertContains(self.client.get(self.page("quiz")), "100%")

    def test_a_missing_answer_shows_a_message(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        answer = quiz.current_answer(self.user, attempt)
        url = self.page("quiz_attempt", attempt.pk)
        for data in ({"question": answer.pk}, {"question": answer.pk, "option": "x"}):
            response = self.client.post(url, data, follow=True)
            self.assertContains(response, "Choose an answer.")
        self.assertRedirects(self.client.post(url, {}), url)
        self.assertFalse(QuizAnswer.objects.filter(answered_at__isnull=False).exists())

    def test_weak_result_suggests_revision(self):
        attempt = self.play(0)
        response = self.client.get(self.page("quiz_attempt", attempt.pk))
        self.assertContains(response, "it is worth revising this topic")

    def test_flashcards(self):
        url = self.page("flashcards")
        for _number in range(4):
            card = self.client.get(url).context["state"].card
            response = self.client.post(url, {"card": card.slug, "result": "known"})
            self.assertRedirects(response, url)
        self.assertContains(self.client.get(url), "All cards are done for today")
        self.assertContains(self.client.get(f"{url}?all=1"), "Turn the card over")
        response = self.client.post(url, {"card": "card-1", "result": "revision", "all": "1"})
        self.assertRedirects(response, f"{url}?all=1")
        self.assertEqual(self.client.post(url, {"card": "x", "result": "known"}).status_code, 404)

    def test_topic_without_practice(self):
        self.topic = self.add("My own topic")
        self.assertContains(self.client.get(self.page("quiz")), "There is no quiz")
        self.assertContains(self.client.get(self.page("flashcards")), "There are no flashcards")
        self.assertRedirects(self.client.post(self.page("quiz")), self.page("quiz"))

    def test_other_users_get_404(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        urls = [self.page("quiz"), self.page("quiz_attempt", attempt.pk), self.page("flashcards")]
        self.client.force_login(self.other)
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url).status_code, 404)
        self.client.logout()
        for url in urls:
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), f"{reverse('accounts:login')}?next={url}"
                )

    def test_an_attempt_belongs_to_its_topic(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        self.topic = self.goal.topics.last()
        response = self.client.get(self.page("quiz_attempt", attempt.pk))
        self.assertEqual(response.status_code, 404)


class PracticeAdminTests(PracticeTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(
            User.objects.create_superuser(
                email="admin@example.com", password="correct-Horse-battery-9"
            )
        )
        self.question = QuizQuestion.objects.filter(kind="mcq").first()

    def test_pages_open(self):
        card = Flashcard.objects.first()
        for url in (
            reverse("admin:learning_studio_quizquestion_changelist"),
            reverse("admin:learning_studio_quizquestion_add"),
            reverse("admin:learning_studio_quizquestion_change", args=[self.question.pk]),
            reverse("admin:learning_studio_flashcard_changelist"),
            reverse("admin:learning_studio_flashcard_change", args=[card.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_exactly_one_answer_is_right(self):
        data = {
            "topic": self.question.topic_id,
            "slug": "new-question",
            "language": "en",
            "review_status": "draft",
            "kind": "mcq",
            "level": "beginner",
            "text": "New?",
            "explanation": "Because.",
            "options-TOTAL_FORMS": "2",
            "options-INITIAL_FORMS": "0",
            "options-0-text": "A",
            "options-0-sequence": "1",
            "options-1-text": "B",
            "options-1-sequence": "2",
        }
        url = reverse("admin:learning_studio_quizquestion_add")
        self.assertContains(self.client.post(url, data), "mark exactly one as right")
        self.client.post(url, {**data, "options-0-is_correct": "on"})
        self.assertTrue(QuizQuestion.objects.filter(slug="new-question").exists())


class PracticeApiTests(PracticeTestMixin, APITestCase):
    def api(self, name, *args):
        return reverse(f"learning_api:{name}", args=[self.goal.pk, self.topic.pk, *args])

    def test_play_a_quiz(self):
        response = self.client.post(self.api("quiz"), {"is_timed": True}, format="json")
        self.assertEqual(response.status_code, 201)
        url = self.api("quiz_attempt", response.json()["id"])
        for _number in range(response.json()["total"]):
            question = self.client.get(url).json()["question"]
            self.assertNotIn("explanation", question)
            self.assertEqual(set(question["options"][0]), {"id", "text"})
            right = QuizAnswer.objects.get(pk=question["id"]).question.options.get(is_correct=True)
            data = {"question": question["id"], "option": right.pk}
            answer = self.client.post(url, data, format="json").json()
            self.assertTrue(answer["is_correct"])
            self.assertEqual(self.client.post(url, data, format="json").status_code, 409)
        self.assertTrue(answer["is_finished"])
        self.assertIsNone(self.client.get(url).json()["question"])
        self.assertEqual(self.client.get(self.api("quiz")).json()[0]["percent"], 100)

    def test_cards(self):
        cards = self.client.get(self.api("cards")).json()
        self.assertEqual(len(cards), 4)
        data = {"card": cards[0]["slug"], "is_known": True}
        response = self.client.post(self.api("cards"), data, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.get(self.api("cards")).json()[-1]["is_due"])
        self.assertEqual(self.client.post(self.api("cards"), {}, format="json").status_code, 400)

    def test_other_users_and_guests(self):
        attempt = quiz.start_quiz(self.user, self.topic)
        urls = [self.api("quiz"), self.api("quiz_attempt", attempt.pk), self.api("cards")]
        for expected in (404, 403):
            if expected == 404:
                self.client.force_login(self.other)
            else:
                self.client.logout()
            for url in urls:
                with self.subTest(url=url, expected=expected):
                    self.assertEqual(self.client.get(url).status_code, expected)
                    self.assertEqual(self.client.post(url, {}, format="json").status_code, expected)
