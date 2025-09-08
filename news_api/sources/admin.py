from django.contrib import admin
from .models import Source


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'source_type', 'language', 'is_active', 'last_checked_at')
    list_filter = ('source_type', 'is_active', 'language')
    search_fields = ('name', 'url')
    ordering = ('name',)