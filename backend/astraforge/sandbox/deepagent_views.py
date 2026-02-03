"""DeepAgent conversation views - wrapper around SandboxSession."""

from __future__ import annotations

from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action

from astraforge.sandbox.models import SandboxSession
from astraforge.sandbox.serializers import (
    SandboxSessionSerializer,
    SandboxSessionCreateSerializer,
)


class DeepAgentConversationViewSet(viewsets.ModelViewSet):
    """ViewSet for DeepAgent conversations (wrapper around SandboxSession)."""
    
    queryset = SandboxSession.objects.all()
    serializer_class = SandboxSessionSerializer
    
    def get_serializer_class(self):
        """Use create serializer for POST requests."""
        if self.action == 'create':
            return SandboxSessionCreateSerializer
        return SandboxSessionSerializer
    
    def create(self, request, *args, **kwargs):
        """Create a new DeepAgent conversation."""
        # Extract metadata from request (frontend sends { metadata: { llm: {...} } })
        request_metadata = request.data.get('metadata', {})
        llm_config = request_metadata.get('llm', {})
        
        # Build sandbox session data
        data = {
            'metadata': {
                'type': 'deepagent',
                'llm': {
                    'provider': llm_config.get('provider', 'ollama'),
                    'model': llm_config.get('model', 'mistralai/devstral-2512'),
                    'reasoning_effort': llm_config.get('reasoning_effort', 'high'),
                    'reasoning_check': llm_config.get('reasoning_check', True),
                }
            }
        }
        
        # Only add workspace_uid if explicitly provided
        if 'workspace_uid' in request.data and request.data['workspace_uid']:
            data['workspace_uid'] = request.data['workspace_uid']
        
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        
        # Return with full serializer and conversation format
        output_serializer = SandboxSessionSerializer(serializer.instance)
        response_data = {
            'conversation_id': str(serializer.instance.id),
            'sandbox_session_id': str(serializer.instance.id),
            'status': serializer.instance.status,
            **output_serializer.data
        }
        headers = self.get_success_headers(response_data)
        return Response(response_data, status=status.HTTP_201_CREATED, headers=headers)
    
    @action(detail=True, methods=['post'])
    def messages(self, request, pk=None):
        """Send a message to the conversation."""
        conversation = self.get_object()
        # TODO: Implement message handling
        return Response({'status': 'message received'}, status=status.HTTP_200_OK)
