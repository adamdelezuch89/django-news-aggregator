# 2. Architektura Systemu

## 2.1 Wprowadzenie

Architektura backendu została zaprojektowana z myślą o skalowalności, rozdzieleniu odpowiedzialności (separation of concerns) oraz efektywnym, asynchronicznym przetwarzaniu danych. Kluczowymi założeniami są:

*   **Asynchroniczność:** Ciężkie operacje, takie jak pobieranie i weryfikacja źródeł, są wykonywane w tle, aby nie blokować interfejsu API.
*   **Konteneryzacja:** Cała aplikacja i jej zależności są uruchamiane w kontenerach, co zapewnia spójność środowisk.
*   **Specjalizacja usług:** Wykorzystanie dedykowanych narzędzi do konkretnych zadań (PostgreSQL jako baza relacyjna, Redis jako broker zadań, Celery do zadań w tle).

## 2.2 Diagram Architektury

``
+-----------------------------------------------------------------+
|                         Klient API                              |
+--------------------------------+--------------------------------+
                                 | REST API (HTTP/S)
                                 v
+-----------------------------------------------------------------+
|                   Django Application (API)                      |
|    - Uwierzytelnianie zapytań (Klucze API)                      |
|    - Walidacja zapytań                                          |
|    - Przyjmowanie sugestii                                      |
|    - Udostępnianie artykułów i źródeł                           |
+---------------------+-----------------------+-------------------+
                      | (SQL)                 | (Task)            |
                      v                       v                   v
+---------------------+-----+     +-----------+-----------+    +--+------------------+
| PostgreSQL          |     | Redis (Broker Zadań)|    | Browserless           |
| (Baza Relacyjna)    |     +---------+-----------+    | (Headless Browser)  |
+---------------------+               ^           |    +----------+--------+
                                      |           |               ^
+-------------------+      (Schedule Task)        |               | (Source discovery)
| Celery Beat       |-----------------------------+               |
| (Scheduler)       |                             |               |
+-------------------+      (Fetch/Verify Task)    v               |
                      +-----------------------+-----+-------------------+
                      | Celery Worker(s)                                |
                      | - Pobieranie i parsowanie danych ze źródeł      |
                      |   (RSS, API)                                    |
                      | - Weryfikacja sugestii (z użyciem Browserless   |
                      |   i LiteLLM)                                    |
                      +----------------------------------------+--------+
                                                               v
                                                      +--------+--------+
                                                      | LiteLLM Gateway |
                                                      +-----------------+
``

## 2.3 Opis Komponentów

### 2.3.1 Aplikacja Django (API)
*   **Technologia:** Django + Django REST Framework.
*   **Rola:** Główny punkt wejścia do systemu. Odpowiada za obsługę wszystkich zapytań HTTP.
*   **Odpowiedzialność:**
    *   Udostępnianie endpointów REST API do pobierania artykułów, źródeł oraz przesyłania sugestii nowych źródeł.
    *   Uwierzytelnianie zapytań za pomocą kluczy API.
    *   Bezpośrednia komunikacja z bazą danych PostgreSQL.
    *   Umieszczanie zadań w kolejce Redis do przetworzenia przez Celery.

### 2.3.2 PostgreSQL (Baza Danych)
*   **Technologia:** PostgreSQL.
*   **Rola:** Podstawowy i trwały magazyn danych relacyjnych.
*   **Przechowywane dane:**
    *   Źródła wiadomości (nazwy, typy, konfiguracje).
    *   Metadane artykułów (link do oryginału, data publikacji, **oryginalny tytuł, opis, autor, obrazek**).
    *   Sugestie nowych źródeł.

### 2.3.3 Redis (Broker Zadań)
*   **Technologia:** Redis.
*   **Rola:** Broker wiadomości dla Celery. Wszystkie zadania do wykonania w tle są umieszczane w kolejce w Redis, skąd pobierają je workery Celery.

### 2.3.4 Celery (System Zadań Asynchronicznych)
*   **Technologia:** Celery.
*   **Rola:** Wykonywanie długotrwałych operacji w tle.
    *   **Celery Beat (Scheduler):** Regularnie umieszcza w kolejce zadanie "Sprawdź wszystkie aktywne źródła".
    *   **Celery Worker(s):** Wykonują zadania z kolejki. Główne zadania to:
        *   **Pobieranie Danych:** Komunikacja ze źródłami (RSS, API), parsowanie odpowiedzi i zapisywanie artykułów do bazy danych. W przypadku zbiorczych API, worker jest odpowiedzialny za poprawne przypisanie artykułów do ich macierzystych źródeł.
        *   **Weryfikacja Sugestii:** Uruchamiany na żądanie administratora proces, który wykorzystuje **Browserless** (jeśli użytkownik nie podał URL-a RSS) do znalezienia kanału, a następnie **LiteLLM** do analizy jego struktury i języka.

### 2.3.5 Browserless (Usługa Headless Browser)
*   **Technologia:** Browserless (uruchomiony w dedykowanym kontenerze).
*   **Rola:** Dedykowana usługa do niezawodnego renderowania stron internetowych, wykorzystywana jako **opcja zapasowa w procesie weryfikacji sugestii**, gdy użytkownik nie dostarczy bezpośredniego linku do kanału RSS. W takim wypadku Browserless skanuje stronę główną domeny w poszukiwaniu tagów `<link>` wskazujących na kanał.
*   **Uzasadnienie:** Użycie Browserless wprowadza kluczową warstwę izolacji – proces renderowania potencjalnie niezaufanej strony odbywa się w odseparowanym, bezpiecznym środowisku, chroniąc resztę infrastruktury. Usługa ta nie jest wykorzystywana w głównym procesie pozyskiwania artykułów.

### 2.3.6 LiteLLM (Brama do Modeli Językowych)
*   **Technologia:** LiteLLM.
*   **Rola:** Działa jako warstwa abstrakcji między aplikacją a dostawcami modeli językowych (np. OpenAI).
*   **Uzasadnienie:** Zamiast pisać kod specyficzny dla API OpenAI, Celery Worker komunikuje się ze standardowym interfejsem LiteLLM. Pozwala to na zmianę dostawcy LLM w przyszłości poprzez zmianę jednej linijki konfiguracji, bez dotykania kodu aplikacji. **Jego rola jest kluczowa w procesie weryfikacji każdego nowego źródła RSS.** Analizuje on strukturę kanału w celu stworzenia kompletnego mapowania dla wszystkich kluczowych metadanych (tytuł, link, data, opis itd.) oraz precyzyjnego wykrycia jego języka.