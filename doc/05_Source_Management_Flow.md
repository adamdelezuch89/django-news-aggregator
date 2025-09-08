# 5. Przepływ Danych: Zarządzanie Źródłami

Niniejszy dokument opisuje pełny, interaktywny cykl życia źródła w aplikacji, od propozycji przesłanej przez API po jego aktywację przez administratora w zaawansowanym panelu.

## 5.1 Filozofia Projektu i Uzasadnienie Architektoniczne

Proces zarządzania źródłami został zaprojektowany jako interaktywny, wieloetapowy przepływ, który daje administratorowi pełną kontrolę nad dodawanymi danymi.

*   **Uzasadnienie:** Oddzielenie logiki sugestii (`suggestions`) od głównych danych (`sources`) jest kluczowe dla stabilności systemu. Nowe, potencjalnie błędne dane wejściowe są przetwarzane w izolowanym module. Rozbicie sugestii na `SourceSuggestion` (żądanie) i `SuggestedFeed` (wynik analizy kanału) pozwala na precyzyjne śledzenie procesu i prezentację szczegółowych wyników administratorowi. Celem jest umożliwienie świadomej, a nie w pełni zautomatyzowanej, aktywacji nowych źródeł, co znacząco podnosi jakość danych w systemie.
*   **Rozróżnienie typów źródeł:** Przepływ opisany poniżej dotyczy przede wszystkim sugestii opartych o domeny, gdzie celem jest automatyczne odkrycie publicznie dostępnych kanałów RSS. Źródła typu API są konfigurowane w systemie bezpośrednio przez administratora.

### 5.1.1 Bezpieczeństwo Procesu Weryfikacji

Proces weryfikacji sugestii jest z perspektywy bezpieczeństwa **najbardziej krytycznym punktem w aplikacji**, ponieważ operuje na całkowicie surowych i niezaufanych danych wejściowych (domenach) dostarczonych przez klienta API.

*   **Uzasadnienie:** Aby zapobiec wykorzystaniu tego przepływu do ataków na infrastrukturę (zgodnie z ryzykami opisanymi w dokumencie `04_Ingestion_Flow.md`), **wszystkie operacje sieciowe wykonywane w tle przez workera Celery podlegają tym samym, rygorystycznym zasadom bezpieczeństwa**. Obejmuje to zarówno wstępne zapytania w celu odkrycia kanałów RSS, jak i finalne pobranie ich treści do analizy. Każdy adres URL, zanim zostanie użyty, jest weryfikowany przez tę samą, scentralizowaną warstwę bezpieczeństwa, co gwarantuje ochronę na każdym etapie przetwarzania niezaufanej sugestii.

## 5.2 Szczegółowy Przepływ

### Krok 1: Przesłanie Sugestii przez API
1.  Klient wysyła zapytanie `POST` na endpoint `/api/v1/suggestions/`, podając domenę (`domain`) i opcjonalnie notatki (`user_notes`).
2.  System tworzy nowy rekord `SourceSuggestion` w bazie danych ze statusem `pending`.

### Krok 2: Weryfikacja w Tle (Zadanie Celery na żądanie)
1.  Proces **nie jest uruchamiany automatycznie**. Administrator w panelu, za pomocą dedykowanego przycisku "Weryfikuj", inicjuje asynchroniczne zadanie Celery `verify_suggestion(suggestion_id)`. Status sugestii zmienia się na `processing`.
2.  Worker Celery próbuje odnaleźć kanały RSS dla podanej domeny, korzystając z wielu strategii (sprawdzanie popularnych ścieżek, analiza strony głównej z użyciem `Browserless`).
3.  Dla **każdego** znalezionego kanału RSS, worker:
    a. Pobiera jego treść i przekazuje ją do **LiteLLM** w celu inteligentnej analizy.
    b. Model LLM tworzy **kompletne mapowanie** dla wszystkich kluczowych pól (tytuł, link, data publikacji, opis, autor, obrazek) oraz precyzyjnie **wykrywa główny język** treści.
    c. Worker tworzy w bazie danych nowy obiekt `SuggestedFeed`, powiązany z nadrzędną sugestią, zapisując w nim URL kanału, jego tytuł, **wykryty język** oraz kompletne, **zmapowane przez LLM mapowanie pól**.
4.  Po przetworzeniu wszystkich znalezionych kanałów, status nadrzędnego obiektu `SourceSuggestion` jest aktualizowany na `processed` (jeśli znaleziono choć jeden poprawny kanał) lub `not_found`.

### Krok 3: Moderacja i Kontrolowana Aktywacja przez Administratora
1.  Administrator w panelu administracyjnym widzi listę przetworzonych sugestii. W szczegółach każdej z nich znajduje listę znalezionych i zweryfikowanych obiektów `SuggestedFeed`.
2.  Administrator klika przycisk "Utwórz Źródła", co przenosi go do dedykowanego, wieloetapowego formularza.
3.  W formularzu administrator:
    a. Widzi listę wszystkich poprawnych kanałów (`status='valid'`) znalezionych dla danej domeny.
    b. **Podejmuje decyzję**, które z nich chce faktycznie aktywować (domyślnie wszystkie są zaznaczone).
    c. **Może edytować** proponowane nazwy dla każdego nowego źródła oraz zweryfikować poprawność mapowania pól.
4.  Po zatwierdzeniu formularza, system:
    a. W ramach jednej transakcji bazodanowej tworzy nowe, aktywne obiekty `Source` tylko dla tych kanałów, które administrator zaznaczył.
    b. Usuwa oryginalny obiekt `SourceSuggestion` wraz ze wszystkimi powiązanymi z nim obiektami `SuggestedFeed`, kończąc cykl życia sugestii.

### Opcjonalnie: Odrzucenie i Blokada
*   Na każdym etapie (przed lub po weryfikacji) administrator może użyć przycisku "Odrzuć i Zablokuj".
*   Akcja ta powoduje dodanie domeny do osobnej tabeli `BlockedDomain`, co uniemożliwia jej ponowne zasugerowanie w przyszłości, a następnie usuwa sugestię z systemu.