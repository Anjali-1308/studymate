import urllib.error

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from tutor import ai
from tutor.exceptions import TutorError


class Command(BaseCommand):
    help = "Asks the AI one small question, to see whether the key works."

    def handle(self, *args, **options):
        if not ai.is_connected():
            raise CommandError("GEMINI_API_KEY is missing in the .env file.")
        try:
            _, model = ai.ask('Answer with this JSON object: {"works": true}', lambda data: data)
        except TutorError as error:
            self.stdout.write(f"Models in the settings: {', '.join(settings.GEMINI_MODELS)}")
            try:
                flash = [name for name in ai.available_models() if "flash" in name]
                self.stdout.write(f"Models of this key: {', '.join(flash)}")
            except (urllib.error.URLError, TimeoutError, ValueError):
                self.stdout.write("The list of models could not be read either.")
            raise CommandError(f"{type(error).__name__}: {error}") from error
        self.stdout.write(self.style.SUCCESS(f"The AI works. Model: {model}"))
