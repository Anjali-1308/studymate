from django.dispatch import receiver

from goals.signals import topic_completed

from .services import Reason, award, topic_key


@receiver(topic_completed, dispatch_uid="points_for_a_topic")
def points_for_a_topic(user, topic, **kwargs):
    award(user, Reason.TOPIC, topic_key(topic))
