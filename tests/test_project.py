from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.test import TestCase

from config.checks import check_mysql_timezone_tables


class ProjectSetupTests(TestCase):
    def test_database_is_mysql_with_timezone_tables(self):
        self.assertEqual(connection.vendor, "mysql")
        self.assertEqual(check_mysql_timezone_tables(databases=["default"]), [])

    def test_datetimes_are_timezone_aware(self):
        self.assertTrue(settings.USE_TZ)
        self.assertEqual(settings.TIME_ZONE, "UTC")

    def test_migrations_match_the_models(self):
        call_command("makemigrations", check=True, dry_run=True, stdout=StringIO())
