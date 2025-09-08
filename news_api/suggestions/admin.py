import json
import logging
from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import render, get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from urllib.parse import urlparse
from import_export.admin import ImportExportModelAdmin

from .models import SourceSuggestion, SuggestedFeed, BlockedDomain
from .forms import SourceFromFeedFormSet
from sources.models import Source
from .tasks import verify_suggestion_task
from .resources import BlockedDomainResource

logger = logging.getLogger(__name__)

@admin.register(BlockedDomain)
class BlockedDomainAdmin(ImportExportModelAdmin):
    resource_class = BlockedDomainResource
    list_display = ('domain', 'reason', 'blocked_by', 'blocked_at')
    search_fields = ('domain',)
    readonly_fields = ('blocked_at',)

class SuggestedFeedInline(admin.TabularInline):
    model = SuggestedFeed
    extra = 0
    readonly_fields = ('url', 'title', 'status', 'language', 'error_message', 'pretty_field_mappings', 'created_at')
    can_delete = False
    
    def has_add_permission(self, request, obj=None): return False

    @admin.display(description='Field Mappings')
    def pretty_field_mappings(self, instance):
        if instance.field_mappings:
            pretty_json = json.dumps(instance.field_mappings, indent=2, ensure_ascii=False)
            return format_html("<pre>{}</pre>", pretty_json)
        return "N/A"

