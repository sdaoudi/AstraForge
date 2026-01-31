"""URL routing for DevFactory API"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import WorkflowTemplateViewSet, PipelineViewSet

router = DefaultRouter()
router.register(r'workflows', WorkflowTemplateViewSet, basename='workflow')
router.register(r'pipelines', PipelineViewSet, basename='pipeline')

urlpatterns = [
    path('', include(router.urls)),
]
