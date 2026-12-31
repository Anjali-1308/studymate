from django.core.checks import Tags, Warning, register
from django.db import connections


@register(Tags.database)
def check_mysql_timezone_tables(app_configs=None, databases=None, **kwargs):
    """Date grouping by timezone silently breaks when these tables are empty."""
    warnings = []
    for alias in databases or []:
        connection = connections[alias]
        if connection.vendor != "mysql":
            continue
        with connection.cursor() as cursor:
            cursor.execute("SELECT CONVERT_TZ('2000-01-01 00:00:00', 'UTC', 'Asia/Kolkata')")
            converted = cursor.fetchone()[0]
        if converted is None:
            warnings.append(
                Warning(
                    f"MySQL timezone tables are not loaded for database '{alias}'.",
                    hint="See 'MySQL timezone tables' in README.md.",
                    id="studymate.W001",
                )
            )
    return warnings
