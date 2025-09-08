import logging
from datetime import timedelta
from typing import Optional
from django.utils import timezone
from django.conf import settings
from celery import shared_task
import feedparser
from dateutil.parser import parse as date_parse
from requests.exceptions import RequestException

from .models import Source
from articles.models import Article
from utils.http import safe_rss_fetch, SSRFValidationException, ContentTooLargeException

logger = logging.getLogger(__name__)

def _parse_date(entry, mappings):
    """
    Próbuje sparsować datę z różnych potencjalnych pól w kolejności.
    """
    date_field = mappings.get('publication_date')
    if not date_field:
        return timezone.now()

    date_str = entry.get(date_field)
    if not date_str:
        return timezone.now()

    try:
        parsed_date = date_parse(date_str)
        if parsed_date.tzinfo is None:
            return timezone.make_aware(parsed_date, timezone.utc)
        return parsed_date
    except (ValueError, TypeError):
        logger.warning(f"Could not parse date '{date_str}'. Falling back to now.")
        return timezone.now()

def _create_snippet(text: Optional[str], length: int = 250) -> Optional[str]:
    """
    Tworzy krótki fragment tekstu, unikając przecinania słów.
    """
    if not text:
        return None
    if len(text) <= length:
        return text
    # Znajdź ostatnią spację w obrębie limitu, aby uniknąć cięcia słów
    last_space = text.rfind(' ', 0, length)
    if last_space == -1:  # Brak spacji, tnij na siłę
        return text[:length] + '...'
    return text[:last_space] + '...'


@shared_task(name="sources.fetch_articles_from_source")
def fetch_articles_from_source(source_id: int):
    """
    Pobiera i zapisuje nowe artykuły z pojedynczego źródła RSS w bezpieczny sposób.
    """
    try:
        source = Source.objects.get(id=source_id)
    except Source.DoesNotExist:
        logger.error(f"Source with id={source_id} does not exist. Task aborting.")
        return

    logger.info(f"Rozpoczynanie pobierania dla źródła: '{source.name}' (ID: {source.id})")

    source.last_checked_at = timezone.now()
    source.save(update_fields=['last_checked_at'])

    if source.source_type != 'RSS' or not source.config.get('rss_url'):
        logger.warning(f"Źródło '{source.name}' nie jest skonfigurowane do pobierania RSS. Pomijanie.")
        return

    rss_url = source.config['rss_url']
    mappings = source.config.get('field_mappings', {})
    link_field = mappings.get('link')

    if not link_field:
        logger.error(f"Źródło '{source.name}' nie ma zdefiniowanego mapowania dla pola 'link'. Przetwarzanie niemożliwe.")
        return

    try:
        logger.info(f"Pobieranie kanału RSS dla źródła '{source.name}' z URL: {rss_url}")
        rss_content = safe_rss_fetch(rss_url)
        
        feed = feedparser.parse(rss_content)

        if feed.bozo:
            logger.warning(f"Kanał dla '{source.name}' jest źle sformatowany. Powód: {feed.bozo_exception}")

        if not feed.entries:
            logger.info(f"Nie znaleziono żadnych wpisów w kanale dla źródła '{source.name}'.")
            return
            
        logger.info(f"Znaleziono {len(feed.entries)} wpisów w kanale dla '{source.name}'. Rozpoczynanie deduplikacji.")
        entry_urls = [entry.get(link_field) for entry in feed.entries if entry.get(link_field)]
        if not entry_urls:
            logger.warning(f"Nie udało się wyekstrahować żadnych URL-i z kanału '{source.name}' używając klucza '{link_field}'.")
            return

        existing_urls = set(Article.objects.filter(original_url__in=entry_urls).values_list('original_url', flat=True))
        logger.info(f"Znaleziono {len(existing_urls)} istniejących artykułów (duplikatów) w bazie danych dla źródła '{source.name}'.")

        articles_to_create = []
        for entry in feed.entries:
            original_url = entry.get(link_field)
            if original_url and original_url not in existing_urls:
                description = entry.get(mappings.get('description'))
                
                article = Article(
                    source=source,
                    original_url=original_url,
                    original_publication_date=_parse_date(entry, mappings),
                    original_title=entry.get(mappings.get('title'), 'No Title')[:255],
                    author=entry.get(mappings.get('author')),
                    image_url=entry.get(mappings.get('image_url')),
                    original_description=description,
                    content_snippet=_create_snippet(description),
                )
                articles_to_create.append(article)
        
        if articles_to_create:
            Article.objects.bulk_create(articles_to_create, ignore_conflicts=True)
            logger.info(f"Pomyślnie utworzono {len(articles_to_create)} nowych artykułów dla źródła: '{source.name}'.")
        else:
            logger.info(f"Brak nowych artykułów do utworzenia dla źródła: '{source.name}'.")

    except (SSRFValidationException, ContentTooLargeException, RequestException) as e:
        logger.error(f"Błąd sieciowy lub bezpieczeństwa dla źródła '{source.name}' ({rss_url}): {e}")
    except Exception as e:
        logger.critical(f"Wystąpił krytyczny błąd podczas przetwarzania kanału dla '{source.name}': {e}", exc_info=True)


@shared_task(name="sources.check_all_active_sources")
def check_all_active_sources():
    """
    Uruchamia zadania pobierania dla wszystkich aktywnych źródeł.
    """
    active_sources = Source.objects.filter(is_active=True)
    count = active_sources.count()
    logger.info(f"Planowanie zadań pobierania dla {count} aktywnych źródeł.")
    for source in active_sources:
        fetch_articles_from_source.delay(source.id)