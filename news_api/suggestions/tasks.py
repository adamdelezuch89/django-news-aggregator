import logging
import requests
import feedparser
from feedparser.exceptions import CharacterEncodingOverride
import json
import os
from urllib.parse import urljoin, urlparse
from typing import List, Dict, Set, Optional
from bs4 import BeautifulSoup
from celery import shared_task
from django.conf import settings
from string import Template
from requests.exceptions import RequestException, Timeout, ConnectionError
from .models import SourceSuggestion, SuggestedFeed
from .exceptions import (
    BrowserlessRequestFailed,
    LLMRequestFailed,
    LLMInvalidResponseFormat,
    RSSDiscoveryError,
    FeedParsingError,
    MissingConfigurationError
)
# ZMIANA: Import nowych zabezpieczeń
from utils.http import safe_rss_fetch, validate_domain_is_public, SSRFValidationException, ContentTooLargeException

logger = logging.getLogger(__name__)

# --- Helper Functions ---

def _load_prompt_template(filename: str) -> Template:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    prompt_path = os.path.join(base_dir, 'prompts', filename)
    try:
        with open(prompt_path, 'r', encoding='utf-8') as file:
            return Template(file.read())
    except FileNotFoundError:
        logger.error(f"Prompt template not found: {prompt_path}")
        raise

def _verify_required_settings():
    required = [
        'RSS_COMMON_PATHS', 'RSS_DISCOVERY_TIMEOUT', 'RSS_DISCOVERY_USER_AGENT',
        'RSS_FEED_SIMILARITY_THRESHOLD', 'BROWSERLESS_TIMEOUT_MULTIPLIER',
        'BROWSERLESS_WAIT_UNTIL', 'LITELLM_MAX_RETRIES',
    ]
    for setting in required:
        if not hasattr(settings, setting):
            raise MissingConfigurationError(f"Required setting {setting} is not defined")

def _call_litellm_api(prompt: str) -> Dict:
    LITELLM_API_URL = os.getenv('LITELLM_API_URL', 'http://litellm:4000')
    LITELLM_MODEL = os.getenv('LITELLM_DEFAULT_MODEL', 'gpt-4o-mini')
    LITELLM_MASTER_KEY = os.getenv('LITELLM_MASTER_KEY', 'dummy-key')
    LITELLM_TIMEOUT = int(os.getenv('LITELLM_REQUEST_TIMEOUT', 60))
    
    full_api_url = urljoin(LITELLM_API_URL, "/chat/completions")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {LITELLM_MASTER_KEY}"}
    payload = {
        "model": LITELLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
        "temperature": getattr(settings, 'LITELLM_TEMPERATURE', 0.1),
        "max_tokens": getattr(settings, 'LITELLM_MAX_TOKENS', 2048)
    }

    for attempt in range(settings.LITELLM_MAX_RETRIES + 1):
        try:
            response = requests.post(full_api_url, headers=headers, json=payload, timeout=LITELLM_TIMEOUT)
            response.raise_for_status()
            result = response.json()

            content = ""
            choices = result.get("choices")
            if choices and isinstance(choices, list) and len(choices) > 0:
                choice = choices[0]
                if choice and isinstance(choice, dict):
                    content = choice.get("message", {}).get("content", "")
            
            if not content:
                raise LLMInvalidResponseFormat("LLM response is missing 'content' or has an invalid structure.")
            
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning(f"LLM returned invalid JSON (attempt {attempt+1}): {content}")
            if attempt == settings.LITELLM_MAX_RETRIES:
                raise LLMInvalidResponseFormat(f"Invalid JSON in LLM response: {e}")
        except RequestException as e:
            logger.warning(f"Request error with LiteLLM API (attempt {attempt+1}): {e}")
            if attempt == settings.LITELLM_MAX_RETRIES:
                raise LLMRequestFailed(f"Request error with LiteLLM API after retries: {e}")
    raise LLMRequestFailed("LiteLLM call failed after all retries.")


