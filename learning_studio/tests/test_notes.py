import datetime

from django.contrib import admin
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from goals.tests.test_topics import TopicTestMixin
from learning_studio import notes
from learning_studio.exceptions import TooManyNotes, UnknownTopic
from learning_studio.models import UserNote
from progress.services import local_date


class NoteTestMixin(TopicTestMixin):
    def setUp(self):
        super().setUp()
        self.topic = self.add("Loops")
        self.note = self.write("For and while", body="A **loop** repeats.", topic=self.topic)

    def write(self, title, *, user=None, **data):
        return notes.create_note(user or self.user, title=title, **data)

    def url(self, name="note", pk=None):
        return reverse(f"learning_studio:{name}", args=[pk or self.note.pk])

    def foreign_topic(self):
        return self.add("Secret plan", goal=self.make_goal(self.other), user=self.other)


class NoteServiceTests(NoteTestMixin, TestCase):
    def test_search_needs_every_word(self):
        self.write("Lists", body="append adds a value")
        self.write("Loop of the other user", user=self.other)

        def titles(search):
            return [note.title for note in notes.notes_for_user(self.user, search=search)]

        self.assertEqual(titles("LOOP repeats"), ["For and while"])
        self.assertEqual(titles("append"), ["Lists"])
        self.assertEqual(titles("loop append"), [])
        self.assertEqual(titles("100%"), [])
        self.assertEqual(titles(""), ["Lists", "For and while"])

    def test_only_own_topics(self):
        topic = self.foreign_topic()
        with self.assertRaises(UnknownTopic):
            self.write("Mine", topic=topic)
        with self.assertRaises(UnknownTopic):
            notes.update_note(self.user, self.note.pk, topic=topic)

    def test_a_note_outlives_its_topic(self):
        self.topic.delete()
        self.note.refresh_from_db()
        self.assertIsNone(self.note.topic)

    def test_revision(self):
        today = local_date(self.user)
        self.assertEqual(list(notes.notes_to_revise(self.user)), [])
        note = notes.plan_revision(self.user, self.note.pk, 7)
        self.assertEqual(note.revise_on, today + datetime.timedelta(days=7))
        self.assertEqual(list(notes.notes_to_revise(self.user)), [])
        UserNote.objects.update(revise_on=today)
        self.assertEqual(list(notes.notes_to_revise(self.user)), [self.note])
        self.assertEqual(list(notes.notes_to_revise(self.other)), [])
        self.assertIsNone(notes.plan_revision(self.user, self.note.pk, 0).revise_on)

    def test_limit(self):
        old, notes.MAX_NOTES = notes.MAX_NOTES, 1
        self.addCleanup(setattr, notes, "MAX_NOTES", old)
        with self.assertRaises(TooManyNotes):
            self.write("One too many")


