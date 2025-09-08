from rest_framework import serializers
from .models import Article
from sources.models import Source

class SourceNestedSerializer(serializers.ModelSerializer):
    """
    A simplified, read-only serializer for nested Source representation.
    """
    class Meta:
        model = Source
        fields = ['id', 'name']
        read_only_fields = fields


class ArticleSerializer(serializers.ModelSerializer):
    """
    Serializer for the Article model, providing a representation that matches
    the API documentation.
    """
    source = SourceNestedSerializer(read_only=True)

    class Meta:
        model = Article
        fields = [
            'id',
            'original_title',
            'original_description',
            'content_snippet',
            'author',
            'image_url',
            'original_publication_date',
            'original_url',
            'source',
        ]
        read_only_fields = fields