# 1. Przegląd Projektu: Silnik Agregacji Newsów

## 1.1 Wprowadzenie

Niniejszy dokument stanowi ogólny przegląd projektu "Silnik Agregacji Newsów". Celem jest stworzenie wyspecjalizowanej usługi, która agreguje wiadomości z różnych źródeł (kanałów RSS, zewnętrznych API), **mapuje ich kluczowe metadane do ujednoliconego formatu**, a następnie udostępnia je w ustrukturyzowanej formie poprzez API.

System został zaprojektowany z myślą o maksymalnej automatyzacji, odporności na błędy i dostarczaniu deweloperom prostego, niezawodnego strumienia danych z kanałów informacyjnych. Usługa celowo pomija personalizację czy zarządzanie użytkownikami końcowymi.

## 1.2 Główne Koncepcje

*   **Artykuł (Article):** Rekord w bazie danych reprezentujący zewnętrzną wiadomość. **System nigdy nie przechowuje oryginalnej, pełnej treści artykułu.** Każdy unikalny artykuł (identyfikowany przez URL) jest zapisywany w systemie raz, co zapewnia deduplikację danych. Przechowywane są:
    *   Link (URL) do oryginalnego artykułu.
    *   Oryginalna data publikacji.
    *   **Metadane pobrane bezpośrednio ze źródła (kanału RSS lub odpowiedzi API):**
        *   **Tytuł oryginalny:** Tytuł pobrany bezpośrednio ze źródła.
        *   **Streszczenie/Opis oryginalny:** Opis lub zajawka pobrana ze źródła.
        *   **Fragment treści:** Krótki fragment oryginalnej treści artykułu.
        *   **Autor:** Wyekstrahowane imię i nazwisko autora, jeśli dostępne.
        *   **URL do obrazka:** Link do głównego obrazka artykułu.

*   **Źródło (Source):** Portal informacyjny lub dostawca danych (np. API), z którego pobierane są artykuły. Każde źródło posiada typ, konfigurację (np. URL kanału RSS lub dane dostępowe do API), główny URL domeny, link do ikony oraz język.

*   **Sugestia (SourceSuggestion):** Propozycja nowego źródła (domeny) przesłana przez API. Każda sugestia podlega asynchronicznemu procesowi weryfikacji, w ramach którego system próbuje odnaleźć jeden lub więcej kanałów RSS (`SuggestedFeed`). Wyniki tej weryfikacji, wraz ze zmapowaną przez LLM strukturą pól (tytuł, link, data publikacji itp.) i wykrytym językiem, są prezentowane administratorowi w dedykowanym interfejsie.

## 1.3 Główne Przepływy Danych

Poniżej przedstawiono dwa najważniejsze procesy w systemie.

### 1.3.1 Cykl Pobierania Nowego Artykułu (Ingestion Flow)
Ten przepływ został zaprojektowany z myślą o maksymalnej prostocie i wydajności. Cały proces jest jednoetapowy.

1.  **Cykliczne sprawdzanie:** Zautomatyzowany proces (Scheduler) regularnie uruchamia zadania sprawdzania wszystkich aktywnych w systemie źródeł.
2.  **Pobieranie i Deduplikacja:** Worker pobiera dane ze źródła (np. z kanału RSS lub poprzez zbiorcze zapytanie do zewnętrznego API). Dla każdego otrzymanego wpisu, system sprawdza, czy artykuł o danym adresie URL (`original_url`) już istnieje w bazie danych.
3.  **Natychmiastowy Zapis:** Jeśli artykuł jest nowy, system **natychmiast tworzy kompletny rekord `Artykułu` w bazie danych**, zapisując wszystkie metadane (tytuł, opis, data publikacji itp.) dostępne bezpośrednio w kanale źródłowym. Nie ma tu dodatkowego etapu wzbogacania danych.

### 1.3.2 Cykl Zarządzania Nowym Źródłem (Source Management Flow)
Ten proces pozwala na kontrolowane dodawanie nowych źródeł do systemu.

