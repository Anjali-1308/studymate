"""Lets other apps react without goals knowing about them."""

from django.dispatch import Signal

# Sent inside the transaction, with user and topic.
topic_completed = Signal()
