from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_userprofile_studyavailability")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="adult_confirmed_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="18 or older confirmed at"
            ),
        ),
    ]
