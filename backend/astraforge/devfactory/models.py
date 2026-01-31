"""Django models for DevFactory"""

import uuid
from django.db import models
from django.conf import settings


class WorkflowTemplate(models.Model):
    """
    Workflow template definition.

    Stores YAML workflow templates that define multi-phase agent pipelines.
    Templates can be version-controlled and activated/deactivated.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(
        max_length=100,
        help_text="Workflow template name (e.g., 'feature-standard', 'bugfix')",
    )
    version = models.CharField(
        max_length=20, default="0.1", help_text="Template version"
    )
    description = models.TextField(blank=True, help_text="Template description")

    # YAML template content
    template_yaml = models.TextField(help_text="YAML workflow definition")

    # Parsed structure (for quick access without parsing)
    template_data = models.JSONField(
        default=dict,
        help_text="Parsed workflow structure (cached)",
    )

    # Metadata
    is_active = models.BooleanField(
        default=True, help_text="Whether this template is available for use"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_templates",
        help_text="User who created this template",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "devfactory_workflow_templates"
        unique_together = [("name", "version")]
        indexes = [
            models.Index(fields=["name", "is_active"]),
            models.Index(fields=["created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} v{self.version}"

    def save(self, *args, **kwargs):
        """Parse YAML and cache template_data on save"""
        if self.template_yaml and not self.template_data:
            from .dsl.parser import WorkflowParser

            parser = WorkflowParser()
            try:
                workflow = parser.parse(self.template_yaml)
                # Store basic structure (without complex objects)
                self.template_data = {
                    "version": workflow.version,
                    "name": workflow.name,
                    "description": workflow.description,
                    "defaults": {
                        "validation_mode": workflow.defaults.validation_mode,
                        "retries": workflow.defaults.retries,
                        "timeout_minutes": workflow.defaults.timeout_minutes,
                        "runtime": workflow.defaults.runtime,
                        "model": workflow.defaults.model,
                        "provider": workflow.defaults.provider,
                    },
                    "steps": [
                        {
                            "id": step.id,
                            "agent": step.agent,
                            "description": step.description,
                            "runtime": step.runtime,
                            "model": step.model,
                            "provider": step.provider,
                        }
                        for step in workflow.steps
                    ],
                }
            except Exception:
                # If parsing fails, store empty dict
                self.template_data = {}

        super().save(*args, **kwargs)
