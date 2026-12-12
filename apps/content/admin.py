from django.contrib import admin

from .models import AcademyAsset, BookEdition, BookPage, ContentRevision, RevisionReview, SourceExercise
from .models import Exercise, Skill, Subject, Topic, Unit, VocabularyWord


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "order")


class TopicInline(admin.TabularInline):
    model = Topic
    extra = 0
    fields = ("external_key", "title", "order", "status")


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "grade", "quarter", "status")
    list_filter = ("subject", "grade")
    inlines = [TopicInline]


class SkillInline(admin.TabularInline):
    model = Skill
    extra = 0
    fields = ("external_key", "title", "order", "status")


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("title", "unit", "badge_code", "status")
    inlines = [SkillInline]


class ExerciseInline(admin.StackedInline):
    model = Exercise
    extra = 0
    fields = ("external_key", "type", "difficulty", "est_seconds", "payload", "answer", "status")


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("title", "topic", "order", "status")
    search_fields = ("title", "external_key")
    filter_horizontal = ("prerequisites",)
    inlines = [ExerciseInline]


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ("external_key", "type", "skill", "difficulty", "status", "preview")

    @admin.display(description="Предпросмотр")
    def preview(self, obj):
        from django.utils.html import format_html

        return format_html('<a href="/preview/exercise/{}/" target="_blank">👁 открыть</a>', obj.pk)
    list_filter = ("type", "difficulty", "status")
    search_fields = ("external_key", "payload")


@admin.register(VocabularyWord)
class WordAdmin(admin.ModelAdmin):
    list_display = ("word", "translation_ru", "topic", "order", "status")
    list_filter = ("language", "topic")
    search_fields = ("word", "translation_ru")




class AcademyReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ContentRevision)
class RevisionRegistry(AcademyReadOnly):
    list_display = ("id", "address", "stage", "algorithm", "created_at")
    list_filter = ("stage", "position__page__edition__part", "position__section")
    list_select_related = ("position",)
    search_fields = ("position__address", "digest")

    @admin.display(description="Адрес задания")
    def address(self, obj):
        return obj.position.address


admin.site.register([AcademyAsset, BookEdition, BookPage, RevisionReview, SourceExercise], AcademyReadOnly)
