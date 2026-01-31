"""Schema definitions for PRD phase artifacts

This module defines Pydantic schemas for validating structured outputs
from the PRD phase (user stories, API contracts, data models).
"""

import json
import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator, ValidationError

logger = logging.getLogger(__name__)


# ============================================================================
# User Stories Schema
# ============================================================================

class AcceptanceCriteria(BaseModel):
    """Single acceptance criterion for a user story"""

    criterion: str = Field(..., description="Testable acceptance criterion")
    priority: Optional[str] = Field(
        default="must",
        description="Priority level: must, should, could, won't",
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v):
        valid_priorities = ["must", "should", "could", "won't"]
        if v and v.lower() not in valid_priorities:
            raise ValueError(
                f"Priority must be one of: {', '.join(valid_priorities)}"
            )
        return v.lower() if v else "must"


class UserStory(BaseModel):
    """User story with acceptance criteria"""

    id: str = Field(..., description="Unique identifier (e.g., US-001)")
    title: str = Field(..., description="Short story title")
    as_a: str = Field(..., description="User role")
    i_want: str = Field(..., description="User goal")
    so_that: str = Field(..., description="User value/benefit")
    acceptance_criteria: List[AcceptanceCriteria] = Field(
        default_factory=list, description="Testable acceptance criteria"
    )
    priority: str = Field(
        default="medium", description="Story priority: high, medium, low"
    )
    story_points: Optional[int] = Field(
        default=None, description="Story point estimate (1-13)"
    )
    dependencies: Optional[List[str]] = Field(
        default=None, description="IDs of dependent user stories"
    )
    tags: Optional[List[str]] = Field(
        default=None, description="Tags for categorization (e.g., feature, api, ui)"
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v):
        valid_priorities = ["high", "medium", "low"]
        if v.lower() not in valid_priorities:
            raise ValueError(
                f"Priority must be one of: {', '.join(valid_priorities)}"
            )
        return v.lower()

    @field_validator("story_points")
    @classmethod
    def validate_story_points(cls, v):
        if v is not None and (v < 1 or v > 13):
            raise ValueError("Story points must be between 1 and 13")
        return v


class UserStoriesSchema(BaseModel):
    """Collection of user stories for a feature"""

    stories: List[UserStory] = Field(..., description="List of user stories")
    epic: Optional[str] = Field(default=None, description="Epic or feature name")
    version: str = Field(default="1.0", description="Schema version")

    @field_validator("stories")
    @classmethod
    def validate_stories_not_empty(cls, v):
        if not v:
            raise ValueError("At least one user story is required")
        return v


# ============================================================================
# API Contract Schema
# ============================================================================

class APIParameter(BaseModel):
    """API parameter (query, path, header, body field)"""

    name: str = Field(..., description="Parameter name")
    type: str = Field(..., description="Parameter type (string, integer, boolean, etc.)")
    required: bool = Field(default=False, description="Is parameter required")
    description: Optional[str] = Field(default=None, description="Parameter description")
    default: Optional[Any] = Field(default=None, description="Default value")
    example: Optional[Any] = Field(default=None, description="Example value")


class APIEndpoint(BaseModel):
    """API endpoint definition"""

    id: str = Field(..., description="Endpoint identifier (e.g., EP-001)")
    method: str = Field(..., description="HTTP method (GET, POST, PUT, DELETE, PATCH)")
    path: str = Field(..., description="URL path (e.g., /api/v1/users/{id})")
    description: str = Field(..., description="Endpoint description")
    path_parameters: Optional[List[APIParameter]] = Field(
        default=None, description="Path parameters"
    )
    query_parameters: Optional[List[APIParameter]] = Field(
        default=None, description="Query parameters"
    )
    request_body: Optional[Dict[str, Any]] = Field(
        default=None, description="Request body schema"
    )
    response_schema: Optional[Dict[str, Any]] = Field(
        default=None, description="Response body schema"
    )
    status_codes: Optional[Dict[str, str]] = Field(
        default=None,
        description="Status codes and their descriptions (e.g., {'200': 'Success', '404': 'Not found'})",
    )
    authentication: Optional[str] = Field(
        default=None, description="Authentication requirement (e.g., Bearer token, API key)"
    )
    tags: Optional[List[str]] = Field(
        default=None, description="Tags for categorization"
    )

    @field_validator("method")
    @classmethod
    def validate_method(cls, v):
        valid_methods = ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]
        if v.upper() not in valid_methods:
            raise ValueError(
                f"HTTP method must be one of: {', '.join(valid_methods)}"
            )
        return v.upper()


