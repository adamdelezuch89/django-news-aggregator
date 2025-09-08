from rest_framework import serializers
from urllib.parse import urlparse
from .models import SourceSuggestion, BlockedDomain

class SourceSuggestionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SourceSuggestion
        fields = ['domain', 'user_notes', 'rss_url']
        extra_kwargs = {
            'user_notes': {'required': False, 'allow_blank': True},
            'rss_url': {'required': False, 'allow_blank': True}
        }

    def validate_domain(self, value):
        """
        Validate that the domain is not blank and not blocked.
        """
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        
        clean_domain = value.lower().strip()
        if BlockedDomain.objects.filter(domain=clean_domain).exists():
            raise serializers.ValidationError(f"Domain '{clean_domain}' is blocked and cannot be suggested.")
        return clean_domain

    def validate_rss_url(self, value):
        """
        Validate rss_url URL if provided.
        """
        if value:
            try:
                parsed = urlparse(value)
                if not parsed.scheme or not parsed.netloc:
                    raise serializers.ValidationError("Invalid URL format.")
            except Exception:
                raise serializers.ValidationError("Invalid URL format.")
        return value

    def validate(self, attrs):
        """
        Check if a suggestion for this domain already exists and is not in a final error state.
        """
        domain = attrs.get('domain')
        # A user can re-suggest a domain if the previous attempt resulted in 'not_found' or 'error'
        existing_suggestion = SourceSuggestion.objects.filter(
            domain=domain,
            status__in=['pending', 'processing', 'processed']
        ).first()

        if existing_suggestion:
            raise serializers.ValidationError({
                'domain': f"A suggestion for domain '{domain}' is already being processed with status '{existing_suggestion.get_status_display()}'."
            })

        return attrs