from django.contrib import admin, messages
from django.db.models import Count
from django.utils.translation import gettext as _

from .models import CatalogTopic, Subject, SyllabusRequest, SyllabusTemplate, TemplateTopic


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("title", "title_hi")
    search_fields = ("title", "title_hi")
    prepopulated_fields = {"slug": ["title"]}


@admin.register(CatalogTopic)
class CatalogTopicAdmin(admin.ModelAdmin):
    list_display = ("title", "title_hi", "subject", "level", "default_minutes")
    list_filter = ("subject", "level")
    search_fields = ("title", "title_hi")
    prepopulated_fields = {"slug": ["title"]}


class TemplateTopicInline(admin.TabularInline):
    model = TemplateTopic
    fk_name = "template"
    extra = 1
    autocomplete_fields = ("topic",)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("topic")

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        # A prerequisite must come from the same syllabus.
        template_id = request.resolver_match.kwargs.get("object_id")
        kwargs["queryset"] = TemplateTopic.objects.filter(template_id=template_id).select_related(
            "topic"
        )
        return super().formfield_for_manytomany(db_field, request, **kwargs)


@admin.register(SyllabusTemplate)
class SyllabusTemplateAdmin(admin.ModelAdmin):
    list_display = ("title", "title_hi", "subject", "level", "is_published", "updated_at")
    list_filter = ("is_published", "subject", "level")
    search_fields = ("title", "title_hi", "keywords")
    prepopulated_fields = {"slug": ["title"]}
    inlines = [TemplateTopicInline]
    actions = ["publish", "unpublish"]

    @admin.action(description="Publish selected syllabi", permissions=["change"])
    def publish(self, request, queryset):
        ready = queryset.annotate(size=Count("items")).filter(size__gt=0).values_list("pk")
        ids = [pk for (pk,) in ready]
        SyllabusTemplate.objects.filter(pk__in=ids).update(is_published=True)
        self.message_user(request, _("Published: %(count)d") % {"count": len(ids)})
        if skipped := queryset.count() - len(ids):
            self.message_user(
                request,
                _("Skipped because they have no topics: %(count)d") % {"count": skipped},
                messages.WARNING,
            )

    @admin.action(description="Unpublish selected syllabi", permissions=["change"])
    def unpublish(self, request, queryset):
        count = queryset.update(is_published=False)
        self.message_user(request, _("Unpublished: %(count)d") % {"count": count})


@admin.register(SyllabusRequest)
class SyllabusRequestAdmin(admin.ModelAdmin):
    list_display = ("text", "count", "updated_at")
    search_fields = ("text",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
