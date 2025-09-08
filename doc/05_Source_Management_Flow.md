# 5. Przepływ Danych: Zarządzanie Źródłami

Niniejszy dokument opisuje pełny cykl życia źródła w aplikacji, od propozycji przesłanej przez API po jego aktywację.

## 5.1 Filozofia Projektu i Uzasadnienie Architektoniczne

Proces zarządzania źródłami został wyizolowany do dedykowanego modułu (`suggestions`), aby zapewnić separację odpowiedzialności (Separation of Concerns).

*   **Uzasadnienie:** Takie podejście gwarantuje, że główna logika systemu operuje wyłącznie na zweryfikowanych i poprawnych danych. Cały proces walidacji, moderacji i obsługi potencjalnie błędnych danych wejściowych jest hermetycznie zamknięty. Dzięki temu główny model `sources.Source` nigdy nie przechowuje niezweryfikowanych informacji, co zwiększa stabilność i niezawodność całego systemu.
*   **Rozróżnienie typów źródeł:** Należy podkreślić, że przepływ opisany poniżej dotyczy przede wszystkim **sugestii źródeł opartych o domeny**, gdzie celem jest automatyczne odkrycie publicznie dostępnych kanałów RSS. Źródła typu API, ze względu na ich zróżnicowaną naturę (wymagającą np. kluczy autoryzacyjnych, specyficznych parametrów), są konfigurowane w systemie bezpośrednio przez administratora z pominięciem publicznego mechanizmu sugestii.

## 5.2 Szczegółowy Przepływ

### Krok 1: Przesłanie Sugestii przez API
1.  Klient wysyła zapytanie `POST` na endpoint `/api/v1/suggestions/`, podając domenę (`domain`), opcjonalnie link do kanału RSS (`rss_url`) oraz opcjonalne notatki (`user_notes`).
2.  API Django waliduje poprawność danych.
3.  Jeśli walidacja przejdzie pomyślnie, system tworzy nowy rekord `Suggestion` w bazie danych ze statusem `pending`.

### Krok 2: Weryfikacja w Tle (Zadanie Celery na żądanie)
1.  Proces weryfikacji **nie jest uruchamiany automatycznie**. Administrator inicjuje go manualnie z panelu administracyjnego dla wybranej sugestii. Powoduje to uruchomienie zadania Celery `verify_suggestion(suggestion_id)`.
2.  Worker Celery sprawdza, czy w sugestii podano `rss_url`.
    *   **Jeśli `rss_url` jest podany:** Worker używa go bezpośrednio.
    *   **Jeśli `rss_url` jest pusty:** Worker zleca usłudze **Browserless** pobranie i sparsowanie strony głównej domeny (`domain`) w poszukiwaniu linków do kanałów RSS.
3.  Dla każdego znalezionego (lub podanego) kanału, worker pobiera jego surową treść XML i **przekazuje ją do LiteLLM** z zadaniem inteligentnej analizy.
    *   **Uzasadnienie użycia LLM:** Jest to domyślna metoda analizy, zapewniająca maksymalną elastyczność w obsłudze niestandardowych formatów RSS.
4.  Model LLM ma za zadanie zidentyfikować:
    *   **Mapowania pól:** Ścieżki dostępu do tytułu (`original_title`) i linku (`original_url`) (obowiązkowe) oraz opcjonalnie do opisu, daty, autora i obrazka.
    *   **Język:** Główny język treści kanału. Jeśli LLM nie jest w stanie go jednoznacznie określić, proces weryfikacji kończy się błędem.
5.  Wyniki (zmapowana struktura pól oraz wykryty język) są zapisywane w rekordzie `Suggestion`, a jego status jest aktualizowany na `processed` lub `error`.

### Krok 3: Moderacja i Aktywacja przez Administratora
1.  Administrator w panelu administracyjnym przegląda listę przetworzonych sugestii.
2.  Widzi zmapowaną przez LLM strukturę pól oraz wykryty język dla dostarczonego (lub znalezionego) kanału RSS.
3.  Podejmuje jedną z dwóch decyzji:
    a. **Akceptuj:** Administrator weryfikuje poprawność mapowania i akceptuje sugestię. Powoduje to utworzenie nowego, aktywnego obiektu `Source`, uzupełniając go o dane takie jak `url` (domena) i `icon_url`. W polu `config` zapisywany jest zarówno URL kanału RSS, jak i JSON z mapowaniem pól, a w polu `language` zapisywany jest wykryty język. Oryginalna sugestia jest usuwana.
    b. **Odrzuć:** Sugestia jest usuwana z systemu.