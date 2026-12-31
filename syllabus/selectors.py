import re
import unicodedata
from collections import Counter

from django.db.models import Count, Sum

from accounts.models import Level

from .models import Category, Subject, SyllabusTemplate

SEPARATORS = re.compile(r"[\s,.;:!?/()|\-]+")

# Words that say "I want to learn", not what.
FILLER = frozenset(
    "i want to learn learning study the a an of for in and from how me my please course "
    "syllabus topics exam exams preparation prepare tayari taiyari taiyaari ki ka ke ko hai h "
    "krna karna krni karni seekhna sikhna padhna padhai mujhe main chahta chahti hu hoon "
    "सीखना पढ़ना पढ़ाई मुझे मैं है हूँ की का के को करना करनी तैयारी परीक्षा चाहता चाहती और".split()
)


# Level words refine a match, but "guitar basics" must not find "Python basics".
LEVEL_WORDS = frozenset(
    "basic basics beginner beginners intermediate advanced next steps शुरुआती लोगों लिए अगला कदम "
    "एडवांस बुनियादी जानकारी".split()
)


def words(text):
    # Hindi letters with a dot can be typed in two ways. NFKC makes them equal.
    text = unicodedata.normalize("NFKC", text).casefold()
    return [word for word in SEPARATORS.split(text) if word]


def published_templates(category=""):
    """Reviewed syllabi that have topics, with their size."""
    templates = (
        SyllabusTemplate.objects.filter(is_published=True)
        .select_related("subject")
        .annotate(topic_count=Count("items"), total_minutes=Sum("items__minutes"))
        .filter(topic_count__gt=0)
    )
    return templates.filter(category=category) if category in Category.values else templates


def category_counts():
    """(value, label, number of published syllabi) for each category that has any."""
    counts = Counter(published_templates().values_list("category", flat=True))
    return [(value, label, counts[value]) for value, label in Category.choices if counts[value]]


def published_template(template_id):
    """The template, or None when the id is wrong or the syllabus is not published."""
    try:
        return published_templates().filter(pk=int(template_id)).first()
    except (TypeError, ValueError):
        return None


def search_templates(text, category=""):
    """Best matches first. Without a meaningful word, every published syllabus."""
    wanted = [word for word in words(text) if word not in FILLER]
    templates = list(published_templates(category))
    topics = [word for word in wanted if word not in LEVEL_WORDS]
    if not topics:
        return templates
    scored = []
    for template in templates:
        subject = template.subject
        known = set(
            words(
                f"{template.title} {template.title_hi} {template.keywords} "
                f"{subject.title} {subject.title_hi}"
            )
        )
        title = set(words(f"{template.title} {template.title_hi}"))
        score = 0
        for word in topics:
            if word in title:
                score += 4
            elif word in known:
                score += 3
            elif len(word) >= 3 and any(other.startswith(word) for other in known - LEVEL_WORDS):
                score += 1
        if score:
            score += sum(word in known for word in wanted if word in LEVEL_WORDS)
            scored.append((score, template))
    # Drop weak matches: "class 12 physics" should not list all of class 12.
    best = max((score for score, _ in scored), default=0)
    scored = [pair for pair in scored if pair[0] > 0.7 * best]
    # The easier syllabus first when two match equally well.
    scored.sort(key=lambda pair: (-pair[0], Level.values.index(pair[1].level)))
    return [template for _, template in scored]


def subject_named(name):
    """The shared subject for a name typed by a learner, if there is one."""
    name = name.strip().casefold()
    for subject in Subject.objects.all():
        if name in (subject.title.casefold(), subject.title_hi.casefold()):
            return subject
    return None
