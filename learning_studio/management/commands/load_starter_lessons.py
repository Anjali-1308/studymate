from django.core.management.base import BaseCommand

from learning_studio.library import read_library
from learning_studio.library.practice import read_practice
from learning_studio.services import load_lessons, load_practice


class Command(BaseCommand):
    help = "Adds missing starter lessons and practice. Run load_starter_syllabus first."

    def add_arguments(self, parser):
        parser.add_argument(
            "--publish",
            action="store_true",
            help="Publish the new content at once, without a review. For local development.",
        )

    def handle(self, *args, **options):
        added, unknown = load_lessons(read_library(), publish=options["publish"])
        questions, cards = load_practice(read_practice(), publish=options["publish"])
        self.stdout.write(
            self.style.SUCCESS(
                f"{added} lessons added, {questions} quiz questions and {cards} flashcards."
            )
        )
        if unknown:
            self.stdout.write(
                "Topics not found, run load_starter_syllabus first: " + ", ".join(unknown)
            )
        elif (added or questions or cards) and not options["publish"]:
            self.stdout.write("Review and publish them in the admin site under Learning_Studio.")
