# 6. API Reference

Niniejszy dokument stanowi oficjalną dokumentację REST API dla backendu aplikacji "Silnik Agregacji Newsów".

**Base URL:** Wszystkie ścieżki w tym dokumencie są względne do `/api/v1/`.

---

## 1. Uwierzytelnianie

Wszystkie zapytania do API muszą być uwierzytelnione za pomocą klucza API. Brak poprawnego klucza spowoduje zwrócenie błędu `401 Unauthorized`.

**Uzasadnienie:** Wprowadzenie kluczy API jest kluczowe dla bezpieczeństwa, umożliwia monitorowanie użycia oraz zapobiega nadużyciom, które mogłyby prowadzić do nadmiernego obciążenia infrastruktury. Stanowi również fundament pod ewentualne przyszłe plany subskrypcyjne.

Klucz API można przekazać w jeden z dwóch sposobów:
*   **Poprzez nagłówek `X-Api-Key`:**
    ``
    X-Api-Key: <TWOJ_KLUCZ_API>
    ``
*   **Poprzez nagłówek `Authorization`:**
    ``
    Authorization: Bearer <TWOJ_KLUCZ_API>
    ``

### 1.1 Obsługa Błędów

W przypadku nieudanego zapytania, API zwróci odpowiedni status HTTP oraz treść błędu w ustandaryzowanym formacie JSON.

**Uzasadnienie:** Standaryzacja formatu błędów jest kluczowa dla "Developer Experience", ponieważ pozwala klientom API na niezawodne i programistyczne obsługiwanie problemów po ich stronie.

**Przykładowy Format Błędu:**
``json
{
  "error": {
    "code": "unique_error_code",
    "message": "Czytelny dla człowieka opis błędu, wyjaśniający jego przyczynę."
  }
}
``

**Najczęstsze Kody Błędów:**

| Status HTTP | Kod Błędu (`code`) | Opis |
| :--- | :--- | :--- |
| `401 Unauthorized` | `invalid_api_key` | Podany klucz API jest nieprawidłowy lub nie został podany. |
| `400 Bad Request` | `validation_error` | Dane wejściowe w zapytaniu (parametry lub body) są nieprawidłowe. Wiadomość będzie zawierać szczegóły. |
| `404 Not Found` | `not_found` | Zasób, do którego próbowano się odwołać, nie istnieje. |


---

## 2. Artykuły (`/articles/`)

Endpoint do pobierania zebranych i przetworzonych treści.

### Listowanie Artykułów

*   **Endpoint:** `GET /articles/`
*   **Opis:** Zwraca paginowaną listę wszystkich artykułów.
*   **Uwierzytelnianie:** Wymagany klucz API.
*   **Parametry Zapytania:**
    *   `page` (opcjonalny, integer): Numer strony.
    *   `page_size` (opcjonalny, integer): Liczba wyników na stronę.
    *   `source_id` (opcjonalny, integer): Filtruje wyniki, zwracając tylko artykuły z konkretnego źródła.
    *   `from_date` (opcjonalny, datetime): Filtruje wyniki, zwracając tylko artykuły opublikowane po podanej dacie i czasie (format ISO 8601, np. `2025-09-08T00:00:00Z`).
    *   `to_date` (opcjonalny, datetime): Filtruje wyniki, zwracając tylko artykuły opublikowane przed podaną datą i czasem (format ISO 8601, np. `2025-09-08T23:59:59Z`).
    *   `language` (opcjonalny, string): Filtruje artykuły po kodzie języka **ich źródła** (np. `pl`, `en`).
    *   `domains` (opcjonalny, string): Filtruje artykuły do listy domen oddzielonych przecinkami (np. `example.com,example.org`).
    *   `sortBy` (opcjonalny, string): Określa porządek sortowania. Dostępne wartości: `publishedAt_desc` (domyślnie), `publishedAt_asc`.
        *   `publishedAt_desc` - najnowsze artykuły jako pierwsze.
        *   `publishedAt_asc` - najstarsze artykuły jako pierwsze.
