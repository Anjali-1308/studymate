import gettext
import re

from django.test import SimpleTestCase, TestCase

from .translatable import ROOT, find_messages

PLACEHOLDER = re.compile(r"%\(\w+\)[sd]")


class HindiCatalogTests(SimpleTestCase):
    def test_every_text_has_a_hindi_translation(self):
        """After adding a text: edit locale/hi/LC_MESSAGES/django.po, then compilemessages."""
        path = ROOT / "locale" / "hi" / "LC_MESSAGES" / "django.mo"
        with path.open("rb") as file:
            catalog = gettext.GNUTranslations(file)
        for message, files in find_messages().items():
            with self.subTest(message=message, files=sorted(files)):
                translated = catalog.gettext(message)
                self.assertNotEqual(translated, message)
                self.assertCountEqual(PLACEHOLDER.findall(translated), PLACEHOLDER.findall(message))


class VisitorLanguageTests(TestCase):
    def test_browser_language_is_used_first(self):
        response = self.client.get("/", headers={"accept-language": "hi-IN,hi;q=0.9"})
        self.assertContains(response, '<html lang="hi">')
        self.assertContains(response, "खाता बनाएँ")

    def test_visitor_can_switch_and_the_choice_is_remembered(self):
        response = self.client.post(
            "/accounts/language/", {"language": "hi", "next": "/accounts/login/"}
        )
        self.assertRedirects(response, "/accounts/login/")
        self.assertContains(self.client.get("/accounts/login/"), "लॉग इन करें")

        self.client.post("/accounts/language/", {"language": "en", "next": "/"})
        self.assertContains(self.client.get("/"), '<html lang="en">')

    def test_switching_never_leaves_the_site(self):
        response = self.client.post(
            "/accounts/language/", {"language": "hi", "next": "https://evil.example/"}
        )
        self.assertNotIn("evil", response["Location"])

    def test_errors_are_in_hindi(self):
        self.client.post("/accounts/language/", {"language": "hi"})
        response = self.client.post(
            "/accounts/login/", {"username": "nobody@example.com", "password": "x"}
        )
        self.assertContains(response, "ईमेल या पासवर्ड गलत है।")
