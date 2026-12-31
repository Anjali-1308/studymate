from itertools import pairwise

from django.db import transaction
from django.db.models import F

from .models import CatalogTopic, Subject, SyllabusRequest, SyllabusTemplate, TemplateTopic
from .selectors import words

TEMPLATE_FIELDS = (
    "slug",
    "category",
    "title",
    "title_hi",
    "level",
    "keywords",
    "source",
    "needs_check",
)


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
    needed = {name for data in templates for name, _ in data["items"]}
    slugs = {data["subject"] for data in templates} | {name.split(".")[0] for name in needed}
    Subject.objects.bulk_create(
        [
            Subject(slug=slug, title=subjects[slug][0], title_hi=subjects[slug][1])
            for slug in sorted(slugs - set(Subject.objects.values_list("slug", flat=True)))
        ]
    )
    subject_rows = {subject.slug: subject for subject in Subject.objects.filter(slug__in=slugs)}

    known = _topics_by_name(slugs)
    CatalogTopic.objects.bulk_create(
        [
            CatalogTopic(
                subject=subject_rows[slug],
                slug=key,
                title=title,
                title_hi=title_hi,
                default_minutes=minutes,
                level=level,
            )
            for slug in sorted(slugs)
            for key, title, title_hi, minutes, level in topics.get(slug, [])
            if f"{slug}.{key}" in needed and f"{slug}.{key}" not in known
        ]
    )
    topic_rows = _topics_by_name(slugs)

    existing = {template.slug: template for template in SyllabusTemplate.objects.all()}
    added = []
    for data in templates:
        if template := existing.get(data["slug"]):
            if not template.category:
                # Loaded before categories existed.
                template.category = data["category"]
                template.needs_check = data["needs_check"]
                template.save(update_fields=["category", "needs_check", "updated_at"])
            continue
        fields = {key: data[key] for key in TEMPLATE_FIELDS}
        template = SyllabusTemplate.objects.create(
            subject=subject_rows[data["subject"]], is_published=publish, **fields
        )
        added.append(template)
        TemplateTopic.objects.bulk_create(
            TemplateTopic(
                template=template,
                topic=topic_rows[name],
                sequence=sequence,
                minutes=topic_rows[name].default_minutes,
                priority=priority,
            )
            for sequence, (name, priority) in enumerate(data["items"], start=1)
        )
        if data["in_order"]:
            items = list(template.items.all())
            link = TemplateTopic.prerequisites.through
            link.objects.bulk_create(
                link(from_templatetopic_id=item.pk, to_templatetopic_id=previous.pk)
                for previous, item in pairwise(items)
            )
    return added


def _topics_by_name(subject_slugs):
    topics = CatalogTopic.objects.filter(subject__slug__in=subject_slugs).select_related("subject")
    return {f"{topic.subject.slug}.{topic.slug}": topic for topic in topics}