1.  **Żądanie API:** Zewnętrzny system wysyła sugestię, podając domenę i opcjonalnie bezpośredni URL do kanału RSS.
2.  **Weryfikacja na żądanie:** Administrator, za pomocą panelu administracyjnego, uruchamia asynchroniczne zadanie weryfikacji. System analizuje podaną domenę w poszukiwaniu kanałów RSS i dla każdego znalezionego kanału używa LLM do analizy jego struktury i języka.
3.  **Aktywacja:** Administrator w dedykowanym interfejsie przegląda listę zweryfikowanych kanałów RSS dla danej sugestii. Następnie wybiera, które z nich chce aktywować, może dostosować ich nazwy i jednym kliknięciem tworzy z nich nowe, aktywne obiekty `Source`.

## 1.4 Planowany Rozwój (Future Improvements)

Poniższa lista przedstawia kluczowe funkcjonalności i ulepszenia, które są planowane w przyszłych wersjach systemu. Mają one na celu dalsze zwiększenie elastyczności i wartości dostarczanych danych.

*   **Zaawansowane filtrowanie i wyszukiwanie w API:**
    *   **Wyszukiwanie po słowach kluczowych (`keywords`):** Wprowadzenie możliwości przeszukiwania tytułów i opisów artykułów w celu znalezienia treści na konkretny temat.
    *   **Filtrowanie po kategoriach (`categories`):** Dodanie mechanizmu kategoryzacji artykułów (np. `sport`, `technologia`, `biznes`) i umożliwienie filtrowania po tych kategoriach.

*   **Wzbogacanie metadanych o kategorie:** Rozbudowa procesu przetwarzania artykułów (Ingestion Flow) o etap automatycznego przypisywania kategorii do treści, co jest warunkiem koniecznym dla powyższej funkcji filtrowania.

*   **Wprowadzenie limitów zapytań (Rate Limiting):** Implementacja mechanizmu ograniczającego liczbę zapytań do API na klienta w danym przedziale czasowym. Jest to standardowa praktyka mająca na celu zapewnienie stabilności i bezpieczeństwa infrastruktury oraz ochronę przed nadużyciami.

*   **Wsparcie dla protokołu WebSub (Push Notifications):** Obecny system działa w oparciu o cykliczne odpytywanie źródeł (polling), co generuje stałe obciążenie i wprowadza opóźnienia w dostarczaniu artykułów. Implementacja wsparcia dla protokołu WebSub (wcześniej PubSubHubbub) pozwoli na przejście z modelu "pull" na "push", gdzie źródła mogłyby aktywnie powiadamiać nasz system o nowych publikacjach w czasie rzeczywistym. Zapewni to natychmiastowe otrzymywanie danych i drastycznie zmniejszy obciążenie infrastruktury, pozwalając na skalowanie systemu do znacznie większej liczby źródeł.

*   **Priorytetyzacja Źródeł (`priority`):** Wprowadzenie pola `priority` dla każdego źródła, co pozwoli na ocenę jego wartości i wiarygodności. Umożliwi to klientom API np. filtrowanie wiadomości tylko z najbardziej zaufanych portali.

*   **Rozbudowane opcje sortowania:** Dodanie możliwości sortowania artykułów według dodatkowych kryteriów, takich jak "popularność", co wymagałoby wprowadzenia mechanizmów śledzących.

*   **Wzbogacanie metadanych z użyciem AI:** Wprowadzenie zaawansowanych funkcji analitycznych opartych na modelach językowych w celu dalszego zwiększenia wartości danych.
    *   **Analiza sentymentu (`sentiment`):** Automatyczne oznaczanie artykułów jako pozytywne, negatywne lub neutralne. Umożliwi to klientom monitorowanie wizerunku marki czy analizę reakcji rynkowych.
    *   **Automatyczne tagowanie (`ai_tags`):** Przypisywanie szczegółowych tagów identyfikujących kluczowe tematy w artykule, co pozwoli na jeszcze bardziej precyzyjne filtrowanie.
    *   **Rozpoznawanie encji (`entities`):** Ekstrakcja i oznaczanie nazw własnych (osób, organizacji, lokalizacji), co otworzy drogę do zaawansowanych analiz i tworzenia powiązań między wiadomościami.

*   **Paginacja oparta na kursorze:** Wprowadzenie alternatywnego mechanizmu paginacji (obok istniejącego `page`/`page_size`), który używa tokena (`nextPage`) do pobierania kolejnej partii wyników. Zapewnia to większą stabilność i spójność danych w dynamicznie zmieniających się zbiorach.