def _fetch_html_with_browserless(url: str) -> str:
    BROWSERLESS_API_URL = os.getenv('BROWSERLESS_API_URL', 'http://browserless:3000')
    timeout = settings.RSS_DISCOVERY_TIMEOUT
    payload = {
        'url': url, 
        'gotoOptions': {
            'waitUntil': settings.BROWSERLESS_WAIT_UNTIL, 
            'timeout': timeout * 1000
        }
    }
    try:
        response = requests.post(
            f"{BROWSERLESS_API_URL}/content", json=payload, 
            timeout=timeout * settings.BROWSERLESS_TIMEOUT_MULTIPLIER,
            headers={'User-Agent': settings.RSS_DISCOVERY_USER_AGENT}
        )
        response.raise_for_status()
        return response.text
    except RequestException as e:
        raise BrowserlessRequestFailed(f"Request error with Browserless for {url}: {e}") from e

def _resolve_and_deduplicate_urls(urls: List[str]) -> List[str]:
    canonical_urls: Dict[str, str] = {}
    for url in urls:
        try:
            # Używamy HEAD, ponieważ jest lżejsze, ale wciąż jest to zapytanie sieciowe.
            # Walidacja domeny odbywa się wcześniej, w _discover_rss_feeds.
            response = requests.head(url, timeout=settings.RSS_DISCOVERY_TIMEOUT, allow_redirects=True, headers={'User-Agent': settings.RSS_DISCOVERY_USER_AGENT})
            canonical_url = response.url
            if canonical_url not in canonical_urls.values():
                canonical_urls[url] = canonical_url
        except RequestException:
            if url not in canonical_urls.values():
                canonical_urls[url] = url
    return list(canonical_urls.values())

# --- Core Logic ---

def _discover_rss_feeds(domain: str, user_rss_url: Optional[str]) -> List[str]:
    # ZMIANA: Walidacja domeny PRZED jakimkolwiek zapytaniem sieciowym
    try:
        validate_domain_is_public(domain)
    except SSRFValidationException as e:
        raise RSSDiscoveryError(f"Domain validation failed for '{domain}': {e}")

    potential_feeds: Set[str] = set()
    base_url = f"https://{domain}"
    if user_rss_url:
        potential_feeds.add(user_rss_url)

    for path in settings.RSS_COMMON_PATHS:
        try:
            response = requests.head(urljoin(base_url, path), timeout=5, allow_redirects=True, headers={'User-Agent': settings.RSS_DISCOVERY_USER_AGENT})
            if response.status_code == 200:
                potential_feeds.add(response.url)
        except RequestException:
            continue
    
    html_content = _fetch_html_with_browserless(base_url)
    soup = BeautifulSoup(html_content, 'html.parser')
    for tag in soup.find_all('link', {'rel': 'alternate', 'type': ['application/rss+xml', 'application/atom+xml']}):
        if href := tag.get('href'):
            potential_feeds.add(urljoin(base_url, href))
    
    return _resolve_and_deduplicate_urls(list(potential_feeds))

def _map_feed_structure_with_llm(parsed_feed) -> Dict:
    entries_xml = ["<item>\n" + "\n".join([f"  <{k}>{v}</{k}>" for k, v in entry.items() if isinstance(v, str)]) + "\n</item>" for entry in parsed_feed.entries[:3]]
    if not entries_xml:
        raise FeedParsingError("Could not extract entries from feed to analyze.")

    template = _load_prompt_template('map_feed_structure.txt')
    prompt = template.substitute(feed_entries="\n\n".join(entries_xml))
    llm_response = _call_litellm_api(prompt)

    if "field_mappings" not in llm_response or "language" not in llm_response:
        raise LLMInvalidResponseFormat("LLM response missing 'field_mappings' or 'language'.")
    return llm_response

def _validate_and_analyze_feeds(suggestion: SourceSuggestion, feeds: List[str]):
    for feed_url in feeds:
        feed = SuggestedFeed.objects.create(suggestion=suggestion, url=feed_url, status='in_progress')
        try:
            # ZMIANA: Bezpieczne pobieranie treści przed parsowaniem
            feed_content = safe_rss_fetch(feed_url)
            parsed = feedparser.parse(feed_content)

            if not parsed.version or not parsed.feed:
                 raise FeedParsingError("URL does not point to a valid RSS/Atom feed (likely an HTML page).")
            
            if parsed.bozo and not isinstance(parsed.bozo_exception, CharacterEncodingOverride):
                raise FeedParsingError(f"Malformed feed: {parsed.bozo_exception}")

            if not parsed.entries:
                raise FeedParsingError("Feed contains no entries.")
            
            analysis_result = _map_feed_structure_with_llm(parsed)
            feed.title = parsed.feed.get('title', 'No title')[:255]
            feed.field_mappings = analysis_result["field_mappings"]
            feed.language = analysis_result["language"]
            feed.status = 'valid'
            
        # ZMIANA: Rozszerzona obsługa błędów sieciowych i bezpieczeństwa
        except (SSRFValidationException, ContentTooLargeException, RequestException) as e:
            feed.status = 'error'; feed.error_message = f"Network or security error: {e}"
        except (FeedParsingError, LLMRequestFailed, LLMInvalidResponseFormat) as e:
            feed.status = 'error'; feed.error_message = str(e)
        except Exception as e:
            feed.status = 'error'; feed.error_message = f"An unexpected error occurred: {e}"
        finally:
            feed.save()

