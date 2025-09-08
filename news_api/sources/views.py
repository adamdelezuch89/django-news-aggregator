from rest_framework import generics
from rest_framework.filters import SearchFilter
from .models import Source
from .serializers import SourceSerializer


class SourceListView(generics.ListAPIView):
    """
    Provides a paginated list of active sources, with support for searching
    by name, as defined in the API documentation.
    """
    queryset = Source.objects.filter(is_active=True).order_by('name')
    serializer_class = SourceSerializer
    filter_backends = [SearchFilter]
    search_fields = ['name']