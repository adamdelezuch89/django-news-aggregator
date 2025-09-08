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
# POPRAWKA: Zmieniono import, aby używać nowej funkcji `resolve_and_validate_ip`
from utils.http import safe_rss_fetch, resolve_and_validate_ip, SSRFValidationException, ContentTooLargeException

logger = logging.getLogger(__name__)

# --- Helper Functions ---

def _load_prompt_template(filename: str) -> Template:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    prompt_path = os.path.join(base_dir, 'prompts', filename)
    try:
        with open(prompt_path, 'r', encoding='utf-8') as file:
            return Template(file.read())
    except FileNotFoundError:
        logger.error(f"Krytyczny błąd: Nie znaleziono szablonu promptu: {prompt_path}")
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

            content_str = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            if not content_str:
                raise LLMInvalidResponseFormat("Odpowiedź LLM nie zawiera klucza 'content' lub ma nieprawidłową strukturę.")
            
            return json.loads(content_str)
            
        except json.JSONDecodeError as e:
            logger.warning(f"LLM zwrócił nieprawidłowy JSON (próba {attempt+1})")
            if attempt == settings.LITELLM_MAX_RETRIES:
                raise LLMInvalidResponseFormat(f"Nieprawidłowy JSON w odpowiedzi LLM: {e}")
        except RequestException as e:
            logger.warning(f"Błąd zapytania do API LiteLLM (próba {attempt+1}): {e}")
            if attempt == settings.LITELLM_MAX_RETRIES:
                raise LLMRequestFailed(f"Błąd zapytania do API LiteLLM po wszystkich próbach: {e}")
    raise LLMRequestFailed("Wywołanie LiteLLM nie powiodło się po wszystkich próbach.")


