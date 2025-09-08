# 4. Przepływ Danych: Pobieranie Artykułów

Niniejszy dokument opisuje kluczowy, jednoetapowy proces automatycznego pobierania i zapisywania informacji o nowych artykułach.

## 4.1 Filozofia Projektu

Proces został zaprojektowany z myślą o **maksymalnej prostocie i szybkości**. Odeszliśmy od wieloetapowego przetwarzania na rzecz jednoetapowego, atomowego zapisu.

*   **Uzasadnienie:** Wszystkie niezbędne metadane są pozyskiwane bezpośrednio ze źródła (kanału RSS lub odpowiedzi API) w momencie pobierania. Eliminuje to potrzebę dodatkowego, kosztownego procesu ekstrakcji danych z docelowych stron HTML, co znacząco redukuje złożoność, koszty infrastruktury (brak intensywnego użycia Browserless) i podatność na błędy sieciowe. Kluczowym elementem procesu jest deduplikacja, która zapewnia integralność danych.

### 4.1.1 Bezpieczeństwo Procesu (Hardening)

Kluczowym, niejawnym założeniem tego przepływu jest **bezpieczeństwo**. Ponieważ system regularnie komunikuje się z setkami zewnętrznych, potencjalnie niezaufanych serwerów, każda operacja sieciowa jest traktowana jako operacja podwyższonego ryzyka.

*   **Uzasadnienie:** Bezpośrednie wykonywanie zapytań do adresów URL zapisanych w bazie danych stwarza krytyczne luki bezpieczeństwa, takie jak **Server-Side Request Forgery (SSRF)**, umożliwiające skanowanie wewnętrznej infrastruktury, oraz **Denial of Service (DoS)**, gdzie złośliwy serwer może zablokować zasoby aplikacji poprzez wysłanie zbyt dużej odpowiedzi lub brak odpowiedzi. Aby temu zapobiec, **każde wychodzące zapytanie HTTP w procesie pobierania przechodzi przez scentralizowaną warstwę walidacji**. Warstwa ta weryfikuje, czy docelowy adres IP jest publiczny, oraz narzuca ścisłe limity czasu odpowiedzi i maksymalnego rozmiaru pobieranych danych. Taka architektura zapewnia, że proces pobierania jest nie tylko wydajny, ale przede wszystkim odporny na ataki sieciowe.

## 4.2 Szczegółowy Przepływ

### Jednoetapowe Odkrywanie i Zapis
1.  **Uruchomienie przez Scheduler:** Proces jest inicjowany cyklicznie przez **Celery Beat**, który tworzy zadania dla aktywnych źródeł.
2.  **Pobranie i Parsowanie Danych:** Worker **Celery** pobiera dane z konkretnego źródła.
    *   **Dla źródeł RSS:** Parsuje plik XML zgodnie z mapowaniem pól zapisanym w `Source.config`.
    *   **Dla źródeł API:** Wykonuje zapytanie do zewnętrznego API. W przypadku odpowiedzi zawierającej artykuły z wielu domen, worker jest odpowiedzialny za ich poprawne przyporządkowanie do istniejących w systemie obiektów `Source`.
3.  **Deduplikacja i Zapis:** Dla każdego pozyskanego wpisu (artykułu), worker wykonuje następujące kroki:
    a. **Sprawdzenie Unikalności:** Wykonuje zapytanie do bazy **PostgreSQL**, aby sprawdzić, czy artykuł o danym `original_url` już istnieje.
    b. **Zapis (w przypadku sukcesu):** Jeśli URL nie istnieje, worker **natychmiast tworzy nowy, kompletny rekord `Article`**, zapisując w nim wszystkie metadane (tytuł, data publikacji, opis itp.) pobrane bezpośrednio ze źródła.
    c. **Pominięcie (w przypadku duplikatu):** Jeśli URL już istnieje, wpis jest ignorowany, a worker przechodzi do następnego.