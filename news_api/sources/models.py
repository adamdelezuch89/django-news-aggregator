from django.db import models


class Source(models.Model):
    class SourceType(models.TextChoices):
        RSS = 'RSS', 'RSS'
        NEWS_API = 'NEWS_API', 'News API'

    name = models.CharField(max_length=255)
    url = models.URLField(max_length=2048)
    icon_url = models.URLField(max_length=2048, null=True, blank=True)
    source_type = models.CharField(max_length=50, choices=SourceType.choices)
    config = models.JSONField()
    language = models.CharField(max_length=10)
    is_active = models.BooleanField(default=False, help_text="Określa, czy źródło jest aktywnie sprawdzane.")
    last_checked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name