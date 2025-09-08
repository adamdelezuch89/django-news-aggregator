import logging
from datetime import timedelta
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

    logger.info(f"Starting fetch for source: {source.name} (ID: {source.id})")

    source.last_checked_at = timezone.now()
    source.save(update_fields=['last_checked_at'])

    if source.source_type != 'RSS' or not source.config.get('rss_url'):
        logger.warning(f"Source {source.name} is not configured for RSS fetching. Skipping.")
        return

    rss_url = source.config['rss_url']
    mappings = source.config.get('field_mappings', {})
    link_field = mappings.get('link')

    if not link_field:
        logger.error(f"Source {source.name} has no 'link' field mapping. Cannot process entries.")
        return

    try:
        # Krok 1: Bezpieczne pobranie treści
        rss_content = safe_rss_fetch(rss_url)
        
        # Krok 2: Parsowanie pobranej treści
        feed = feedparser.parse(rss_content)

        if feed.bozo:
            logger.warning(f"Feed for {source.name} is not well-formed. Bozo reason: {feed.bozo_exception}")

        if not feed.entries:
            logger.info(f"No entries found in feed for {source.name}.")
            return
            
        entry_urls = [entry.get(link_field) for entry in feed.entries if entry.get(link_field)]
        if not entry_urls:
            logger.warning(f"No URLs could be extracted from feed {source.name} using link field '{link_field}'.")
            return

        existing_urls = set(Article.objects.filter(original_url__in=entry_urls).values_list('original_url', flat=True))
        logger.info(f"Found {len(existing_urls)} existing articles out of {len(entry_urls)} entries for source {source.name}.")

        articles_to_create = []
        for entry in feed.entries:
            original_url = entry.get(link_field)
            if original_url and original_url not in existing_urls:
                article = Article(
                    source=source,
                    original_url=original_url,
                    original_publication_date=_parse_date(entry, mappings),
                    original_title=entry.get(mappings.get('title'), 'No Title')[:255],
                    author=entry.get(mappings.get('author')),
                    image_url=entry.get(mappings.get('image_url')),
                    original_description=entry.get(mappings.get('description')),
                    content_snippet=None,
                )
                articles_to_create.append(article)
        
        if articles_to_create:
            Article.objects.bulk_create(articles_to_create, ignore_conflicts=True)
            logger.info(f"Successfully created {len(articles_to_create)} new articles for source: {source.name}.")
        else:
            logger.info(f"No new articles to create for source: {source.name}.")

    except (SSRFValidationException, ContentTooLargeException, RequestException) as e:
        logger.error(f"Security or network error for source {source.name} ({rss_url}): {e}")
    except Exception as e:
        logger.critical(f"A critical error occurred while processing feed for {source.name}: {e}", exc_info=True)


@shared_task(name="sources.check_all_active_sources")
def check_all_active_sources():
    """
    Uruchamia zadania pobierania dla wszystkich aktywnych źródeł.
    """
    active_sources = Source.objects.filter(is_active=True)
    logger.info(f"Scheduling fetch tasks for {active_sources.count()} active sources.")
    for source in active_sources:
        fetch_articles_from_source.delay(source.id)