"""Management command to load workflow templates from DSL files into database"""

import os
from django.core.management.base import BaseCommand
from django.conf import settings

from astraforge.devfactory.models import WorkflowTemplate


class Command(BaseCommand):
    help = 'Load workflow templates from DSL YAML files into the database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force update existing templates (overwrites)',
        )
        parser.add_argument(
            '--templates',
            nargs='+',
            help='Specific template names to load (default: all)',
        )

    def handle(self, *args, **options):
        force = options.get('force', False)
        specific_templates = options.get('templates')

        # Path to templates directory
        templates_dir = os.path.join(
            settings.BASE_DIR,
            'astraforge',
            'devfactory',
            'dsl',
            'templates'
        )

        if not os.path.exists(templates_dir):
            self.stderr.write(
                self.style.ERROR(f'Templates directory not found: {templates_dir}')
            )
            return

        # Get all YAML files
        yaml_files = [f for f in os.listdir(templates_dir) if f.endswith('.yaml')]

        if not yaml_files:
            self.stderr.write(
                self.style.WARNING(f'No YAML templates found in {templates_dir}')
            )
            return

        loaded_count = 0
        skipped_count = 0
        error_count = 0

        for yaml_file in yaml_files:
            template_name = yaml_file.replace('.yaml', '')

            # Skip if specific templates requested and this isn't one of them
            if specific_templates and template_name not in specific_templates:
                continue

            yaml_path = os.path.join(templates_dir, yaml_file)

            try:
                # Read YAML content
                with open(yaml_path, 'r') as f:
                    yaml_content = f.read()

                # Check if template already exists
                existing = WorkflowTemplate.objects.filter(
                    name=template_name,
                    version='0.1'
                ).first()

                if existing and not force:
                    self.stdout.write(
                        self.style.WARNING(
                            f'  Skipping {template_name} (already exists, use --force to update)'
                        )
                    )
                    skipped_count += 1
                    continue

                # Create or update template
                template, created = WorkflowTemplate.objects.update_or_create(
                    name=template_name,
                    version='0.1',
                    defaults={
                        'template_yaml': yaml_content,
                        'is_active': True,
                        'description': self._extract_description(yaml_content),
                    }
                )

                action = 'Created' if created else 'Updated'
                self.stdout.write(
                    self.style.SUCCESS(
                        f'  {action} template: {template.name} v{template.version}'
                    )
                )
                loaded_count += 1

            except Exception as e:
                self.stderr.write(
                    self.style.ERROR(
                        f'  Error loading {yaml_file}: {str(e)}'
                    )
                )
                error_count += 1
                continue

        # Summary
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'Successfully loaded: {loaded_count}'))
        if skipped_count > 0:
            self.stdout.write(self.style.WARNING(f'Skipped: {skipped_count}'))
        if error_count > 0:
            self.stdout.write(self.style.ERROR(f'Errors: {error_count}'))

    def _extract_description(self, yaml_content: str) -> str:
        """Extract description from YAML content"""
        for line in yaml_content.split('\n'):
            if line.startswith('description:'):
                # Extract value after 'description:'
                desc = line.split('description:', 1)[1].strip()
                # Remove quotes if present
                return desc.strip('"\'')
        return 'Workflow template'
