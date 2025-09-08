from django.db import models
from sources.models import Source


class Article(models.Model):
    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name='articles')
    original_url = models.URLField(max_length=2048, unique=True)
    original_publication_date = models.DateTimeField()
    original_title = models.CharField(max_length=255)
    author = models.CharField(max_length=255, null=True, blank=True)
    image_url = models.URLField(max_length=2048, null=True, blank=True)
    original_description = models.TextField(null=True, blank=True)
    content_snippet = models.TextField(null=True, blank=True)

    def __str__(self):
        return self.original_title

    class Meta:
        ordering = ['-original_publication_date']