class NotePrivacyTests(NoteTestMixin, TestCase):
    def test_other_users_get_404(self):
        self.client.force_login(self.other)
        for name in ("note", "note_edit", "note_delete"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(self.url(name)).status_code, 404)
        data = {"title": "Changed", "days": "1"}
        for name in ("note_edit", "note_delete", "note_revise"):
            with self.subTest(name=name):
                self.assertEqual(self.client.post(self.url(name), data).status_code, 404)
        self.assertNotContains(self.client.get(reverse("learning_studio:notes")), "For and while")
        self.note.refresh_from_db()
        self.assertEqual((self.note.title, self.note.revise_on), ("For and while", None))

    def test_login_is_required(self):
        self.client.logout()
        for url in (reverse("learning_studio:notes"), self.url(), self.url("note_edit")):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), f"{reverse('accounts:login')}?next={url}"
                )

    def test_administrators_cannot_read_notes(self):
        self.assertFalse(admin.site.is_registered(UserNote))
        self.assertNotIn(self.note.title, str(self.note))
        self.client.force_login(
            User.objects.create_superuser(
                email="admin@example.com", password="correct-Horse-battery-9"
            )
        )
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_topics_of_others_are_no_choice(self):
        topic = self.foreign_topic()
        url = reverse("learning_studio:note_add")
        self.assertNotContains(self.client.get(f"{url}?topic={topic.pk}"), "Secret plan")
        response = self.client.post(url, {"title": "Mine", "topic": topic.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(UserNote.objects.count(), 1)


class NotePageTests(NoteTestMixin, TestCase):
    def test_write_change_and_delete(self):
        url = reverse("learning_studio:note_add")
        page = self.client.get(f"{url}?topic={self.topic.pk}")
        self.assertContains(page, "Learn Python: Loops")
        self.assertEqual(page.context["form"].initial["topic"], self.topic.pk)
        response = self.client.post(url, {"title": "New", "body": "x", "topic": self.topic.pk})
        note = UserNote.objects.get(title="New")
        self.assertRedirects(response, self.url(pk=note.pk))
        self.assertEqual((note.user, note.topic), (self.user, self.topic))

        self.client.post(self.url("note_edit", note.pk), {"title": "Changed", "body": ""})
        note.refresh_from_db()
        self.assertEqual((note.title, note.body, note.topic), ("Changed", "", None))

        self.assertContains(self.client.get(self.url("note_delete", note.pk)), "Changed")
        self.client.post(self.url("note_delete", note.pk))
        self.assertFalse(UserNote.objects.filter(pk=note.pk).exists())

    def test_text_is_formatted_and_escaped(self):
        self.assertContains(self.client.get(self.url()), "<strong>loop</strong>")
        note = self.write("<b>T</b>", body="<script>x</script>")
        response = self.client.get(self.url(pk=note.pk))
        self.assertNotContains(response, "<script>x</script>")
        self.assertNotContains(response, "<b>T</b>")

    def test_list_search_and_pages(self):
        for number in range(25):
            self.write(f"Extra {number}")
        url = reverse("learning_studio:notes")
        self.assertContains(self.client.get(url), "Older")
        self.assertContains(self.client.get(f"{url}?page=2"), "For and while")
        self.assertContains(self.client.get(f"{url}?q=repeats"), "For and while")
        self.assertContains(self.client.get(f"{url}?q=nothing"), "No note contains")

    def test_revision_on_the_pages(self):
        self.assertRedirects(self.client.post(self.url("note_revise"), {"days": "30"}), self.url())
        self.assertContains(self.client.get(self.url()), "This note comes back on")
        self.client.post(self.url("note_revise"), {"days": "999"})
        UserNote.objects.update(revise_on=local_date(self.user))
        self.assertContains(self.client.get(reverse("dashboard:home")), "Notes to revise today: 1.")
        self.assertContains(self.client.get(reverse("learning_studio:notes")), "To revise today")

    def test_topic_page_shows_its_notes(self):
        self.write("Without a topic")
        url = reverse("learning_studio:topic", args=[self.goal.pk, self.topic.pk])
        response = self.client.get(url)
        self.assertContains(response, "For and while")
        self.assertNotContains(response, "Without a topic")


class NoteApiTests(NoteTestMixin, APITestCase):
    def api(self, name="note", *args):
        return reverse(f"learning_api:{name}", args=args)

    def test_write_change_revise_and_delete(self):
        data = {"title": "New", "body": "x", "topic": self.topic.pk}
        response = self.client.post(self.api("notes"), data, format="json")
        self.assertEqual(response.status_code, 201)
        pk = response.json()["id"]
        response = self.client.patch(self.api("note", pk), {"title": "Changed"}, format="json")
        self.assertEqual((response.json()["title"], response.json()["body"]), ("Changed", "x"))
        found = self.client.get(self.api("notes"), {"q": "changed"}).json()
        self.assertEqual([note["id"] for note in found], [pk])
        response = self.client.post(self.api("note_revision", pk), {"days": 1}, format="json")
        self.assertIsNotNone(response.json()["revise_on"])
        response = self.client.post(self.api("note_revision", pk), {"days": 5}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.delete(self.api("note", pk)).status_code, 204)

    def test_foreign_topic(self):
        data = {"title": "Mine", "topic": self.foreign_topic().pk}
        response = self.client.post(self.api("notes"), data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("topic", response.json())

    def test_other_users_and_guests(self):
        url = self.api("note", self.note.pk)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.api("notes")).json(), [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"title": "x"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(self.api("notes")).status_code, 403)
