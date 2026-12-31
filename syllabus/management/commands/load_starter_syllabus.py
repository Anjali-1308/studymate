from django.core.management.base import BaseCommand

from syllabus import starter
from syllabus.services import load_starter_library


class Command(BaseCommand):
    help = "Adds the starter syllabi that are missing. Existing ones are not changed."

    def add_arguments(self, parser):
        parser.add_argument(
            "--publish",
            action="store_true",
            help="Publish the new syllabi at once, without a review. For local development.",
        )

    def handle(self, *args, **options):
        added = load_starter_library(
            starter.SUBJECTS, starter.TOPICS, starter.TEMPLATES, publish=options["publish"]
        )
        for template in added:
            self.stdout.write(f"Added: {template.title}")
        self.stdout.write(self.style.SUCCESS(f"{len(added)} syllabi added."))
        if added and not options["publish"]:
            self.stdout.write("Review and publish them in the admin site under Syllabus templates.")