def _fetch_html_with_browserless(url: str) -> str:
    BROWSERLESS_API_URL = os.getenv('BROWSERLESS_API_URL', 'http://browserless:3000')
    timeout = settings.RSS_DISCOVERY_TIMEOUT
    payload = {
        'url': url, 
        'gotoOptions': { 'waitUntil': settings.BROWSERLESS_WAIT_UNTIL, 'timeout': timeout * 1000 }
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
        logger.error(f"Błąd zapytania do Browserless dla {url}: {e}")
        raise BrowserlessRequestFailed(f"Błąd zapytania do Browserless dla {url}: {e}") from e

def _resolve_and_deduplicate_urls(urls: List[str]) -> List[str]:
    canonical_urls: Dict[str, str] = {}
    for url in urls:
        try:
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
    logger.info(f"Rozpoczynanie odkrywania kanałów RSS dla domeny: '{domain}'")
    try:
        # POPRAWKA: Użycie nowej, poprawnej nazwy funkcji do walidacji domeny.
        # W tym miejscu interesuje nas tylko, czy funkcja przejdzie bez wyjątku.
        resolve_and_validate_ip(domain)
    except SSRFValidationException as e:
        logger.error(f"Walidacja domeny '{domain}' nie powiodła się: {e}")
        raise RSSDiscoveryError(f"Domena '{domain}' nie jest publiczna lub nieosiągalna: {e}")

    potential_feeds: Set[str] = set()
    base_url = f"https://{domain}"
    if user_rss_url:
        potential_feeds.add(user_rss_url)

    for path in settings.RSS_COMMON_PATHS:
        full_url = urljoin(base_url, path)
        try:
            response = requests.head(full_url, timeout=5, allow_redirects=True, headers={'User-Agent': settings.RSS_DISCOVERY_USER_AGENT})
            if response.status_code == 200:
                logger.info(f"Znaleziono potencjalny kanał na popularnej ścieżce: {response.url}")
                potential_feeds.add(response.url)
        except RequestException:
            continue
    
    try:
        html_content = _fetch_html_with_browserless(base_url)
        soup = BeautifulSoup(html_content, 'html.parser')
        
        for tag in soup.find_all('link', {'rel': 'alternate', 'type': ['application/rss+xml', 'application/atom+xml']}):
            if href := tag.get('href'):
                absolute_url = urljoin(base_url, href)
                logger.info(f"Znaleziono potencjalny kanał z tagu <link> w HTML: {absolute_url}")
                potential_feeds.add(absolute_url)
    except BrowserlessRequestFailed as e:
        logger.warning(f"Nie udało się pobrać strony głównej przez Browserless, pomijam analizę HTML: {e}")
    
    if not potential_feeds:
        logger.warning(f"Nie znaleziono żadnych potencjalnych kanałów RSS dla domeny '{domain}'.")
        return []

    return _resolve_and_deduplicate_urls(list(potential_feeds))

def _map_feed_structure_with_llm(parsed_feed) -> Dict:
    sample_entries = parsed_feed.entries[:3]
    if not sample_entries:
        raise FeedParsingError("Nie można wyekstrahować wpisów z kanału do analizy.")

    allowed_keys = set(sample_entries[0].keys())
    
    keys_for_prompt = json.dumps(list(allowed_keys))
    
    def sanitize_entry(entry):
        return {k: v for k, v in entry.items() if isinstance(v, (str, bool, int))}

    json_samples_for_prompt = json.dumps([sanitize_entry(e) for e in sample_entries], indent=2, ensure_ascii=False)

    template = _load_prompt_template('map_feed_structure.txt')
    prompt = template.substitute(
        available_keys=keys_for_prompt,
        feed_entries_json=json_samples_for_prompt
    )
    
    llm_response = _call_litellm_api(prompt)

    if "field_mappings" not in llm_response or "language" not in llm_response:
        raise LLMInvalidResponseFormat("Odpowiedź LLM nie zawiera 'field_mappings' lub 'language'.")

    lang_code = llm_response.get("language")
    if not isinstance(lang_code, str) or len(lang_code) > 5:
        raise LLMInvalidResponseFormat(f"Nieprawidłowy format kodu języka: {lang_code}")

    mappings = llm_response.get("field_mappings")
    if not isinstance(mappings, dict):
        raise LLMInvalidResponseFormat("Mapowanie pól nie jest słownikiem.")

    for field, key_from_llm in mappings.items():
        if key_from_llm is not None and key_from_llm not in allowed_keys:
            logger.error(
                f"Walidacja odpowiedzi LLM NIE POWIODŁA SIĘ! "
                f"LLM zwrócił klucz '{key_from_llm}' dla pola '{field}', którego nie ma w sparsowanych danych. "
                f"Dozwolone klucze: {allowed_keys}"
            )
            raise LLMInvalidResponseFormat(
                f"Walidacja nie powiodła się: LLM zwrócił klucz '{key_from_llm}' dla pola '{field}', "
                f"który nie istnieje w sparsowanych wpisach."
            )
    return llm_response

def _validate_and_analyze_feeds(suggestion: SourceSuggestion, feeds: List[str]):
    for feed_url in feeds:
        feed = SuggestedFeed.objects.create(suggestion=suggestion, url=feed_url, status='in_progress')
        logger.info(f"Rozpoczynanie analizy kanału: {feed_url} (dla sugestii ID: {suggestion.id})")
        try:
            feed_content = safe_rss_fetch(feed_url)
            parsed = feedparser.parse(feed_content)

            if not parsed.version or not parsed.feed:
                 raise FeedParsingError("URL nie wskazuje na poprawny kanał RSS/Atom (prawdopodobnie strona HTML).")
            
            if parsed.bozo and not isinstance(parsed.bozo_exception, CharacterEncodingOverride):
                raise FeedParsingError(f"Kanał jest źle sformatowany: {parsed.bozo_exception}")

            if not parsed.entries:
                raise FeedParsingError("Kanał nie zawiera żadnych wpisów.")
            
            analysis_result = _map_feed_structure_with_llm(parsed)
            feed.title = parsed.feed.get('title', 'No title')[:255]
            feed.field_mappings = analysis_result["field_mappings"]
            feed.language = analysis_result["language"]
            feed.status = 'valid'
            logger.info(f"Kanał {feed_url} został pomyślnie zwalidowany.")
            
        except (SSRFValidationException, ContentTooLargeException, RequestException) as e:
            feed.status = 'error'
            feed.error_message = f"Błąd sieciowy lub bezpieczeństwa: {e}"
            logger.warning(f"Analiza kanału {feed_url} nie powiodła się z powodu błędu sieciowego: {e}")
        except (FeedParsingError, LLMRequestFailed, LLMInvalidResponseFormat) as e:
            feed.status = 'error'
            feed.error_message = str(e)
            logger.warning(f"Analiza kanału {feed_url} nie powiodła się z powodu błędu przetwarzania: {e}")
        except Exception as e:
            feed.status = 'error'
            feed.error_message = f"Wystąpił nieoczekiwany błąd: {e}"
            logger.error(f"Nieoczekiwany błąd podczas analizy kanału {feed_url}: {e}", exc_info=True)
        finally:
            feed.save()

def _deduplicate_feeds(suggestion: SourceSuggestion):
    valid_feeds = list(suggestion.feeds.filter(status='valid'))
    if len(valid_feeds) <= 1:
        return

    logger.info(f"Rozpoczynanie deduplikacji dla {len(valid_feeds)} ważnych kanałów.")
    signatures: Dict[int, Set[str]] = {}
    for feed in valid_feeds:
        try:
            feed_content = safe_rss_fetch(feed.url)
            parsed = feedparser.parse(feed_content)
            if not parsed.bozo and parsed.entries:
                signatures[feed.id] = {entry.get('link') or entry.get('guid') or entry.get('id') for entry in parsed.entries[:10]}
        except (SSRFValidationException, ContentTooLargeException, RequestException):
            logger.warning(f"Nie udało się pobrać kanału {feed.url} podczas tworzenia sygnatury do deduplikacji.")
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
                logger.info(f"Znaleziono duplikat: kanał ID {other_id} jest podobny do {feed_id} (podobieństwo: {similarity:.2f}).")
                dup_feed = SuggestedFeed.objects.get(id=other_id)
                dup_feed.status = 'duplicate'
                dup_feed.error_message = f'Duplikat kanału {feed_id}'
                dup_feed.save()
                processed_ids.add(other_id)

# --- Celery Task ---

@shared_task(bind=True, name='suggestions.verify_suggestion_task', max_retries=3, default_retry_delay=120)
def verify_suggestion_task(self, suggestion_id: int):
    logger.info(f"Uruchomiono zadanie verify_suggestion_task dla sugestii ID: {suggestion_id}")
    try:
        _verify_required_settings()
        suggestion = SourceSuggestion.objects.get(id=suggestion_id)
        suggestion.status = 'processing'; suggestion.save(update_fields=['status'])
        suggestion.feeds.all().delete()
        
        potential_feeds = _discover_rss_feeds(suggestion.domain, suggestion.rss_url)
        if not potential_feeds:
            suggestion.status = 'not_found'
            suggestion.notes = 'Nie znaleziono potencjalnych kanałów RSS.'
            suggestion.save()
            logger.warning(f"Zakończono zadanie dla sugestii {suggestion_id} - nie znaleziono żadnych kanałów.")
            return

        _validate_and_analyze_feeds(suggestion, potential_feeds)
        _deduplicate_feeds(suggestion)
        
        if suggestion.feeds.filter(status='valid').exists():
            suggestion.status = 'processed'
            suggestion.notes = ''
        else:
            suggestion.status = 'not_found'
            if suggestion.feeds.filter(status='error').exists():
                 suggestion.notes = 'Znaleziono kanały, ale wszystkie zwróciły błąd podczas walidacji.'
            else:
                 suggestion.notes = 'Nie znaleziono użytecznych kanałów RSS dla tej domeny.'
        
        suggestion.save()
        logger.info(f"Zakończono pomyślnie przetwarzanie sugestii {suggestion_id}. Ostateczny status: {suggestion.status}")

    except SourceSuggestion.DoesNotExist:
        logger.error(f"Sugestia o ID {suggestion_id} nie istnieje.")
    except MissingConfigurationError as e:
        logger.critical(f"Zadanie nie powiodło się z powodu braku konfiguracji: {e}")
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=f"Błąd konfiguracji: {e}")
    except RSSDiscoveryError as e:
        logger.error(f"Nie można przetworzyć sugestii {suggestion_id} z powodu błędu odkrywania: {e}")
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=str(e))
    except Exception as e:
        logger.critical(f"Wystąpił krytyczny błąd dla sugestii {suggestion_id}: {e}", exc_info=True)
        SourceSuggestion.objects.filter(id=suggestion_id).update(status='error', notes=f"Błąd krytyczny: {e}")
        self.retry(exc=e)