class APIContract(BaseModel):
    """Complete API contract for a feature"""

    endpoints: List[APIEndpoint] = Field(..., description="List of API endpoints")
    base_url: Optional[str] = Field(
        default=None, description="Base URL for the API (e.g., /api/v1)"
    )
    authentication_schemes: Optional[List[str]] = Field(
        default=None, description="Supported authentication schemes"
    )
    version: str = Field(default="1.0", description="API version")

    @field_validator("endpoints")
    @classmethod
    def validate_endpoints_not_empty(cls, v):
        if not v:
            raise ValueError("At least one API endpoint is required")
        return v


# ============================================================================
# Data Models Schema
# ============================================================================

class DataField(BaseModel):
    """Field in a data model"""

    name: str = Field(..., description="Field name")
    type: str = Field(..., description="Field type (string, integer, boolean, etc.)")
    required: bool = Field(default=False, description="Is field required")
    description: Optional[str] = Field(default=None, description="Field description")
    default: Optional[Any] = Field(default=None, description="Default value")
    constraints: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Field constraints (e.g., max_length, min_value, pattern)",
    )
    foreign_key: Optional[str] = Field(
        default=None, description="Foreign key reference (e.g., 'User.id')"
    )


class DataModel(BaseModel):
    """Data model definition"""

    name: str = Field(..., description="Model name (e.g., User, Product)")
    description: str = Field(..., description="Model description")
    fields: List[DataField] = Field(..., description="Model fields")
    primary_key: Optional[str] = Field(
        default="id", description="Primary key field name"
    )
    indexes: Optional[List[str]] = Field(
        default=None, description="Indexed field names"
    )
    unique_constraints: Optional[List[List[str]]] = Field(
        default=None,
        description="Unique constraints (list of field name lists)",
    )
    relationships: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Relationships with other models (e.g., one-to-many, many-to-many)",
    )

    @field_validator("fields")
    @classmethod
    def validate_fields_not_empty(cls, v):
        if not v:
            raise ValueError("At least one field is required")
        return v


class DataModelsSchema(BaseModel):
    """Collection of data models for a feature"""

    models: List[DataModel] = Field(..., description="List of data models")
    version: str = Field(default="1.0", description="Schema version")

    @field_validator("models")
    @classmethod
    def validate_models_not_empty(cls, v):
        if not v:
            raise ValueError("At least one data model is required")
        return v


# ============================================================================
# Validation Functions
# ============================================================================

def validate_user_stories(json_content: str) -> tuple[bool, UserStoriesSchema | str]:
    """
    Validate user_stories.json content against schema.

    Args:
        json_content: JSON string content

    Returns:
        Tuple of (is_valid, parsed_schema_or_error_message)
    """
    try:
        data = json.loads(json_content)
        schema = UserStoriesSchema(**data)
        return True, schema
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"
    except ValidationError as e:
        return False, f"Schema validation failed: {e}"
    except Exception as e:
        return False, f"Validation error: {e}"


def validate_api_contract(json_content: str) -> tuple[bool, APIContract | str]:
    """
    Validate api_contract.json content against schema.

    Args:
        json_content: JSON string content

    Returns:
        Tuple of (is_valid, parsed_schema_or_error_message)
    """
    try:
        data = json.loads(json_content)
        schema = APIContract(**data)
        return True, schema
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"
    except ValidationError as e:
        return False, f"Schema validation failed: {e}"
    except Exception as e:
        return False, f"Validation error: {e}"


def validate_data_models(json_content: str) -> tuple[bool, DataModelsSchema | str]:
    """
    Validate data_models.json content against schema.

    Args:
        json_content: JSON string content

    Returns:
        Tuple of (is_valid, parsed_schema_or_error_message)
    """
    try:
        data = json.loads(json_content)
        schema = DataModelsSchema(**data)
        return True, schema
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"
    except ValidationError as e:
        return False, f"Schema validation failed: {e}"
    except Exception as e:
        return False, f"Validation error: {e}"
