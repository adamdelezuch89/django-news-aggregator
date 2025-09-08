from rest_framework import generics
from rest_framework.filters import OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend
from .models import Article
from .serializers import ArticleSerializer
from .filters import ArticleFilter


class ArticleListView(generics.ListAPIView):
    """
    Provides a paginated list of articles, with support for advanced
    filtering and sorting as defined in the API documentation.
    """
    queryset = Article.objects.select_related('source').all()
    serializer_class = ArticleSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = ArticleFilter

    # Note: Default ordering is handled by the model's Meta class.
    # The OrderingFilter by default uses the 'ordering' query parameter.
    # To match the documentation's `sortBy`, we override get_queryset.
    
    def get_queryset(self):
        """
        Overrides the default queryset to handle the 'sortBy' query parameter
        as specified in the documentation, mapping it to DRF's ordering mechanism.
        """
        queryset = super().get_queryset()
        
        sort_by = self.request.query_params.get('sortBy', 'publishedAt_desc')
        
        if sort_by == 'publishedAt_asc':
            return queryset.order_by('original_publication_date')
        # Default to descending order for 'publishedAt_desc' or any other value
        else:
            return queryset.order_by('-original_publication_date')