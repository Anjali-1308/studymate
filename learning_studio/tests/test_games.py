import datetime
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone, translation
from rest_framework.test import APITestCase

from accounts.models import User
from goals import topic_services
from learning_studio import exercises, games, services
from learning_studio.exceptions import AnswerIncomplete, NoExercises
from learning_studio.library.exercises import read_exercises
from learning_studio.models import ExerciseSubmission, GameRound, PracticeExercise
from progress.models import StudyActivityLog
from syllabus.models import SyllabusTemplate

from .run_exercises import problems
from .test_lessons import StudioTestMixin


def raw_right(exercise, seed):
    """The right answer in the form in which a learner sends it."""
    view, data = exercises.shown(exercise, seed), exercise.data
    if exercise.kind == "fill":
        return {"text": data["answers"][0]}
    if exercise.kind == "output":
        return {"text": data["output"]}
    if exercise.kind == "error":
        return {"line": data["line"]}
    if exercise.kind == "match":
        return {"choices": [view["right"].index(right) for _left, right in data["pairs"]]}
    return {"choices": [data["lines"].index(line) + 1 for line in view["lines"]]}


def raw_wrong(exercise, seed):
    if exercise.kind in ("fill", "output"):
        return {"text": "wrong"}
    if exercise.kind == "error":
        return {"line": 1 if exercise.data["line"] != 1 else 2}
    right = raw_right(exercise, seed)["choices"]
    return {"choices": [*right[1:], right[0]]}


class GameTestMixin(StudioTestMixin):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        services.load_exercises(read_exercises(), publish=True)

    def play(self, game="challenge", *, right=True):
        game_round = games.start_round(self.user, self.topic, game)
        while submission := games.current_submission(self.user, game_round):
            self.answer(game_round, submission, right=right)
        return game_round

    def answer(self, game_round, submission, *, right=True):
        make = raw_right if right else raw_wrong
        raw = make(submission.exercise, submission.pk)
        return games.answer_round(self.user, game_round, submission.pk, **raw)

    def exercise(self, kind):
        found = exercises.exercises_for_topic(self.topic)
        return next(item for item in found if item.kind == kind)

    def page(self, name, *args):
        return reverse(f"learning_studio:{name}", args=[self.goal.pk, self.topic.pk, *args])

    def later(self, seconds):
        now = timezone.now() + datetime.timedelta(seconds=seconds)
        return mock.patch("django.utils.timezone.now", return_value=now)


class ExerciseLibraryTests(SimpleTestCase):
    def test_every_exercise_works(self):
        """Run our own code: answers, outputs, mistakes, and only one right order."""
        for topic in read_exercises():
            for exercise in topic["exercises"]:
                with self.subTest(topic=topic["topic"], kind=exercise["kind"]):
                    self.assertEqual(problems(topic["topic"], exercise), [])


class LoadExercisesTests(StudioTestMixin, TestCase):
    def test_load_twice(self):
        self.assertEqual(services.load_exercises(read_exercises()), 132)
        self.assertEqual(services.load_exercises(read_exercises(), publish=True), 0)
        self.assertFalse(PracticeExercise.objects.filter(is_published=True).exists())
        for exercise in PracticeExercise.objects.all():
            exercise.clean()
        self.assertEqual(games.games_for_topic(self.topic), [])
        with self.assertRaises(NoExercises):
            games.start_round(self.user, self.topic, "fill")


