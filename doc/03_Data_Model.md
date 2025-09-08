# 3. Model Danych

## 3.1 Filozofia Projektu

1.  **Jawne Śledzenie Stanu:** Wprowadzenie pola `last_checked_at` w modelu `Source` jest kluczową decyzją architektoniczną, która pozwala na monitorowanie procesu pobierania danych. Model `Article` celowo nie posiada statusu, co upraszcza logikę zapisu – każdy artykuł jest zapisywany w jednym, atomowym kroku.
2.  **Abstrakcja Źródła Danych:** Model `Source` został celowo zaprojektowany w sposób elastyczny, aby obsługiwać różne typy źródeł (np. kanały RSS, zewnętrzne API). Zastosowanie pola `source_type` oraz `config` (JSON) pozwala na przechowywanie specyficznej konfiguracji dla każdego typu bez konieczności modyfikacji schematu bazy danych. Takie podejście gwarantuje skalowalność i łatwość dodawania nowych rodzajów źródeł w przyszłości.
3.  **Zgodność z Prawem Autorskim:** System kategorycznie nie przechowuje oryginalnych treści artykułów, a jedynie wyekstrahowane metadane i linki.
4.  **Rozdzielenie Procesu Sugestii:** Proces weryfikacji sugestii został celowo rozbity na trzy odrębne modele. `SourceSuggestion` reprezentuje zgłoszenie domeny. `SuggestedFeed` przechowuje wynik analizy każdego pojedynczego kanału RSS znalezionego dla tej domeny. `BlockedDomain` tworzy trwałą, niezależną listę zablokowanych domen. Taka struktura zapewnia precyzyjny wgląd w proces weryfikacji i gwarantuje, że niechciane domeny nie zostaną ponownie zgłoszone.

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
| `config` | `JSONField` | Konfiguracja specyficzna dla typu źródła. Dla typu 'RSS' przechowuje URL kanału oraz kompletne mapowanie pól zidentyfikowane przez LLM, np. `{"rss_url": "...", "field_mappings": {"title": "title", "link": "link", "publication_date": "pubDate", "description": "description", "author": "dc:creator", "image_url": null}}`. Dla typu 'NEWS_API' przechowuje np. `{"api_key": "..."}`. |
| `language` | `CharField(10)` | Język źródła (np. 'pl', 'en'), wykryty przez LLM w procesie weryfikacji sugestii. Pole obowiązkowe. |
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

### Tabela: `suggestions_sourcesuggestion` (Sugestia Źródła)
*   **Opis:** Główny obiekt reprezentujący zgłoszenie nowej domeny do weryfikacji.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `domain` | `CharField(255)` | Sugerowana domena. |
| `rss_url` | `URLField(max_length=2048)` (nullable) | Opcjonalny, bezpośredni URL do kanału RSS podany przez użytkownika. |
| `user_notes` | `TextField` (nullable) | Opcjonalne notatki od użytkownika. |
| `notes` | `TextField` (nullable) | Wewnętrzne notatki systemowe, np. o błędach krytycznych w procesie weryfikacji. |
| `status` | `CharField(20)` | Status weryfikacji ('pending', 'processing', 'processed', 'error', 'not_found'). |
| `processed_by_id` | `ForeignKey` (nullable) | Użytkownik, który zainicjował proces. |
| `created_at` | `DateTimeField` | Znacznik czasu utworzenia. |
| `updated_at` | `DateTimeField` | Znacznik czasu ostatniej modyfikacji. |

### Tabela: `suggestions_suggestedfeed` (Zasugerowany Kanał)
*   **Opis:** Reprezentuje pojedynczy kanał RSS znaleziony i zweryfikowany w ramach `SourceSuggestion`.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `suggestion_id` | `ForeignKey` | Klucz obcy do `suggestions_sourcesuggestion`. |
| `url` | `URLField(max_length=2048)` | URL znalezionego kanału RSS. |
| `title` | `CharField(255)` (nullable) | Tytuł kanału pobrany z jego treści. |
| `status` | `CharField(20)` | Status walidacji ('pending', 'in_progress', 'valid', 'invalid', 'error', 'duplicate'). |
| `language` | `CharField(10)` (nullable) | Wykryty przez LLM język kanału (np. 'pl', 'en'). |
| `error_message` | `TextField` (nullable) | Komunikat błędu, jeśli walidacja się nie powiodła. |
| `field_mappings` | `JSONField` (nullable) | Kompletna struktura JSON z mapowaniem wszystkich kluczowych pól (tytuł, link, data itd.) zidentyfikowana przez LLM. |
| `created_at` | `DateTimeField` | Znacznik czasu utworzenia. |

### Tabela: `suggestions_blockedomain` (Zablokowana Domena)
*   **Opis:** Przechowuje listę domen, które są permanentnie zablokowane.

| Nazwa Kolumny | Typ Danych | Opis |
| :--- | :--- | :--- |
| `id` | `BigAutoField` | Klucz główny. |
| `domain` | `CharField(255)` | Unikalna, zablokowana domena. |
| `reason` | `TextField` (nullable) | Powód blokady. |
| `blocked_at` | `DateTimeField` | Znacznik czasu blokady. |
| `blocked_by_id` | `ForeignKey` (nullable) | Użytkownik, który dokonał blokady. |

## 3.3 Diagram Relacji (ERD)

``mermaid
erDiagram
    Source ||--o{ Article : "zawiera"
    
    SourceSuggestion ||--o{ SuggestedFeed : "ma zweryfikowane"

    Source {
        string name
        string url
        string source_type
        json config
        string language
    }

    Article {
        int source_id FK
        string original_url
        datetime original_publication_date
        string original_title
    }

    SourceSuggestion {
        string domain
        string status
        datetime created_at
    }

    SuggestedFeed {
        int suggestion_id FK
        string url
        string title
        string status
        string language
        json field_mappings
    }

    BlockedDomain {
        string domain
        string reason
        datetime blocked_at
    }
``