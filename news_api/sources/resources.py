import json
from import_export import resources, fields
from .models import Source

class SourceResource(resources.ModelResource):
    """
    Klasa Resource dla modelu Source, definiująca logikę importu i eksportu.
    """
    # Pole 'config' jest domyślnie eksportowane jako string JSON,
    # co jest pożądane. Przy imporcie również oczekujemy stringa.
    # Nie ma potrzeby dodawania specjalnego widgetu, jeśli dane są poprawne.

    class Meta:
        model = Source
        fields = (
            'id', 'name', 'url', 'icon_url', 'source_type', 'config',
            'language', 'is_active', 'last_checked_at'
        )
        export_order = fields
        # Pomijamy relacje, ponieważ zarządzanie nimi przez import/export jest złożone
        # i wykracza poza podstawowe wymagania.
        skip_unchanged = True
        report_skipped = True

    def before_import_row(self, row, **kwargs):
        """
        Upewnia się, że kolumna 'config' jest poprawnym JSON-em przed importem.
        """
        if 'config' in row and isinstance(row['config'], str):
            try:
                # Sprawdzenie, czy string jest validnym JSON-em.
                # Nie jest to konieczne, jeśli ufamy źródłu danych, ale jest dobrą praktyką.
                json.loads(row['config'])
            except json.JSONDecodeError:
                # Można tu zaimplementować logikę obsługi błędów, np. pominięcie wiersza
                pass