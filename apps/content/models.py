from django.db import models

STATUS = [("draft", "черновик"), ("review", "на проверке"), ("published", "опубликовано"), ("archived", "в архиве")]


class ContentBase(models.Model):
    external_key = models.CharField("ключ импорта", max_length=120, unique=True)
    status = models.CharField("статус", max_length=10, choices=STATUS, default="published")
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Subject(models.Model):
    code = models.CharField(max_length=10, unique=True)  # math, en, ru, by, hist, bio
    title = models.CharField(max_length=60)
    color_token = models.CharField(max_length=20, default="math")
    icon = models.CharField(max_length=8, default="🔢")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "предмет"
        verbose_name_plural = "предметы"

    def __str__(self):
        return self.title


class Unit(ContentBase):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="units")
    title = models.CharField(max_length=200)
    grade = models.PositiveSmallIntegerField(default=5)
    quarter = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["subject", "order"]
        verbose_name = "раздел"
        verbose_name_plural = "разделы"

    def __str__(self):
        return f"{self.subject}: {self.title}"


class Topic(ContentBase):
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="topics")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    synonyms = models.JSONField(default=list, blank=True)
    keywords = models.JSONField(default=list, blank=True)
    textbook_refs = models.JSONField(default=list, blank=True)
    badge_code = models.CharField("значок за освоение темы", max_length=40, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["unit__order", "order"]
        verbose_name = "тема"
        verbose_name_plural = "темы"

    def __str__(self):
        return self.title


class Skill(ContentBase):
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="skills")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    rule_card = models.TextField("карточка правила", blank=True)
    dinner_tip = models.TextField("совет за ужином", blank=True)
    worked_example = models.JSONField(
        "разобранный пример", default=dict, blank=True,
        help_text='{"title": "...", "steps": ["шаг 1", "шаг 2", ...], "model": {...}}',
    )
    prerequisites = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="unlocks")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["topic__unit__order", "topic__order", "order"]
        verbose_name = "навык"
        verbose_name_plural = "навыки"

    def __str__(self):
        return self.title

    @property
    def subject(self):
        return self.topic.unit.subject


EXERCISE_TYPES = [
    ("single_choice", "Выбор одного варианта"),
    ("fill_blank_choice", "Пропуск с выбором"),
    ("number_input", "Ввод числа"),
    ("equation", "Уравнение"),
    ("fraction_input", "Ввод дроби"),
    ("text_input", "Ввод слова"),
    ("matching", "Соедини пары"),
    ("drag_order", "Упорядочить"),
    ("categorize", "Разложи по корзинам"),
    ("letter_tiles", "Собери слово"),
    ("fill_letters", "Вставь букву"),
    ("punctuation", "Поставь запятые"),
    ("morphemes", "Разбор по составу"),
    ("dictation", "Диктант"),
    ("step_by_step", "Задача по шагам"),
    ("notebook", "Задание из учебника в тетради"),
    ("audio_text_choice", "Послушай и выбери слово"),
    ("flashcard", "Карточка-знакомство"),
]


class Exercise(ContentBase):
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="exercises")
    type = models.CharField(max_length=30, choices=EXERCISE_TYPES)
    difficulty = models.PositiveSmallIntegerField(default=1, choices=[(1, "лёгкое"), (2, "среднее"), (3, "сложное")])
    payload = models.JSONField(default=dict)
    # Ответ хранится отдельно от payload и никогда не уходит в шаблон до ответа ребёнка (FR-LRN-2)
    answer = models.JSONField(default=dict)
    est_seconds = models.PositiveSmallIntegerField(default=40)
    is_template = models.BooleanField(default=False)
    tags = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["skill", "difficulty", "id"]
        verbose_name = "задание"
        verbose_name_plural = "задания"

    def __str__(self):
        return f"[{self.type}] {self.payload.get('prompt', '')[:60]}"