@admin.register(SourceSuggestion)
class SourceSuggestionAdmin(admin.ModelAdmin):
    list_display = ('domain', 'display_status', 'created_at', 'feeds_count', 'valid_feeds_count', 'admin_actions')
    list_filter = ('status', 'created_at')
    search_fields = ('domain', 'user_notes', 'notes')
    inlines = [SuggestedFeedInline]
    actions = ['verify_suggestions', 'reject_and_block_suggestions']
    readonly_fields = ('created_at', 'updated_at', 'processed_by', 'status', 'feeds_summary')
    fieldsets = (
        (None, {'fields': ('domain', 'status', 'rss_url', 'user_notes', 'notes')}),
        ('Informacje o Przetwarzaniu', {
            'fields': ('processed_by', 'created_at', 'updated_at', 'feeds_summary'),
            'classes': ('collapse',)
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('feeds')

    @admin.display(description='Status', ordering='status')
    def display_status(self, obj):
        colors = {'pending': 'gray', 'processing': 'orange', 'processed': 'green', 'not_found': 'purple', 'error': 'red'}
        return format_html(f'<span style="color: {colors.get(obj.status, "black")}; font-weight: bold;">{obj.get_status_display()}</span>')

    @admin.display(description='Znalezione')
    def feeds_count(self, obj): return obj.feeds.count()

    @admin.display(description='Poprawne')
    def valid_feeds_count(self, obj):
        count = obj.feeds.filter(status='valid').count()
        return format_html(f'<span style="color: {"green" if count > 0 else "gray"}; font-weight: bold;">{count}</span>')

    @admin.display(description='Podsumowanie kanałów')
    def feeds_summary(self, obj):
        if not obj.feeds.exists(): return "Jeszcze nie odkryto żadnych kanałów"
        summary = []
        for feed in obj.feeds.all():
            colors = {'valid': 'green', 'invalid': 'red', 'error': 'orange', 'duplicate': 'blue'}
            status_color = colors.get(feed.status, 'gray')
            summary.append(
                f'<div style="margin: 5px 0; padding: 5px; border-left: 3px solid {status_color};">'
                f'<strong>{feed.url}</strong><br>'
                f'Status: <span style="color: {status_color};">{feed.get_status_display()}</span> | Język: <strong>{feed.language or "N/A"}</strong><br>'
                f'Tytuł: {feed.title or "Brak"}'
                f'<br><span style="color: red;">Błąd: {feed.error_message}</span>' if feed.error_message else ''
                f'</div>'
            )
        return mark_safe(''.join(summary))
    
    @admin.display(description='Akcje')
    def admin_actions(self, obj):
        btns = []
        if obj.status in ['pending', 'not_found', 'error']:
            btns.append(f'<a class="button" href="{reverse("admin:verify_suggestion", args=[obj.pk])}">Weryfikuj</a>')
        if obj.status == 'processed' and obj.feeds.filter(status='valid').exists():
            btns.append(f'<a class="button" href="{reverse("admin:create_sources_from_suggestion", args=[obj.pk])}" style="background-color: #28a745;">Utwórz Źródła</a>')
        if obj.status != 'processing':
            btns.append(f'<a class="button" href="{reverse("admin:reject_and_block_suggestion", args=[obj.pk])}" style="background-color: #dc3545;color:white;">Odrzuć i Zablokuj</a>')
        return format_html(' '.join(btns))

    def get_urls(self):
        return [
            path('verify/<int:pk>/', self.admin_site.admin_view(self.verify_suggestion_view), name='verify_suggestion'),
            path('create-sources/<int:pk>/', self.admin_site.admin_view(self.create_sources_view), name='create_sources_from_suggestion'),
            path('reject-and-block/<int:pk>/', self.admin_site.admin_view(self.reject_and_block_view), name='reject_and_block_suggestion'),
            path('bulk-add/', self.admin_site.admin_view(self.bulk_add_view), name='bulk_add_suggestions'),
        ] + super().get_urls()

    # --- Widoki Akcji ---
    
    def verify_suggestion_view(self, request, pk):
        suggestion = get_object_or_404(SourceSuggestion, pk=pk)
        verify_suggestion_task.delay(suggestion.id)
        logger.info(f"Administrator '{request.user.username}' ręcznie uruchomił weryfikację sugestii dla domeny: '{suggestion.domain}' (ID: {pk}).")
        self.message_user(request, f'Weryfikacja dla "{suggestion.domain}" uruchomiona w tle.', messages.INFO)
        return HttpResponseRedirect(reverse('admin:suggestions_sourcesuggestion_changelist'))
    
    def reject_and_block_view(self, request, pk):
        suggestion = get_object_or_404(SourceSuggestion, pk=pk)
        try:
            with transaction.atomic():
                BlockedDomain.objects.get_or_create(domain=suggestion.domain, defaults={'reason': f'Odrzucone przez {request.user.username}', 'blocked_by': request.user})
                domain = suggestion.domain
                suggestion.delete()
                logger.info(f"Administrator '{request.user.username}' odrzucił i zablokował sugestię dla domeny: '{domain}'.")
                self.message_user(request, f'Sugestia dla "{domain}" została odrzucona i zablokowana.', messages.SUCCESS)
        except Exception as e:
            self.message_user(request, f'Wystąpił błąd: {e}', messages.ERROR)
        return HttpResponseRedirect(reverse('admin:suggestions_sourcesuggestion_changelist'))

    def bulk_add_view(self, request):
        if request.method == 'POST':
            domains = request.POST.get('domains', '').splitlines()
            suggestions_to_create = []
            skipped_count = 0
            
            existing = set(SourceSuggestion.objects.values_list('domain', flat=True))
            blocked = set(BlockedDomain.objects.values_list('domain', flat=True))
            source_domains = {urlparse(url).netloc.replace("www.","") for url in Source.objects.values_list('url', flat=True)}

            for domain in filter(None, (d.strip().lower().replace("www.","") for d in domains)):
                if domain not in existing and domain not in blocked and domain not in source_domains:
                    suggestions_to_create.append(SourceSuggestion(domain=domain, processed_by=request.user))
                else:
                    skipped_count += 1
            
            if suggestions_to_create:
                SourceSuggestion.objects.bulk_create(suggestions_to_create)
                self.message_user(request, f'Dodano {len(suggestions_to_create)} nowych sugestii.', messages.SUCCESS)
            if skipped_count > 0:
                 self.message_user(request, f'Pominięto {skipped_count} domen (duplikaty lub zablokowane).', messages.WARNING)
            return HttpResponseRedirect(reverse('admin:suggestions_sourcesuggestion_changelist'))

        return render(request, 'admin/suggestions/bulk_add_form.html', {'title': 'Masowe Dodawanie Sugestii'})

    def create_sources_view(self, request, pk):
        suggestion = get_object_or_404(SourceSuggestion, pk=pk)
        valid_feeds = suggestion.feeds.filter(status='valid')

        if request.method == 'POST':
            formset = SourceFromFeedFormSet(request.POST)
            if formset.is_valid():
                created_count = 0
                try:
                    with transaction.atomic():
                        for form in formset:
                            if form.cleaned_data.get('should_create'):
                                feed_url = valid_feeds.get(id=form.cleaned_data['suggested_feed_id']).url
                                Source.objects.create(
                                    name=form.cleaned_data['name'],
                                    url=f"https://{suggestion.domain}",
                                    domain=suggestion.domain,
                                    source_type=Source.SourceType.RSS,
                                    language=form.cleaned_data['language'],
                                    is_active=True,
                                    config={
                                        'rss_url': feed_url,
                                        'field_mappings': json.loads(form.cleaned_data['field_mappings_str'])
                                    }
                                )
                                created_count += 1
                        
                        logger.info(f"Administrator '{request.user.username}' utworzył {created_count} nowych źródeł z sugestii dla domeny: '{suggestion.domain}'.")
                        suggestion.delete()
                        self.message_user(request, f'Utworzono {created_count} nowych źródeł.', messages.SUCCESS)
                        return HttpResponseRedirect(reverse('admin:sources_source_changelist'))
                except Exception as e:
                    self.message_user(request, f'Wystąpił błąd podczas tworzenia źródeł: {e}', messages.ERROR)
        else:
            initial = [{
                'suggested_feed_id': f.id, 
                'name': f.title or suggestion.domain, 
                'language': f.language or 'un',
                'field_mappings_str': json.dumps(f.field_mappings, indent=2, ensure_ascii=False)
            } for f in valid_feeds]
            formset = SourceFromFeedFormSet(initial=initial)

        for form, feed in zip(formset.forms, valid_feeds):
            form.feed_url = feed.url

        context = {'title': f'Tworzenie Źródeł dla {suggestion.domain}', 'suggestion': suggestion, 'formset': formset}
        return render(request, 'admin/suggestions/create_sources_from_suggestion.html', context)

    # --- Akcje Masowe ---
    @admin.action(description="Weryfikuj zaznaczone sugestie")
    def verify_suggestions(self, request, queryset):
        count = 0
        for suggestion in queryset.filter(status__in=['pending', 'not_found', 'error']):
            verify_suggestion_task.delay(suggestion.id)
            count += 1
        if count > 0:
            self.message_user(request, f'Uruchomiono weryfikację dla {count} sugestii.', messages.INFO)

    @admin.action(description="Odrzuć i zablokuj zaznaczone")
    def reject_and_block_suggestions(self, request, queryset):
        try:
            with transaction.atomic():
                domains = [s.domain for s in queryset]
                BlockedDomain.objects.bulk_create(
                    [BlockedDomain(domain=d, reason='Masowe odrzucenie', blocked_by=request.user) for d in domains],
                    ignore_conflicts=True
                )
                count = queryset.count()
                queryset.delete()
                self.message_user(request, f'Odrzucono i zablokowano {count} sugestii.', messages.SUCCESS)
        except Exception as e:
            self.message_user(request, f'Wystąpił błąd: {e}', messages.ERROR)