class CheckingTests(GameTestMixin, TestCase):
    def test_right_and_wrong_answers_of_every_kind(self):
        for exercise in PracticeExercise.objects.all():
            for make, expected in ((raw_right, True), (raw_wrong, False)):
                with self.subTest(exercise=str(exercise), expected=expected):
                    raw = make(exercise, 7)
                    response = exercises.read_response(exercise, 7, **raw)
                    self.assertEqual(exercises.is_right(exercise, response), expected)

    def test_shuffled_parts_never_show_the_answer(self):
        for kind, name in (("arrange", "lines"), ("match", "right")):
            exercise = self.exercise(kind)
            right = exercise.data.get("lines") or [pair[1] for pair in exercise.data["pairs"]]
            for seed in range(30):
                self.assertNotEqual(exercises.shown(exercise, seed)[name], right)

    def test_spaces_and_quotes_do_not_matter(self):
        output = PracticeExercise(kind="output", data={"output": "['a', 'b']\n5"})
        self.assertTrue(exercises.is_right(output, {"text": '["a",  "b"]\r\n\r\n5 '}))
        self.assertFalse(exercises.is_right(output, {"text": "['A', 'b']\n5"}))
        fill = PracticeExercise(kind="fill", data={"answers": ["0, 3"]})
        self.assertTrue(exercises.is_right(fill, {"text": "0,3"}))
        word = PracticeExercise(kind="fill", data={"answers": ["WHERE"], "ignore_case": True})
        self.assertTrue(exercises.is_right(word, {"text": "where"}))
        word.data["ignore_case"] = False
        self.assertFalse(exercises.is_right(word, {"text": "where"}))

    def test_incomplete_answers(self):
        for kind, raw in (
            ("fill", {"text": "  "}),
            ("output", {}),
            ("error", {"line": 99}),
            ("error", {}),
            ("match", {"choices": [0, None, 1, 2]}),
            ("match", {"choices": [0, 1, 2, 99]}),
            ("match", {"choices": [0]}),
            ("arrange", {"choices": [1, 1, 2]}),
            ("arrange", {"choices": [None, 1, 2]}),
            ("arrange", {"choices": []}),
        ):
            with self.subTest(kind=kind, raw=raw), self.assertRaises(AnswerIncomplete):
                exercises.read_response(self.exercise(kind), 1, **raw)

    def test_admin_data_must_fit(self):
        for kind, code, data in (
            ("fill", "no gap", {"answers": ["x"]}),
            ("fill", "___", {"answers": []}),
            ("match", "", {"pairs": [["a", "b"]]}),
            ("match", "", {"pairs": [["a"], ["b"]]}),
            ("arrange", "", {"lines": "ab"}),
            ("output", "", {}),
            ("error", "one line", {"line": 2}),
            ("error", "one line", []),
        ):
            with self.subTest(kind=kind, data=data), self.assertRaises(ValidationError):
                PracticeExercise(kind=kind, code=code, data=data).clean()


class GameTests(GameTestMixin, TestCase):
    def test_points_and_log(self):
        game_round = self.play()
        self.assertEqual((game_round.score, game_round.total), (5, 5))
        self.assertEqual(game_round.points, 50)
        self.assertEqual(self.play(right=False).points, 0)
        self.assertEqual(games.best_points(self.user, self.topic), {"challenge": 50})
        self.assertEqual(StudyActivityLog.objects.filter(kind="game").count(), 2)

    def test_a_hint_costs_points(self):
        game_round = games.start_round(self.user, self.topic, "fill")
        submission = games.current_submission(self.user, game_round)
        games.use_hint(self.user, game_round, submission.pk)
        self.assertEqual(self.answer(game_round, submission).points, 5)

    def test_later_topics_mix_in_earlier_ones(self):
        self.topic = self.goal.topics.all()[2]
        game_round = games.start_round(self.user, self.topic, "fill")
        self.assertEqual(game_round.total, 3)
        kinds = set(game_round.submissions.values_list("exercise__kind", flat=True))
        self.assertEqual(kinds, {"fill"})

    def test_the_level_counts_different_exercises(self):
        self.play()
        self.play()
        self.assertEqual(games.player_level(self.user), {"level": 2, "solved": 5, "to_next": 5})
        with translation.override("hi"):
            self.play()
        self.assertEqual(games.player_level(self.user)["solved"], 5)
        self.assertEqual(games.player_level(self.other)["level"], 1)

    def test_an_answer_counts_once(self):
        game_round = games.start_round(self.user, self.topic, "challenge")
        submission = games.current_submission(self.user, game_round)
        self.answer(game_round, submission, right=False)
        self.assertIsNone(self.answer(game_round, submission))
        submission.refresh_from_db()
        self.assertFalse(submission.is_correct)

    def test_the_challenge_ends_with_its_time(self):
        game_round = games.start_round(self.user, self.topic, "challenge")
        self.answer(game_round, games.current_submission(self.user, game_round))
        submission = games.current_submission(self.user, game_round)
        with self.later(games.CHALLENGE_SECONDS + 60):
            self.assertIsNone(self.answer(game_round, submission))
        self.assertIsNotNone(game_round.finished_at)
        self.assertEqual((game_round.score, game_round.total), (1, 5))

    def test_an_answer_on_the_way_still_counts(self):
        game_round = games.start_round(self.user, self.topic, "challenge")
        submission = games.current_submission(self.user, game_round)
        with self.later(games.CHALLENGE_SECONDS + 1):
            self.assertTrue(self.answer(game_round, submission).is_correct)
        self.assertEqual(game_round.score, 1)

    def test_a_new_round_replaces_an_unfinished_one(self):
        games.start_round(self.user, self.topic, "fill")
        second = games.start_round(self.user, self.topic, "output")
        self.assertEqual(GameRound.objects.get(), second)

    def test_sql_topics(self):
        goal = self.make_goal(title="Learn SQL")
        topic_services.apply_template(self.user, goal.pk, SyllabusTemplate.objects.get(slug="sql"))
        self.topic = goal.topics.get(catalog_topic__slug="joins")
        self.assertEqual(self.play().score, 10)


