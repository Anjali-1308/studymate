from django.core.management.base import BaseCommand

from learning_studio.library import read_library
from learning_studio.services import load_lessons


class Command(BaseCommand):
    help = "Adds the starter lessons that are missing. Run load_starter_syllabus first."

    def add_arguments(self, parser):
        parser.add_argument(
            "--publish",
            action="store_true",
            help="Publish the new lessons at once, without a review. For local development.",
        )

    def handle(self, *args, **options):
        added, unknown = load_lessons(read_library(), publish=options["publish"])
        self.stdout.write(self.style.SUCCESS(f"{added} lessons added."))
        if unknown:
            self.stdout.write(
                "Topics not found, run load_starter_syllabus first: " + ", ".join(unknown)
            )
        elif added and not options["publish"]:
            self.stdout.write("Review and publish them in the admin site under Topic contents.")
