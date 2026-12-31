"""Reads the starter syllabi in this folder. One text file for each category.

    # English title | Hindi title | level (b, i or a) | search words
    Topic=हिन्दी; *Important topic=हिन्दी; subject: key key!; subject: ALL; MACRO

A topic with "=" belongs to its own syllabus. "subject: key" reuses a shared topic, so one
lesson can serve several exams. "*" and "!" mean high priority. "@ NAME = ..." defines a macro.
"""

from pathlib import Path

from django.utils.text import slugify

from accounts.models import Level
from syllabus.models import Category, Priority

FOLDER = Path(__file__).parent
LEVELS = {"b": Level.BEGINNER, "i": Level.INTERMEDIATE, "a": Level.ADVANCED}

# file: (category, minutes for a topic, topics build on each other)
FILES = {
    "ai-data": (Category.AI_DATA, 90, True),
    "coding": (Category.CODING, 90, True),
    "college": (Category.COLLEGE, 180, False),
    "skills": (Category.SKILLS, 60, False),
    "languages": (Category.LANGUAGES, 90, False),
    "school": (Category.SCHOOL, 180, False),
    "exams": (Category.GOVERNMENT, 90, False),
}

GROUP_WORDS = {
    Category.AI_DATA: "tech technology it job career trending टेक्नोलॉजी",
    Category.CODING: "coding programming code developer software कोडिंग प्रोग्रामिंग",
    Category.COLLEGE: "college degree university semester कॉलेज",
    Category.SKILLS: "skill career course हुनर",
    Category.LANGUAGES: "language bhasha speaking भाषा",
    Category.SCHOOL: "class school cbse ncert board कक्षा स्कूल",
    Category.GOVERNMENT: "government govt sarkari naukri job competitive सरकारी नौकरी",
    Category.ENTRANCE: "entrance admission pravesh competitive प्रवेश",
}

UNCHECKED = {
    Category.GOVERNMENT: "official notification",
    Category.ENTRANCE: "official notification",
    Category.SCHOOL: "current textbook",
}

LANGUAGE_TOPICS = (
    "*Letters and sounds=अक्षर और ध्वनियाँ; Greetings=अभिवादन; Introducing yourself=अपना परिचय; "
    "Numbers, days and time=अंक, दिन और समय; Family and people=परिवार और लोग; "
    "*Simple sentences=सरल वाक्य; Food and shopping=खाना और ख़रीदारी; "
    "Travel and directions=यात्रा और दिशाएँ; Past and future=भूतकाल और भविष्यकाल; "
    "Reading short texts=छोटे पाठ पढ़ना; *Everyday conversations=रोज़ की बातचीत; "
    "Listening practice=सुनने का अभ्यास"
)


def source_note(category):
    if category in UNCHECKED:
        return (
            "NOT CHECKED. Written by StudyMate from general knowledge. "
            f"Compare it with the {UNCHECKED[category]} before publishing."
        )
    return "Written for StudyMate."


def read_library(subjects, topics):
    """Add the library's subjects and topics to the given dicts and return its templates."""
    templates = []
    for name, (category, minutes, in_order) in FILES.items():
        macros = {}
        header = None
        for line in (FOLDER / f"{name}.txt").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("@@"):
                category = Category(line[2:].strip())
            elif line.startswith("@"):
                macro, body = line[1:].split("=", 1)
                macros[macro.strip()] = body.strip()
            elif line.startswith("#"):
                header = [part.strip() for part in line[1:].split("|")]
                if name != "languages":
                    continue
                line = LANGUAGE_TOPICS
            if not header or not line or line.startswith("@"):
                continue

            title, title_hi, level, keywords = header
            slug = slugify(title)
            subjects[slug] = (title, title_hi)
            topics[slug] = own = []
            items = []
            for part in (part.strip() for part in line.split(";")):
                part = macros.get(part, part)
                if "=" in part:
                    topic, topic_hi = part.split("=")
                    priority = Priority.HIGH if topic.startswith("*") else Priority.MEDIUM
                    topic = topic.lstrip("*").strip()
                    key = slugify(topic)
                    own.append((key, topic, topic_hi.strip(), minutes, LEVELS[level]))
                    items.append((f"{slug}.{key}", priority))
                else:
                    shared, keys = part.split(":")
                    if keys.strip() == "ALL":
                        keys = " ".join(topic[0] for topic in topics[shared])
                    for key in keys.split():
                        priority = Priority.HIGH if key.endswith("!") else Priority.MEDIUM
                        items.append((f"{shared}.{key.rstrip('!')}", priority))
            templates.append(
                {
                    "slug": slug,
                    "subject": slug,
                    "category": category,
                    "title": title,
                    "title_hi": title_hi,
                    "level": LEVELS[level],
                    "keywords": f"{GROUP_WORDS[category]} {keywords}",
                    "source": source_note(category),
                    "needs_check": category in UNCHECKED,
                    "items": items,
                    "in_order": in_order,
                }
            )
            header = None
    return templates
