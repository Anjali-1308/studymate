from syllabus import starter
from syllabus.services import load_starter_library


def load_small_library():
    """The first 14 syllabi, published. Quick, and enough for most tests."""
    return load_starter_library(
        starter.SUBJECTS, starter.TOPICS, starter.TEMPLATES[:14], publish=True
    )


def load_full_library():
    return load_starter_library(starter.SUBJECTS, starter.TOPICS, starter.TEMPLATES, publish=True)
