from django.db import models
from django.conf import settings
from django.utils import timezone

class SourceSuggestion(models.Model):
    """
    Reprezentuje pojedynczą sugestię nowej domeny do zindeksowania.
    Jest to główny obiekt w procesie weryfikacji.
    """
    STATUS_CHOICES = [
        ('pending', 'Oczekująca'),
        ('processing', 'W trakcie przetwarzania'),
        ('processed', 'Przetworzona'),
        ('not_found', 'Nie znaleziono RSS'),
        ('error', 'Błąd krytyczny'),
    ]

    domain = models.CharField(max_length=255)
    rss_url = models.URLField(max_length=2048, null=True, blank=True, help_text="Opcjonalny URL podany przez użytkownika")
    user_notes = models.TextField(null=True, blank=True, verbose_name="Notatki użytkownika")
    notes = models.TextField(blank=True, verbose_name="Notatki systemowe", help_text="Wewnętrzne notatki, np. o błędach krytycznych.")

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)

    # Pola śledzące proces
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='processed_suggestions')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.domain} ({self.get_status_display()})"

    class Meta:
        verbose_name = "Sugestia źródła"
        verbose_name_plural = "Sugestie źródeł"
        ordering = ['-created_at']


class SuggestedFeed(models.Model):
    """
    Reprezentuje pojedynczy kanał RSS znaleziony w ramach weryfikacji `SourceSuggestion`.
    Przechowuje wyniki walidacji dla tego konkretnego kanału.
    """
    STATUS_CHOICES = [
        ('pending', 'Oczekujące'),
        ('in_progress', 'W trakcie walidacji'),
        ('valid', 'Ważny'),
        ('invalid', 'Nieważny'),
        ('error', 'Błąd'),
        ('duplicate', 'Duplikat'),
    ]

    suggestion = models.ForeignKey(SourceSuggestion, on_delete=models.CASCADE, related_name='feeds')
    url = models.URLField(max_length=2048)
    title = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    error_message = models.TextField(blank=True)
    language = models.CharField(max_length=10, blank=True, help_text="Wykryty język (kod ISO 639-1)")


    # Przechowuje JSON z mapowaniem pól zidentyfikowanym przez LLM
    field_mappings = models.JSONField(null=True, blank=True, help_text="Zmapowane przez LLM pola dla tego kanału")

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title or self.url} ({self.get_status_display()})"
    
    class Meta:
        verbose_name = "Zasugerowany kanał"
        verbose_name_plural = "Zasugerowane kanały"
        ordering = ['-created_at']


class BlockedDomain(models.Model):
    """
    Przechowuje listę domen, które zostały permanentnie zablokowane
    i nie mogą być ponownie dodane jako sugestie.
    """
    domain = models.CharField(max_length=255, unique=True)
    reason = models.TextField(blank=True)
    blocked_at = models.DateTimeField(default=timezone.now)
    blocked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='blocked_domains')

    def __str__(self):
        return f"Zablokowana: {self.domain}"

    class Meta:
        verbose_name = "Zablokowana domena"
        verbose_name_plural = "Zablokowane domeny"
        ordering = ['-blocked_at']