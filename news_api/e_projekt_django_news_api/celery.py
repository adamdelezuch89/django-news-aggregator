import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'e_projekt_django_news_api.settings')
app = Celery('e_projekt_django_news_api')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()