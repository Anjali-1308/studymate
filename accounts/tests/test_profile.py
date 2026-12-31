import datetime
from io import BytesIO

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from accounts import profile_services, services
from accounts.exceptions import InvalidPicture, NoStudyDay
from accounts.models import User, Weekday

from .base import PASSWORD, AccountTestMixin


def picture_file(image_format="PNG", size=(800, 600), mode="RGBA", **options):
    output = BytesIO()
    Image.new(mode, size).save(output, image_format, **options)
    return SimpleUploadedFile("my holiday.png", output.getvalue())


def profile_data(**changes):
    data = {
        "first_name": "Asha",
        "last_name": "Rao",
        "language": "en",
        "timezone": "Asia/Kolkata",
        "level": "advanced",
        "daily_minutes": "90",
        "reminder_time": "07:30",
    }
    for day in Weekday.values:
        data[f"start_{day}"] = "18:00"
    data["active_0"] = "on"
    return {**data, **changes}


class ProfileServiceTests(AccountTestMixin, TestCase):
    def test_defaults(self):
        user = self.make_user()
        profile = profile_services.get_profile(user)
        self.assertEqual((profile.language, profile.timezone), ("en", "Asia/Kolkata"))
        slots = profile_services.get_availability(user)
        self.assertEqual([slot.weekday for slot in slots], Weekday.values)
        self.assertTrue(all(slot.is_active for slot in slots))
        self.assertEqual({slot.start_time for slot in slots}, {datetime.time(18, 0)})

    def test_registration_keeps_the_page_language(self):
        self.client.post(
            "/accounts/register/",
            {
                "first_name": "Asha",
                "email": "asha@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
            headers={"accept-language": "hi"},
        )
        self.assertEqual(User.objects.get().profile.language, "hi")
        self.assertIn("सत्यापित", mail.outbox[0].subject)
        self.assertIn("नमस्ते, Asha", mail.outbox[0].body)

    def test_emails_use_the_owners_language_not_the_requesters(self):
        user = self.make_user()
        profile_services.set_language(user, "hi")
        services.request_password_reset(email=user.email)
        self.assertIn("पासवर्ड", mail.outbox[0].subject)

    def test_at_least_one_study_day_is_needed(self):
        user = self.make_user()
        none = {day: (False, datetime.time(18, 0)) for day in Weekday.values}
        with self.assertRaises(NoStudyDay):
            profile_services.update_profile(user, data={"daily_minutes": 90}, study_days=none)
        user = User.objects.get(pk=user.pk)
        self.assertEqual(user.profile.daily_minutes, 60)
        self.assertEqual(user.availability.filter(is_active=True).count(), 7)


class ProfileViewTests(AccountTestMixin, TestCase):
    url = "/accounts/profile/"

    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.client.force_login(self.user)

    def test_profile_pages_need_a_login(self):
        for name in ("profile", "picture"):
            response = Client().get(reverse(f"accounts:{name}"))
            self.assertEqual(response.status_code, 302)
            self.assertIn("/accounts/login/", response["Location"])

    def test_page_shows_and_saves_the_profile(self):
        self.assertContains(self.client.get(self.url), "Study days")
        self.assertRedirects(self.client.post(self.url, profile_data()), self.url)
        user = User.objects.get(pk=self.user.pk)
        self.assertEqual((user.first_name, user.last_name), ("Asha", "Rao"))
        self.assertEqual(user.profile.level, "advanced")
        self.assertEqual(user.profile.daily_minutes, 90)
        self.assertEqual(user.profile.reminder_time, datetime.time(7, 30))
        active = user.availability.filter(is_active=True)
        self.assertEqual([slot.weekday for slot in active], [Weekday.MONDAY])

    def test_invalid_values_are_refused(self):
        cases = {
            "timezone": "Mars/Base",
            "language": "xx",
            "daily_minutes": "1441",
            "first_name": "",
        }
        for field, value in cases.items():
            with self.subTest(field=field):
                response = self.client.post(self.url, profile_data(**{field: value}))
                self.assertIn(field, response.context["form"].errors)

    def test_no_study_day_shows_an_error(self):
        data = profile_data()
        del data["active_0"]
        response = self.client.post(self.url, data)
        self.assertContains(response, "Choose at least one study day.")

    def test_saving_changes_only_the_logged_in_user(self):
        other = self.make_user("other@example.com")
        profile_services.get_availability(other)
        self.client.post(self.url, profile_data(user=other.pk, id=other.pk))
        other = User.objects.get(pk=other.pk)
        self.assertEqual(profile_services.get_profile(other).daily_minutes, 60)
        self.assertEqual(other.availability.filter(is_active=True).count(), 7)

    def test_chosen_language_applies_everywhere_and_after_logout(self):
        response = self.client.post(self.url, profile_data(language="hi"), follow=True)
        self.assertContains(response, "आपकी प्रोफ़ाइल सेव हो गई है।")
        self.client.post("/accounts/logout/")
        self.assertContains(self.client.get("/accounts/login/"), '<html lang="hi">')

    def test_language_button_updates_the_profile(self):
        self.client.post("/accounts/language/", {"language": "hi", "next": self.url})
        self.assertContains(self.client.get(self.url), '<html lang="hi">')
        self.client.post("/accounts/language/", {"language": "xx", "next": self.url})
        self.assertEqual(User.objects.get(pk=self.user.pk).profile.language, "hi")
        self.client.post("/accounts/language/", {"language": "en", "next": self.url})
        self.assertContains(self.client.get(self.url), '<html lang="en">')


class PictureTests(AccountTestMixin, TestCase):
    url = "/accounts/profile/picture/"

    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.client.force_login(self.user)

    def test_picture_is_resized_cleaned_and_renamed(self):
        exif = Image.Exif()
        exif[0x010F] = "Secret camera"
        upload = picture_file("JPEG", (1600, 800), "RGB", exif=exif)
        self.client.post(self.url, {"picture": upload})
        response = self.client.get(self.url)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        content = b"".join(response.streaming_content)
        self.assertNotIn(b"Secret camera", content)
        with Image.open(BytesIO(content)) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (512, 256)))
        name = User.objects.get(pk=self.user.pk).profile.picture.name
        self.assertNotIn("holiday", name)

    def test_other_users_never_see_the_picture(self):
        self.client.post(self.url, {"picture": picture_file()})
        other = Client()
        other.force_login(self.make_user("other@example.com"))
        self.assertEqual(other.get(self.url).status_code, 404)

    def test_new_picture_replaces_the_old_file_and_delete_removes_it(self):
        profile_services.set_picture(self.user, picture_file())
        picture = self.user.profile.picture
        storage, first = picture.storage, picture.name
        profile_services.set_picture(self.user, picture_file())
        second = self.user.profile.picture.name
        self.assertFalse(storage.exists(first))
        self.assertTrue(storage.exists(second))
        profile_services.delete_picture(self.user)
        self.assertFalse(storage.exists(second))
        self.assertFalse(User.objects.get(pk=self.user.pk).profile.picture)

    def test_unsafe_files_are_refused(self):
        uploads = {
            "html": SimpleUploadedFile("photo.jpg", b"<script>alert(1)</script>"),
            "gif": picture_file("GIF", mode="P"),
            "too large": SimpleUploadedFile("big.jpg", b"0" * (2 * 1024 * 1024 + 1)),
        }
        for name, upload in uploads.items():
            with self.subTest(name=name), self.assertRaises(InvalidPicture):
                profile_services.set_picture(self.user, upload)

    def test_page_reports_a_bad_or_missing_file(self):
        bad = SimpleUploadedFile("photo.jpg", b"not a picture")
        response = self.client.post(self.url, {"picture": bad}, follow=True)
        self.assertContains(response, "Upload a JPEG, PNG or WebP picture")
        self.assertRedirects(self.client.post(self.url), "/accounts/profile/")


class ProfileApiTests(AccountTestMixin, APITestCase):
    url = "/api/v1/auth/profile/"

    def test_login_is_needed(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_read_and_partly_update(self):
        user = self.make_user()
        self.client.force_login(user)
        self.assertEqual(len(self.client.get(self.url).data["study_days"]), 7)

        day = {"weekday": 6, "is_active": False, "start_time": "09:00"}
        response = self.client.patch(self.url, {"daily_minutes": 45, "study_days": [day]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["daily_minutes"], 45)
        self.assertEqual(response.data["first_name"], "Asha")
        self.assertFalse(response.data["study_days"][6]["is_active"])
        self.assertTrue(response.data["study_days"][0]["is_active"])

    def test_invalid_input(self):
        self.client.force_login(self.make_user())
        all_off = [{"weekday": day, "is_active": False, "start_time": "09:00"} for day in range(7)]
        for data in (
            {"timezone": "Mars/Base"},
            {"daily_minutes": 5},
            {"study_days": [{"weekday": 9, "is_active": True, "start_time": "09:00"}]},
            {"study_days": [{"weekday": 1}]},
            {"study_days": all_off},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.client.patch(self.url, data).status_code, 400)
