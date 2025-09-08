from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .models import SourceSuggestion
from .serializers import SourceSuggestionCreateSerializer


class SourceSuggestionCreateView(generics.CreateAPIView):
    """
    Create a new source suggestion.
    
    Any client with a valid API key can suggest new domains to be added as news sources.
    The suggestion will be processed by administrators.
    """
    queryset = SourceSuggestion.objects.all()
    serializer_class = SourceSuggestionCreateSerializer
    # Authentication would be handled by a dedicated class or middleware checking API keys.
    permission_classes = [AllowAny] 
    
    def create(self, request, *args, **kwargs):
        """Override create to provide a structured response matching the documentation."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        
        instance = serializer.instance
        response_data = {
            "id": instance.id,
            "domain": instance.domain,
            "status": instance.status,
            "user_notes": instance.user_notes
        }
        
        return Response(response_data, status=status.HTTP_201_CREATED, headers=headers)