from django.db import migrations
from django.db.models import Q


def hide(apps, schema_editor):
    """StudyMate is for adults. Nothing is deleted, so goals that use a list keep working."""
    templates = apps.get_model("syllabus", "SyllabusTemplate").objects
    templates.filter(Q(category="school") | Q(slug="navodaya-class-6-entrance-jnvst")).update(
        is_published=False
    )


class Migration(migrations.Migration):
    dependencies = [("syllabus", "0002_category_and_check")]

    operations = [migrations.RunPython(hide, migrations.RunPython.noop)]
