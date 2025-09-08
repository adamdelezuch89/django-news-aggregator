from rest_framework import serializers
from .models import Source

class SourceSerializer(serializers.ModelSerializer):
    """
    Serializer for the Source model, providing a read-only representation
    that matches the API documentation for listing available sources.
    """
    class Meta:
        model = Source
        fields = [
            'id',
            'name',
            'url',
            'icon_url',
            'source_type',
            'language',
        ]
        read_only_fields = fields