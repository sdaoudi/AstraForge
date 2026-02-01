"""DRF serializers for DevFactory API"""

from rest_framework import serializers


class WorkflowTemplateSerializer(serializers.Serializer):
    """Serializer for workflow templates"""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(max_length=100)
    version = serializers.CharField(max_length=20)
    description = serializers.CharField(allow_blank=True)
    template_yaml = serializers.CharField()
    template_data = serializers.JSONField(read_only=True)
    is_active = serializers.BooleanField(default=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class PhaseSerializer(serializers.Serializer):
    """Serializer for pipeline phase"""

    id = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()
    agent_runtime = serializers.CharField()
    agent_model = serializers.CharField()
    started_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    outcome = serializers.JSONField(default=dict)
    artifacts = serializers.JSONField(default=dict)
    metrics = serializers.JSONField(default=dict)


class ValidationGateSerializer(serializers.Serializer):
    """Serializer for approval gate"""

    phase_id = serializers.CharField()
    status = serializers.CharField()
    action = serializers.CharField(allow_null=True)
    feedback = serializers.CharField(allow_null=True, allow_blank=True)
    requested_changes = serializers.ListField(
        child=serializers.CharField(),
        allow_null=True,
        required=False
    )
    decided_by = serializers.CharField(allow_null=True)
    decided_at = serializers.DateTimeField(allow_null=True)
    timeout_at = serializers.DateTimeField(allow_null=True)
    outputs_summary = serializers.JSONField(default=dict)


class PipelineStatusSerializer(serializers.Serializer):
    """Serializer for pipeline status"""

    workflow_template = serializers.CharField()
    workflow_version = serializers.CharField()
    validation_mode = serializers.CharField()
    current_phase_id = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    phases = PhaseSerializer(many=True)
    visited_phases = serializers.ListField(child=serializers.CharField())
    validation_gates = serializers.DictField(child=ValidationGateSerializer())


class CreatePipelineSerializer(serializers.Serializer):
    """Serializer for creating a new pipeline"""

    workflow_template = serializers.CharField()
    prompt = serializers.CharField()
    validation_mode = serializers.ChoiceField(
        choices=["yolo", "yolo_light", "validation"],
        default="yolo_light"
    )
    project_repository = serializers.CharField()
    project_branch = serializers.CharField(default="main")
    workspace_uid = serializers.CharField(required=False, allow_null=True)
    attachments = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        allow_empty=True
    )
    llm_provider = serializers.ChoiceField(
        choices=["openai", "azure_openai", "ollama", "google"],
        required=False,
        allow_null=True,
    )
    llm_model = serializers.CharField(required=False, allow_blank=True)
    reasoning_effort = serializers.ChoiceField(
        choices=["low", "medium", "high"],
        required=False,
        allow_null=True,
    )
    reasoning_check = serializers.BooleanField(required=False, allow_null=True)

    def validate(self, attrs):
        llm_provider = (attrs.get("llm_provider") or "").strip()
        llm_model = (attrs.get("llm_model") or "").strip()
        if llm_model and not llm_provider:
            raise serializers.ValidationError(
                {"llm_provider": "Select a provider to set a model override."}
            )
        return attrs


class ApprovalDecisionSerializer(serializers.Serializer):
    """Serializer for approval decision"""

    action = serializers.ChoiceField(
        choices=["approve", "reject", "request_changes", "pause", "cancel"]
    )
    feedback = serializers.CharField(
        allow_null=True,
        allow_blank=True,
        required=False
    )
    requested_changes = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        allow_empty=True
    )


class CancellationRequestSerializer(serializers.Serializer):
    """Serializer for pipeline cancellation"""

    reason = serializers.CharField(allow_blank=True, required=False)
    rollback_uncommitted_changes = serializers.BooleanField(default=True)
    preserve_artifacts = serializers.BooleanField(default=True)


class PipelineSummarySerializer(serializers.Serializer):
    """Serializer for pipeline summary"""

    request_id = serializers.CharField()
    workflow_template = serializers.CharField()
    status = serializers.CharField()
    current_phase = serializers.CharField(allow_null=True)
    phases_completed = serializers.IntegerField()
    phases_total = serializers.IntegerField()
    started_at = serializers.DateTimeField(allow_null=True)
    duration_seconds = serializers.IntegerField(allow_null=True)
    cost_usd = serializers.FloatField()
    awaiting_approval = serializers.BooleanField()
