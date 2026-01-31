# Generated migration for devfactory app

import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='WorkflowTemplate',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('name', models.CharField(help_text="Workflow template name (e.g., 'feature-standard', 'bugfix')", max_length=100)),
                ('version', models.CharField(default='0.1', help_text='Template version', max_length=20)),
                ('description', models.TextField(blank=True, help_text='Template description')),
                ('template_yaml', models.TextField(help_text='YAML workflow definition')),
                ('template_data', models.JSONField(default=dict, help_text='Parsed workflow structure (cached)')),
                ('is_active', models.BooleanField(default=True, help_text='Whether this template is available for use')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, help_text='User who created this template', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='workflow_templates', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'devfactory_workflow_templates',
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='workflowtemplate',
            index=models.Index(fields=['name', 'is_active'], name='devfactory__name_ac_idx'),
        ),
        migrations.AddIndex(
            model_name='workflowtemplate',
            index=models.Index(fields=['created_at'], name='devfactory__created_idx'),
        ),
        migrations.AlterUniqueTogether(
            name='workflowtemplate',
            unique_together={('name', 'version')},
        ),
    ]
