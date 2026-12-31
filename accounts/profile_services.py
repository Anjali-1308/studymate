"""Profile, study days and picture. Every function works only on the user it is given."""

from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from .exceptions import InvalidPicture, NoStudyDay
from .models import Language, StudyAvailability, UserProfile, Weekday

MAX_PICTURE_BYTES = 2 * 1024 * 1024
MAX_PICTURE_PIXELS = 25_000_000
PICTURE_SIZE = (512, 512)
USER_FIELDS = ("first_name", "last_name")
PROFILE_FIELDS = ("language", "timezone", "level", "daily_minutes", "reminder_time")


def create_profile(user, *, language=None):
    if language not in Language.values:
        language = Language.ENGLISH.value
    profile, _ = UserProfile.objects.get_or_create(user=user, defaults={"language": language})
    return profile


def get_profile(user):
    """The user's profile, created on first use for accounts made in the admin or shell."""
    try:
        return user.profile
    except UserProfile.DoesNotExist:
        return create_profile(user)


def get_availability(user):
    """Seven rows, Monday first."""
    slots = list(user.availability.all())
    if len(slots) < len(Weekday):
        StudyAvailability.objects.bulk_create(
            [StudyAvailability(user=user, weekday=day) for day in Weekday.values],
            ignore_conflicts=True,
        )
        slots = list(user.availability.all())
    return slots


def update_profile(user, *, data, study_days=None):
    """Save the given fields. study_days maps a weekday to (is_active, start_time)."""
    profile = get_profile(user)
    get_availability(user)
    with transaction.atomic():
        # Study days come first: if they are refused, the profile object stays unchanged.
        for weekday, (is_active, start_time) in (study_days or {}).items():
            slot = user.availability.select_for_update().get(weekday=weekday)
            slot.is_active = is_active
            slot.start_time = start_time
            slot.save()
        if not user.availability.filter(is_active=True).exists():
            raise NoStudyDay

        for field in PROFILE_FIELDS:
            if field in data:
                setattr(profile, field, data[field])
        profile.save()

        names = [field for field in USER_FIELDS if field in data]
        for field in names:
            setattr(user, field, data[field])
        user.save(update_fields=[*names, "updated_at"])
    return profile


def set_language(user, language):
    profile = get_profile(user)
    profile.language = language
    profile.save(update_fields=["language", "updated_at"])


def set_picture(user, upload):
    profile = get_profile(user)
    picture = _clean_picture(upload)
    old_name = profile.picture.name
    profile.picture.save("picture.jpg", ContentFile(picture))
    if old_name:
        profile.picture.storage.delete(old_name)


def delete_picture(user):
    profile = get_profile(user)
    if profile.picture:
        profile.picture.delete()


def _clean_picture(upload):
    """Redraw the picture as a small JPEG, which drops metadata such as the GPS location."""
    if upload.size > MAX_PICTURE_BYTES:
        raise InvalidPicture
    try:
        upload.seek(0)
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > MAX_PICTURE_PIXELS:
                raise InvalidPicture
            layer = ImageOps.exif_transpose(image).convert("RGBA")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise InvalidPicture from error
    layer.thumbnail(PICTURE_SIZE)
    canvas = Image.new("RGB", layer.size, "white")
    canvas.paste(layer, mask=layer.getchannel("A"))
    output = BytesIO()
    canvas.save(output, "JPEG", quality=85)
    return output.getvalue()
