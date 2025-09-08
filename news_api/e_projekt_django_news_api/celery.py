# news_api/e_projekt_django_news_api/celery.py

import os
from celery import Celery
from celery.signals import setup_logging

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'e_projekt_django_news_api.settings')

app = Celery('e_projekt_django_news_api')

@setup_logging.connect
def on_setup_logging(**kwargs):
    """
    Ta funkcja blokuje domyślną konfigurację logowania Celery.

    Dzięki temu konfiguracja zdefiniowana w `settings.py` Django staje się
    jedynym i ostatecznym źródłem ustawień logowania dla całej aplikacji,
    w tym dla workerów Celery.
    """
    pass

app.config_from_object('django.conf:settings', namespace='CELERY')

app.autodiscover_tasks()