class VocabularyWord(ContentBase):
    language = models.CharField(max_length=2, default="en")
    word = models.CharField(max_length=80)
    translation_ru = models.CharField(max_length=120)
    transcription = models.CharField(max_length=80, blank=True)
    part_of_speech = models.CharField(max_length=20, blank=True)
    example = models.CharField(max_length=200, blank=True)
    example_translation = models.CharField(max_length=200, blank=True)
    # MVP: картинка-заглушка — эмодзи. В этапе 2 заменяется на SVG-иллюстрации (MediaAsset).
    picture = models.CharField("картинка (эмодзи-заглушка)", max_length=16, blank=True)
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="words")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        unique_together = [("language", "word", "translation_ru")]
        verbose_name = "слово"
        verbose_name_plural = "словарь"

    def __str__(self):
        return f"{self.word} — {self.translation_ru}"


# Academy P0. Keep textbooks out of public media and separate from offline payloads.
class BookEdition(models.Model):
    code = models.SlugField(max_length=100)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    title = models.CharField(max_length=240)
    authors = models.TextField()
    grade = models.PositiveSmallIntegerField()
    language = models.CharField(max_length=12)
    year = models.PositiveSmallIntegerField()
    part = models.PositiveSmallIntegerField()
    sha256 = models.CharField(max_length=64)
    families = models.ManyToManyField("accounts.Family", blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["code", "part"], name="academy_edition_part"),
            models.UniqueConstraint(fields=["sha256", "part"], name="academy_digest_part"),
        ]


class BookPage(models.Model):
    edition = models.ForeignKey(BookEdition, on_delete=models.PROTECT)
    printed = models.PositiveSmallIntegerField()
    pdf_index = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["edition", "printed"], name="academy_print_page"),
            models.UniqueConstraint(fields=["edition", "pdf_index"], name="academy_pdf_page"),
        ]


class SourceExercise(models.Model):
    # A stable address points to the existing catalog, never to a screen or PDF offset.
    address = models.CharField(max_length=180, unique=True)
    page = models.ForeignKey(BookPage, on_delete=models.PROTECT)
    section = models.PositiveSmallIntegerField()
    number = models.PositiveIntegerField()
    letter = models.CharField(max_length=8, blank=True)
    ordinal = models.PositiveSmallIntegerField()
    exercise = models.ForeignKey(Exercise, on_delete=models.PROTECT)
    skill_code = models.CharField(max_length=32)

    class Meta:
        indexes = [models.Index(fields=["number", "letter"], name="academy_number_idx")]


class AcademyAsset(models.Model):
    sha256 = models.CharField(max_length=64, unique=True)
    origin = models.CharField(max_length=250)
    rights = models.CharField(max_length=140)
    version = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    alt = models.TextField(blank=True)
    kind = models.CharField(max_length=32)
    private_key = models.CharField(max_length=200)


class ContentRevision(models.Model):
    class Stage(models.TextChoices):
        DRAFT = "draft"
        EXTRACTED = "extracted"
        SOURCE = "source_verified"
        METHOD = "method_verified"
        READY = "ready"
        LIVE = "published"
        ARCHIVED = "archived"

    position = models.ForeignKey(SourceExercise, on_delete=models.PROTECT, related_name="revisions")
    digest = models.CharField(max_length=64)
    data = models.JSONField()
    asset = models.ForeignKey(AcademyAsset, null=True, blank=True, on_delete=models.PROTECT)
    algorithm = models.CharField(max_length=32, default="fraction-v1")
    stage = models.CharField(max_length=20, choices=Stage, default=Stage.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["position", "digest"], name="academy_revision_once"),
            models.UniqueConstraint(fields=["position"], condition=models.Q(stage="published"),
                                    name="academy_one_live"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Create a revision, or use the editorial transition service.")
        if self.stage != self.Stage.DRAFT:
            raise ValueError("Start as draft.")
        return super().save(*args, **kwargs)


class RevisionReview(models.Model):
    revision = models.ForeignKey(ContentRevision, on_delete=models.PROTECT, related_name="reviews")
    reviewer = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL)
    stage = models.CharField(max_length=20, choices=ContentRevision.Stage)
    evidence = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
