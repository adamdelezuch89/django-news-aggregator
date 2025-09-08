# 3. Model Danych

## 3.1 Filozofia Projektu

1.  **Jawne Śledzenie Stanu:** Wprowadzenie pola `last_checked_at` w modelu `Source` jest kluczową decyzją architektoniczną, która pozwala na monitorowanie procesu pobierania danych. Model `Article` celowo nie posiada statusu, co upraszcza logikę zapisu – każdy artykuł jest zapisywany w jednym, atomowym kroku.
2.  **Abstrakcja Źródła Danych:** Model `Source` został celowo zaprojektowany w sposób elastyczny, aby obsługiwać różne typy źródeł (np. kanały RSS, zewnętrzne API). Zastosowanie pola `source_type` oraz `config` (JSON) pozwala na przechowywanie specyficznej konfiguracji dla każdego typu bez konieczności modyfikacji schematu bazy danych. Takie podejście gwarantuje skalowalność i łatwość dodawania nowych rodzajów źródeł w przyszłości.
3.  **Zgodność z Prawem Autorskim:** System kategorycznie nie przechowuje oryginalnych treści artykułów, a jedynie wyekstrahowane metadane i linki.

## 3.2 Schemat

### Tabela: `sources_source` (Źródło)
*   **Opis:** Reprezentuje pojedyncze źródło danych, np. kanał RSS lub konfigurację API.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `name` | `CharField(255)` | Nazwa źródła. |
| `url` | `URLField(max_length=2048)` | Główny adres URL domeny źródła. |
| `icon_url` | `URLField(max_length=2048)` (nullable) | Opcjonalny link do ikony/logo źródła. |
| `source_type` | `CharField(50)` | Typ źródła (np. 'RSS', 'NEWS_API'). Definiuje logikę pobierania danych. |
| `config` | `JSONField` | Konfiguracja specyficzna dla typu źródła. Dla typu 'RSS' przechowuje URL kanału oraz mapowanie pól zidentyfikowane przez LLM, np. `{"rss_url": "...", "field_mappings": {"link": "...", "title": "...", "pubDate": "..."}}`. Dla typu 'NEWS_API' przechowuje np. `{"api_key": "..."}`. |
| `language` | `CharField(10)` | Język źródła (np. 'pl', 'en'), wykryty przez LLM. Pole obowiązkowe. |
| `is_active` | `BooleanField` | Określa, czy źródło jest aktywnie sprawdzane. |
| `last_checked_at` | `DateTimeField` (nullable) | Znacznik czasu ostatniego sprawdzenia tego źródła. |

### Tabela: `articles_article` (Artykuł)
*   **Opis:** Centralny model aplikacji, przechowujący metadane.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `source_id` | `ForeignKey` | Klucz obcy do `sources_source`. Język artykułu jest dziedziczony po źródle. |
| `original_url` | `URLField(max_length=2048)` | Link do oryginalnego artykułu. Unikalny, służy do deduplikacji. |
| `original_publication_date` | `DateTimeField` | Data publikacji ze źródła. |
| `original_title` | `CharField(255)` | Tytuł pobrany ze źródła. |
| `author` | `CharField(255)` (nullable) | Wyekstrahowany autor artykułu. |
| `image_url` | `URLField(max_length=2048)` (nullable) | Link do głównego obrazka artykułu. |
| `original_description` | `TextField` (nullable) | Oryginalny opis/zajawka ze źródła. |
| `content_snippet` | `TextField` (nullable) | Krótki fragment oryginalnej treści. |

### Tabela: `suggestions_suggestion` (Sugestie Źródeł)
*   **Opis:** Przechowuje sugestie nowych źródeł do weryfikacji.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `domain` | `CharField(255)` | Sugerowana domena. |
| `rss_url` | `URLField(max_length=2048)` (nullable) | Opcjonalny, bezpośredni URL do kanału RSS podany przez użytkownika. |
| `user_notes` | `TextField` (nullable) | Opcjonalne notatki od użytkownika przesyłającego sugestię. |
| `status` | `CharField(20)` | Status weryfikacji ('pending', 'processing', 'processed', 'error'). |

## 3.3 Diagram Relacji (ERD)

``mermaid
erDiagram
    Source ||--o{ Article : "contains"

    Source {
        string name
        string url
        string icon_url
        string source_type
        json config
        string language
        datetime last_checked_at
    }

    Article {
        int source_id FK
        string original_url
        datetime original_publication_date
        string original_title
        string author
        string image_url
    }
``