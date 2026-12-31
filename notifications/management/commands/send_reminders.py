import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from notifications import services
from planner.services import mark_missed


class Command(BaseCommand):
    help = "Creates the reminders that are due now and sends the emails. Run it every 5 minutes."

    def add_arguments(self, parser):
        parser.add_argument(
            "--every",
            type=int,
            metavar="SECONDS",
            help="Keep running and repeat after this many seconds, instead of using cron.",
        )

    def handle(self, *args, **options):
        while True:
            self.run_once()
            if not options["every"]:
                return
            time.sleep(max(10, options["every"]))
            close_old_connections()

    def run_once(self):
        mark_missed()
        created = services.create_for_everyone()
        sent = services.send_emails()
        services.delete_old()
        self.stdout.write(f"{created} notifications created, {sent} emails sent.")
