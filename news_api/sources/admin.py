import logging
from django.contrib import admin, messages
from django.urls import path, reverse
from django.http import HttpResponseRedirect
from django.utils.html import format_html
from import_export.admin import ImportExportModelAdmin
from .models import Source
from .resources import SourceResource
from .tasks import fetch_articles_from_source, check_all_active_sources

logger = logging.getLogger(__name__)

@admin.register(Source)
class SourceAdmin(ImportExportModelAdmin):
    resource_class = SourceResource
    list_display = ('name', 'source_type', 'language', 'is_active', 'last_checked_at', 'admin_actions')
    list_filter = ('source_type', 'is_active', 'language')
    search_fields = ('name', 'url')
    ordering = ('name',)
    change_list_template = "admin/sources/source/change_list.html"
    actions = ['activate_selected', 'deactivate_selected']

    def get_urls(self):
        """Dodaje niestandardowe URL-e do panelu admina."""
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:source_id>/check/',
                self.admin_site.admin_view(self.check_source_view),
                name='source-check'
            ),
            path(
                'check-all/',
                self.admin_site.admin_view(self.check_all_sources_view),
                name='source-check-all'
            ),
        ]
        return custom_urls + urls

    def check_source_view(self, request, source_id):
        """Uruchamia zadanie Celery dla pojedynczego źródła."""
        try:
            source = Source.objects.get(id=source_id)
            task = fetch_articles_from_source.delay(source_id)
            logger.info(f"Administrator '{request.user.username}' ręcznie uruchomił sprawdzanie źródła: '{source.name}' (ID: {source_id}). Task ID: {task.id}")
            self.message_user(
                request,
                f'Rozpoczęto sprawdzanie źródła "{source.name}". Task ID: {task.id}',
                messages.SUCCESS
            )
        except Source.DoesNotExist:
            self.message_user(request, f'Źródło o ID {source_id} nie istnieje.', messages.ERROR)
        except Exception as e:
            self.message_user(request, f'Wystąpił błąd podczas uruchamiania zadania: {e}', messages.ERROR)
        
        return HttpResponseRedirect(reverse('admin:sources_source_changelist'))

    def check_all_sources_view(self, request):
        """Uruchamia globalne zadanie sprawdzania wszystkich aktywnych źródeł."""
        try:
            active_count = Source.objects.filter(is_active=True).count()
            if active_count == 0:
                self.message_user(request, 'Brak aktywnych źródeł do sprawdzenia.', messages.WARNING)
                return HttpResponseRedirect(reverse('admin:sources_source_changelist'))
            
            task = check_all_active_sources.delay()
            logger.info(f"Administrator '{request.user.username}' ręcznie uruchomił sprawdzanie wszystkich {active_count} aktywnych źródeł. Task ID: {task.id}")
            self.message_user(
                request,
                f'Rozpoczęto sprawdzanie {active_count} aktywnych źródeł. Task ID: {task.id}',
                messages.SUCCESS
            )
        except Exception as e:
            self.message_user(request, f'Wystąpił błąd podczas uruchamiania zadania globalnego: {e}', messages.ERROR)

        return HttpResponseRedirect(reverse('admin:sources_source_changelist'))

    @admin.display(description='Akcje')
    def admin_actions(self, obj):
        """Generuje przycisk "Sprawdź" dla każdego obiektu na liście."""
        if obj.pk:
            url = reverse('admin:source-check', args=[obj.pk])
            return format_html(
                '<a class="button" href="{}" style="background: #417690; color: white; padding: 5px 10px; '
                'border-radius: 4px; font-size: 12px;">Sprawdź</a>',
                url
            )
        return "—"

    @admin.action(description='Aktywuj zaznaczone źródła')
    def activate_selected(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'Pomyślnie aktywowano {updated} źródeł.', messages.SUCCESS)

    @admin.action(description='Dezaktywuj zaznaczone źródła')
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'Pomyślnie dezaktywowano {updated} źródeł.', messages.WARNING)