class PracticeModeTests(GameTestMixin, TestCase):
    def test_try_until_it_is_right(self):
        exercise = self.exercise("arrange")
        wrong = games.practise(self.user, self.topic, exercise, **raw_wrong(exercise, exercise.pk))
        right = games.practise(self.user, self.topic, exercise, **raw_right(exercise, exercise.pk))
        self.assertEqual((wrong.is_correct, right.is_correct), (False, True))
        self.assertEqual(ExerciseSubmission.objects.filter(round=None).count(), 2)
        solved = exercises.solved_exercises(self.user)
        self.assertEqual(solved, {(exercise.topic_id, exercise.slug)})
        self.assertEqual(StudyActivityLog.objects.filter(kind="practice").count(), 1)
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.status, "in_progress")


class GamePageTests(GameTestMixin, TestCase):
    def test_play_every_game(self):
        self.assertContains(self.client.get(self.page("topic")), self.page("games"))
        for game in GameRound.Game.values:
            with self.subTest(game=game):
                response = self.client.post(self.page("games"), {"game": game})
                game_round = GameRound.objects.first()
                url = self.page("game", game_round.pk)
                self.assertRedirects(response, url)
                for _number in range(game_round.total):
                    page = self.client.get(url)
                    submission = page.context["submission"]
                    self.assertNotContains(page, submission.exercise.explanation)
                    data = raw_right(submission.exercise, submission.pk)
                    response = self.client.post(
                        url, {"submission": submission.pk, **data}, follow=True
                    )
                    self.assertEqual(response.status_code, 200)
                game_round.refresh_from_db()
                self.assertEqual(game_round.score, game_round.total)
                self.assertContains(self.client.get(url), "Play again")
        self.assertContains(self.client.get(self.page("games")), "Best result")

    def test_hint_and_incomplete_answer(self):
        game_round = games.start_round(self.user, self.topic, "fill")
        submission = games.current_submission(self.user, game_round)
        url = self.page("game", game_round.pk)
        self.assertNotContains(self.client.get(url), submission.exercise.hint)
        data = {"submission": submission.pk, "action": "hint"}
        self.assertContains(self.client.post(url, data, follow=True), submission.exercise.hint)
        response = self.client.post(url, {"submission": submission.pk}, follow=True)
        self.assertContains(response, "Your answer is not complete")

    def test_unknown_game(self):
        self.assertRedirects(
            self.client.post(self.page("games"), {"game": "x"}), self.page("games")
        )

    def test_practice_pages(self):
        self.assertContains(self.client.get(self.page("practice")), "Try as often as you like")
        for exercise in exercises.exercises_for_topic(self.topic):
            with self.subTest(kind=exercise.kind):
                url = self.page("exercise", exercise.slug)
                self.assertNotContains(self.client.get(url), exercise.explanation)
                self.assertContains(self.client.get(f"{url}?solution=1"), exercise.explanation)
                page = self.client.post(url, raw_wrong(exercise, exercise.pk))
                self.assertContains(page, "Not yet. Try again")
                page = self.client.post(url, raw_right(exercise, exercise.pk))
                self.assertContains(page, exercise.explanation)
        self.assertContains(self.client.get(self.page("practice")), "Solved")
        self.assertEqual(self.client.get(self.page("exercise", "nothing")).status_code, 404)

    def test_learner_text_is_escaped(self):
        url = self.page("exercise", self.exercise("fill").slug)
        response = self.client.post(url, {"text": '"><script>x</script>'})
        self.assertNotContains(response, "<script>x</script>")

    def test_topic_without_exercises(self):
        self.topic = self.add("My own topic")
        self.assertContains(self.client.get(self.page("games")), "There are no games")
        self.assertContains(self.client.get(self.page("practice")), "There are no exercises")
        response = self.client.post(self.page("games"), {"game": "fill"})
        self.assertRedirects(response, self.page("games"))

    def test_other_users_get_404(self):
        game_round = games.start_round(self.user, self.topic, "fill")
        urls = [
            self.page("games"),
            self.page("game", game_round.pk),
            self.page("practice"),
            self.page("exercise", "exercise-1"),
        ]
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

    def test_admin_pages(self):
        self.client.force_login(
            User.objects.create_superuser(
                email="admin@example.com", password="correct-Horse-battery-9"
            )
        )
        pk = PracticeExercise.objects.first().pk
        for url in (
            reverse("admin:learning_studio_practiceexercise_changelist"),
            reverse("admin:learning_studio_practiceexercise_add"),
            reverse("admin:learning_studio_practiceexercise_change", args=[pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class GameApiTests(GameTestMixin, APITestCase):
    def api(self, name, *args):
        return reverse(f"learning_api:{name}", args=[self.goal.pk, self.topic.pk, *args])

    def test_play(self):
        self.assertIn("challenge", self.client.get(self.api("games")).json()["games"])
        response = self.client.post(self.api("games"), {"game": "challenge"}, format="json")
        self.assertEqual(response.status_code, 201)
        url = self.api("game", response.json()["id"])
        for _number in range(response.json()["total"]):
            exercise = self.client.get(url).json()["exercise"]
            for secret in ("data", "solution", "explanation"):
                self.assertNotIn(secret, exercise)
            submission = ExerciseSubmission.objects.get(pk=exercise["submission"])
            data = {
                "submission": submission.pk,
                **raw_right(submission.exercise, submission.pk),
            }
            result = self.client.post(url, data, format="json").json()
            self.assertTrue(result["is_correct"])
            self.assertEqual(self.client.post(url, data, format="json").status_code, 409)
        self.assertTrue(result["is_finished"])
        self.assertIsNone(self.client.get(url).json()["exercise"])

    def test_practice(self):
        self.assertEqual(len(self.client.get(self.api("practice")).json()), 5)
        exercise = self.exercise("match")
        url = self.api("exercise", exercise.slug)
        response = self.client.post(url, raw_right(exercise, exercise.pk), format="json")
        self.assertTrue(response.json()["is_correct"])
        response = self.client.post(url, {}, format="json")
        self.assertEqual(
            (response.status_code, response.json()["code"]), (400, "answer_incomplete")
        )

    def test_other_users_and_guests(self):
        game_round = games.start_round(self.user, self.topic, "fill")
        urls = [self.api("games"), self.api("game", game_round.pk), self.api("practice")]
        self.client.force_login(self.other)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        url = self.api("exercise", "exercise-1")
        self.assertEqual(self.client.post(url, {"text": "x"}, format="json").status_code, 404)
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
