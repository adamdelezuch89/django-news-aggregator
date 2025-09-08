from django.urls import path
from .views import SourceSuggestionCreateView

app_name = 'suggestions'

urlpatterns = [
    path('', SourceSuggestionCreateView.as_view(), name='suggestion-create'),
]