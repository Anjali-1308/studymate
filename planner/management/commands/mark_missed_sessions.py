from django.core.management.base import BaseCommand

from planner.services import mark_missed


class Command(BaseCommand):
    help = "Marks planned sessions as missed when their time has passed. Run it from cron."

    def handle(self, *args, **options):
        self.stdout.write(f"{mark_missed()} sessions marked as missed.")
