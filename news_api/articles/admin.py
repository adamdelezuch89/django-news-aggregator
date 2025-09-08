from django.contrib import admin
from .models import Article


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('original_title', 'source', 'original_publication_date')
    list_filter = ('source', 'original_publication_date')
    search_fields = ('original_title', 'original_url')
    readonly_fields = (
        'source', 'original_url', 'original_publication_date', 'original_title',
        'author', 'image_url', 'original_description', 'content_snippet'
    )
    ordering = ('-original_publication_date',)
