from django.db import transaction
from django.db.models import F
from django.utils.text import slugify

from .models import CatalogTopic, Subject, SyllabusRequest, SyllabusTemplate, TemplateTopic
from .selectors import words


def record_missing_syllabus(text):
    """Count a search that found nothing, so administrators know what to add next."""
    text = " ".join(words(text))[:150]
    if not text:
        return
    request, created = SyllabusRequest.objects.get_or_create(text=text)
    if not created:
        SyllabusRequest.objects.filter(pk=request.pk).update(count=F("count") + 1)


@transaction.atomic
def load_starter_library(subjects, topics, templates, *, publish=False):
    """Add missing starter content. Anything already in the database is left alone."""
    subject_rows = {}
    for slug, (title, title_hi) in subjects.items():
        subject_rows[slug], _ = Subject.objects.get_or_create(
            slug=slug, defaults={"title": title, "title_hi": title_hi}
        )

    topic_rows = {}
    for subject_slug, lines in topics.items():
        for key, title, title_hi, minutes, level in lines:
            topic_rows[f"{subject_slug}.{key}"], _ = CatalogTopic.objects.get_or_create(
                subject=subject_rows[subject_slug],
                slug=slugify(key),
                defaults={
                    "title": title,
                    "title_hi": title_hi,
                    "default_minutes": minutes,
                    "level": level,
                },
            )

    added = []
    for data in templates:
        template, created = SyllabusTemplate.objects.get_or_create(
            slug=data["slug"],
            defaults={
                "subject": subject_rows[data["subject"]],
                "title": data["title"],
                "title_hi": data["title_hi"],
                "level": data["level"],
                "keywords": data["keywords"],
                "source": data["source"],
                "is_published": publish,
            },
        )
        if not created:
            continue
        added.append(template)
        previous = None
        for sequence, (name, priority) in enumerate(data["items"], start=1):
            topic = topic_rows[name]
            item = TemplateTopic.objects.create(
                template=template,
                topic=topic,
                sequence=sequence,
                minutes=topic.default_minutes,
                priority=priority,
            )
            if data["in_order"] and previous:
                item.prerequisites.add(previous)
            previous = item
    return added
