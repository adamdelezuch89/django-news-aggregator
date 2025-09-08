from django.urls import path
from .views import SourceListView

app_name = 'sources'

urlpatterns = [
    path('', SourceListView.as_view(), name='source-list'),
]