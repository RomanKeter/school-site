from django.db import models


class Term(models.Model):
    """Термин для «ссылок терминов» (ТЗ): нажал на слово в объяснении — попал в его объяснение."""

    slug = models.SlugField(max_length=60, unique=True)
    title = models.CharField("термин", max_length=80)
    subject_code = models.CharField(max_length=10, default="math")
    forms = models.JSONField("формы слова в тексте", default=list, blank=True)
    short = models.TextField("коротко")
    detail = models.TextField("подробнее", blank=True)
    examples = models.JSONField(default=list, blank=True)
    picture = models.TextField("картинка (встроенный SVG)", blank=True)
    emoji = models.CharField(max_length=8, blank=True)
    related = models.JSONField("связанные термины (slug)", default=list, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["title"]
        verbose_name = "термин"
        verbose_name_plural = "термины"

    def __str__(self):
        return self.title
