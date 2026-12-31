from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation
from rest_framework.test import APITestCase

from accounts.models import User
from syllabus import starter
from syllabus.models import CatalogTopic, SyllabusRequest, SyllabusTemplate
from syllabus.selectors import published_template, search_templates
from syllabus.services import load_starter_library, record_missing_syllabus


class SyllabusTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_starter_library(starter.SUBJECTS, starter.TOPICS, starter.TEMPLATES, publish=True)


class StarterLibraryTests(SyllabusTestCase):
    def test_every_syllabus_is_complete(self):
        self.assertEqual(SyllabusTemplate.objects.count(), len(starter.TEMPLATES))
        for template in SyllabusTemplate.objects.prefetch_related("items__topic"):
            with self.subTest(template=template.slug):
                self.assertTrue(template.title_hi and template.keywords and template.source)
                topics = [item.topic for item in template.items.all()]
                self.assertGreaterEqual(len(topics), 5)
                # Titles become topic names in a goal, where they must be unique.
                self.assertEqual(len({topic.title for topic in topics}), len(topics))
                self.assertEqual(len({topic.title_hi for topic in topics}), len(topics))
                self.assertTrue(all(topic.title_hi for topic in topics))

    def test_exams_share_topics(self):
        percentage = CatalogTopic.objects.get(subject__slug="quant", slug="percentage")
        self.assertGreaterEqual(SyllabusTemplate.objects.filter(items__topic=percentage).count(), 3)

    def test_loading_again_keeps_admin_changes(self):
        SyllabusTemplate.objects.filter(slug="sql").update(title="My SQL", is_published=False)
        call_command("load_starter_syllabus", verbosity=0)
        self.assertEqual(SyllabusTemplate.objects.count(), len(starter.TEMPLATES))
        template = SyllabusTemplate.objects.get(slug="sql")
        self.assertEqual((template.title, template.is_published), ("My SQL", False))


class UnpublishedTests(TestCase):
    def test_starter_syllabi_wait_for_review(self):
        call_command("load_starter_syllabus", verbosity=0)
        self.assertEqual(search_templates("python"), [])
        self.assertIsNone(published_template(SyllabusTemplate.objects.first().pk))


class SearchTests(SyllabusTestCase):
    def test_people_find_what_they_type(self):
        cases = {
            "python": "python-beginner",
            "advanced python": "python-advanced",
            "computer basics": "computer-basics",
            "I want to learn Java": "java-beginner",
            "ssc cgl ki taiyari": "ssc-cgl-tier-1",
            "SSC CGL": "ssc-cgl-tier-1",
            "railway": "rrb-ntpc-cbt-1",
            "रेलवे की तैयारी": "rrb-ntpc-cbt-1",
            "bank po": "ibps-po-prelims",
            "UPSC": "upsc-prelims",
            "MCA entrance": "nimcet",
            "class 10 maths": "class-10-maths",
            "कक्षा 10 विज्ञान": "class-10-science",
            "english bolna": "spoken-english",
            "अंग्रेज़ी": "spoken-english",
            "website": "web-development",
        }
        for text, slug in cases.items():
            with self.subTest(text=text):
                found = search_templates(text)
                self.assertTrue(found)
                self.assertEqual(found[0].slug, slug)

    def test_government_jobs_find_every_exam(self):
        for text in ("sarkari naukri", "government job", "सरकारी नौकरी"):
            with self.subTest(text=text):
                slugs = {template.slug for template in search_templates(text)}
                self.assertTrue(
                    {"ssc-cgl-tier-1", "rrb-ntpc-cbt-1", "ibps-po-prelims", "upsc-prelims"} <= slugs
                )

    def test_unknown_and_empty_searches(self):
        for text in ("zzzunknown", "guitar basics", "guitar for beginners"):
            self.assertEqual(search_templates(text), [])
        self.assertEqual(len(search_templates("")), len(starter.TEMPLATES))
        self.assertIsNone(published_template("abc"))

    def test_missing_syllabus_is_counted_without_the_user(self):
        for text in ("Guitar!", "  guitar "):
            record_missing_syllabus(text)
        record_missing_syllabus("  ")
        request = SyllabusRequest.objects.get()
        self.assertEqual((request.text, request.count), ("guitar", 2))
        self.assertFalse(any(field.is_relation for field in SyllabusRequest._meta.get_fields()))

    def test_title_follows_the_language(self):
        template = SyllabusTemplate.objects.get(slug="python-beginner")
        with translation.override("hi"):
            self.assertEqual(template.local_title, template.title_hi)
            template.title_hi = ""
            self.assertEqual(template.local_title, template.title)


class ModelTests(SyllabusTestCase):
    def test_a_topic_is_in_a_syllabus_once(self):
        item = SyllabusTemplate.objects.get(slug="sql").items.first()
        item.pk = None
        with self.assertRaises(IntegrityError), transaction.atomic():
            item.save()


class AdminTests(SyllabusTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email="admin@example.com", password="correct-Horse-battery-9"
        )
        self.client.force_login(self.admin)

    def test_pages_open(self):
        template = SyllabusTemplate.objects.get(slug="python-beginner")
        for url in (
            reverse("admin:syllabus_syllabustemplate_changelist"),
            reverse("admin:syllabus_syllabustemplate_add"),
            reverse("admin:syllabus_syllabustemplate_change", args=[template.pk]),
            reverse("admin:syllabus_catalogtopic_changelist"),
            reverse("admin:syllabus_syllabusrequest_changelist"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_publish_and_unpublish(self):
        url = reverse("admin:syllabus_syllabustemplate_changelist")
        ids = list(SyllabusTemplate.objects.values_list("pk", flat=True))
        self.client.post(url, {"action": "unpublish", "_selected_action": ids})
        self.assertFalse(SyllabusTemplate.objects.filter(is_published=True).exists())

        subject = SyllabusTemplate.objects.first().subject
        empty = SyllabusTemplate.objects.create(subject=subject, title="Empty", slug="empty")
        self.client.post(url, {"action": "publish", "_selected_action": [*ids, empty.pk]})
        self.assertEqual(SyllabusTemplate.objects.filter(is_published=True).count(), len(ids))

    def test_learners_cannot_manage_syllabi(self):
        learner = User.objects.create_user(
            email="asha@example.com", password="x", email_verified_at=timezone.now()
        )
        self.client.force_login(learner)
        response = self.client.get(reverse("admin:syllabus_syllabustemplate_changelist"))
        self.assertEqual(response.status_code, 302)


class ApiTests(APITestCase):
    def test_search(self):
        url = "/api/v1/syllabus/templates/"
        self.assertEqual(self.client.get(url).status_code, 403)
        load_starter_library(starter.SUBJECTS, starter.TOPICS, starter.TEMPLATES, publish=True)
        user = User.objects.create_user(
            email="asha@example.com", password="x", email_verified_at=timezone.now()
        )
        self.client.force_login(user)
        response = self.client.get(url, {"q": "sql"})
        self.assertEqual(response.data[0]["title"], "SQL for beginners")
        self.assertEqual(response.data[0]["topic_count"], 9)