def _deduplicate_feeds(suggestion: SourceSuggestion):
    valid_feeds = list(suggestion.feeds.filter(status='valid'))
    if len(valid_feeds) <= 1: return

    signatures: Dict[int, Set[str]] = {}
    for feed in valid_feeds:
        try:
            # ZMIANA: Bezpieczne pobieranie treści przed parsowaniem
            feed_content = safe_rss_fetch(feed.url)
            parsed = feedparser.parse(feed_content)

            if not parsed.bozo and parsed.entries:
                signatures[feed.id] = {entry.get('link') or entry.get('guid') or entry.get('id') for entry in parsed.entries[:10]}
        except (SSRFValidationException, ContentTooLargeException, RequestException):
            # Ignorujemy błędy sieciowe/bezpieczeństwa podczas deduplikacji, po prostu nie dodajemy sygnatury
            continue
        except Exception:
            continue

    processed_ids: Set[int] = set()
    for feed_id, signature in signatures.items():
        if feed_id in processed_ids: continue
        processed_ids.add(feed_id)
        for other_id, other_signature in signatures.items():
            if other_id in processed_ids: continue
            overlap = len(signature.intersection(other_signature))
            union = len(signature.union(other_signature))
            similarity = overlap / union if union > 0 else 0
            if similarity > settings.RSS_FEED_SIMILARITY_THRESHOLD:
                dup_feed = SuggestedFeed.objects.get(id=other_id)
                dup_feed.status = 'duplicate'
                dup_feed.error_message = f'Duplicate of feed {feed_id}'
                dup_feed.save()
                processed_ids.add(other_id)

# --- Celery Task ---

@shared_task(bind=True, name='suggestions.verify_suggestion_task', max_retries=3, default_retry_delay=120)
def verify_suggestion_task(self, suggestion_id: int):
    try:
        _verify_required_settings()
        suggestion = SourceSuggestion.objects.get(id=suggestion_id)
        suggestion.status = 'processing'; suggestion.save(update_fields=['status'])
        suggestion.feeds.all().delete()
        
        potential_feeds = _discover_rss_feeds(suggestion.domain, suggestion.rss_url)
        if not potential_feeds:
            suggestion.status = 'not_found'; suggestion.notes = 'No potential RSS feeds found.'; suggestion.save()
            return

        _validate_and_analyze_feeds(suggestion, potential_feeds)
        _deduplicate_feeds(suggestion)
        
        if suggestion.feeds.filter(status='valid').exists():
            suggestion.status = 'processed'
            suggestion.notes = ''
        else:
            suggestion.status = 'not_found'
            if suggestion.feeds.filter(status='invalid').exists():
                suggestion.notes = 'Found potential feeds, but none were valid XML feeds.'
            elif suggestion.feeds.filter(status='error').exists():
                 suggestion.notes = 'Found feeds, but all failed validation due to parsing or network errors.'
            else:
                 suggestion.notes = 'No usable RSS feeds found for this domain.'

        suggestion.save()

    except SourceSuggestion.DoesNotExist:
        logger.error(f"SourceSuggestion with id {suggestion_id} does not exist.")
    except MissingConfigurationError as e:
        logger.critical(f"Task failed due to missing configuration: {e}")
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=f"Config error: {e}")
    # ZMIANA: Obsługa błędu walidacji domeny
    except RSSDiscoveryError as e:
        logger.error(f"Could not process suggestion {suggestion_id} due to discovery error: {e}")
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=str(e))
    except Exception as e:
        logger.critical(f"A critical error occurred for suggestion {suggestion_id}: {e}", exc_info=True)
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=f"Critical error: {e}")
        self.retry(exc=e)