*   **Success Response (200 OK):**
    ``json
    {
      "count": 12345,
      "next": "http://localhost:8000/api/v1/articles/?page=2",
      "previous": null,
      "results": [
        {
          "id": 1,
          "original_title": "Sejm przyjął ustawę o podwyżce płacy minimalnej do 4300 zł",
          "original_description": "W dniu wczorajszym Sejm przegłosował nowelizację ustawy, która wprowadza zmiany w wysokości płacy minimalnej. Nowe przepisy wejdą w życie od 1 stycznia przyszłego roku.",
          "content_snippet": "Nowe przepisy, które wejdą w życie od 1 stycznia przyszłego roku, zakładają wzrost płacy minimalnej do 4300 zł brutto.",
          "author": "Jan Kowalski",
          "image_url": "http://example.com/images/news-image.jpg",
          "original_publication_date": "2025-09-08T10:00:00Z",
          "original_url": "http://example.com/news/article-123",
          "source": {
            "id": 10,
            "name": "Portal Informacyjny XYZ"
          }
        }
      ]
    }
    ``

---

## 3. Źródła (`/sources/`)

Endpoint do pobierania listy dostępnych źródeł wiadomości.

### Listowanie Źródeł

*   **Endpoint:** `GET /sources/`
*   **Opis:** Zwraca paginowaną listę wszystkich aktywnych źródeł (`Source`), z których system pobiera dane.
*   **Uwierzytelnianie:** Wymagany klucz API.
*   **Parametry Zapytania:**
    *   `page` (opcjonalny, integer): Numer strony.
    *   `page_size` (opcjonalny, integer): Liczba wyników na stronę.
    *   `search` (opcjonalny, string): Filtruje listę, zwracając tylko źródła, których nazwa zawiera podaną frazę.
*   **Success Response (200 OK):**
    ``json
    {
      "count": 132,
      "next": "http://localhost:8000/api/v1/sources/?page=2",
      "previous": null,
      "results": [
        {
          "id": 10,
          "name": "Portal Informacyjny XYZ",
          "url": "http://example.com",
          "icon_url": "http://example.com/favicon.ico",
          "source_type": "RSS",
          "language": "pl"
        },
        {
          "id": 11,
          "name": "Wiadomości Sportowe ABC",
          "url": "http://abc-sport.com",
          "icon_url": "http://abc-sport.com/logo.png",
          "source_type": "RSS",
          "language": "pl"
        },
        {
          "id": 15,
          "name": "Tech News API Source",
          "url": "http://technews-api-provider.com",
          "icon_url": null,
          "source_type": "NEWS_API",
          "language": "en"
        }
      ]
    }
    ``

---

## 4. Sugestie Nowych Źródeł (`/suggestions/`)

Endpoint do przesyłania propozycji nowych źródeł do zindeksowania.

### Przesłanie nowej sugestii

*   **Endpoint:** `POST /suggestions/`
*   **Opis:** Tworzy nową sugestię domeny, która zostanie poddana manualnej weryfikacji przez administratora. System automatycznie spróbuje odnaleźć kanały RSS dla podanej domeny.
*   **Uwierzytelnianie:** Wymagany klucz API.
*   **Request Body:**
    ```json
    {
      "domain": "nowy-portal-informacyjny.com",
      "user_notes": "Bardzo dobre źródło informacji o technologii, proszę o dodanie."
    }
    ``
*   **Success Response (201 Created):**
    ``json
    {
      "id": 1,
      "domain": "nowy-portal-informacyjny.com",
      "status": "pending",
      "user_notes": "Bardzo dobre źródło informacji o technologii, proszę o dodanie."
    }
    ``
*   **Error Response (400 Bad Request):**
    ``json
    {
      "domain": [
        "This field may not be blank."
      ]
    }
    ``