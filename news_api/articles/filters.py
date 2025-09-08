from django.db.models import Q
from django_filters import rest_framework as filters
from .models import Article

class ArticleFilter(filters.FilterSet):
    """
    FilterSet for the Article model to enable advanced filtering options
    on the list endpoint, as specified in the API documentation.
    """
    from_date = filters.DateTimeFilter(field_name="original_publication_date", lookup_expr='gte')
    to_date = filters.DateTimeFilter(field_name="original_publication_date", lookup_expr='lte')
    language = filters.CharFilter(field_name="source__language")
    
    # POPRAWKA: Zmieniono metodę filtrowania na wydajniejszą i bezpieczniejszą.
    # Zamiast nieprecyzyjnego `icontains` na pełnym URL-u, filtr używa
    # dokładnego dopasowania do nowego, indeksowanego pola `source__domain`.
    domains = filters.CharFilter(method='filter_by_domains_list')

    class Meta:
        model = Article
        fields = ['source_id', 'from_date', 'to_date', 'language', 'domains']

    def filter_by_domains_list(self, queryset, name, value):
        """
        Filters the queryset by a comma-separated list of domains
        using an exact match on the source's dedicated domain field.
        """
        if not value:
            return queryset
        
        domain_list = [domain.strip() for domain in value.split(',') if domain.strip()]
        if not domain_list:
            return queryset
            
        return queryset.filter(source__domain__in=domain_list)