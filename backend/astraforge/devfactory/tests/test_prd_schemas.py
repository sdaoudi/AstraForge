"""Tests for PRD artifact schema validation"""

import json
import pytest
from pydantic import ValidationError

from astraforge.devfactory.schemas.prd import (
    UserStory,
    AcceptanceCriteria,
    UserStoriesSchema,
    APIEndpoint,
    APIParameter,
    APIContract,
    DataModel,
    DataField,
    DataModelsSchema,
    validate_user_stories,
    validate_api_contract,
    validate_data_models,
)


class TestUserStoriesSchema:
    """Tests for user stories schema validation"""

    def test_valid_user_story(self):
        """Test valid user story creation"""
        story = UserStory(
            id="US-001",
            title="User login",
            as_a="user",
            i_want="to log in to the system",
            so_that="I can access my account",
            acceptance_criteria=[
                AcceptanceCriteria(
                    criterion="User can enter email and password",
                    priority="must",
                )
            ],
            priority="high",
            story_points=5,
        )

        assert story.id == "US-001"
        assert story.priority == "high"
        assert story.story_points == 5
        assert len(story.acceptance_criteria) == 1

    def test_user_story_priority_validation(self):
        """Test user story priority validation"""
        with pytest.raises(ValidationError):
            UserStory(
                id="US-001",
                title="Test",
                as_a="user",
                i_want="something",
                so_that="because",
                priority="invalid",
            )

    def test_user_story_points_validation(self):
        """Test story points validation"""
        with pytest.raises(ValidationError):
            UserStory(
                id="US-001",
                title="Test",
                as_a="user",
                i_want="something",
                so_that="because",
                story_points=20,  # Invalid: must be 1-13
            )

    def test_valid_user_stories_schema(self):
        """Test valid user stories collection"""
        schema = UserStoriesSchema(
            epic="Authentication Feature",
            stories=[
                UserStory(
                    id="US-001",
                    title="Login",
                    as_a="user",
                    i_want="to log in",
                    so_that="I can access my account",
                    priority="high",
                ),
                UserStory(
                    id="US-002",
                    title="Logout",
                    as_a="user",
                    i_want="to log out",
                    so_that="I can secure my account",
                    priority="medium",
                ),
            ],
        )

        assert schema.epic == "Authentication Feature"
        assert len(schema.stories) == 2

    def test_empty_stories_validation(self):
        """Test that empty stories list raises error"""
        with pytest.raises(ValidationError):
            UserStoriesSchema(stories=[])

    def test_validate_user_stories_json_valid(self):
        """Test validation of valid user_stories.json"""
        json_content = json.dumps({
            "epic": "User Management",
            "version": "1.0",
            "stories": [
                {
                    "id": "US-001",
                    "title": "Create user",
                    "as_a": "admin",
                    "i_want": "to create a new user",
                    "so_that": "they can access the system",
                    "acceptance_criteria": [
                        {"criterion": "Admin can fill user form", "priority": "must"}
                    ],
                    "priority": "high",
                    "story_points": 3,
                }
            ],
        })

        is_valid, result = validate_user_stories(json_content)
        assert is_valid
        assert result.epic == "User Management"
        assert len(result.stories) == 1

    def test_validate_user_stories_json_invalid(self):
        """Test validation of invalid user_stories.json"""
        json_content = json.dumps({
            "stories": []  # Empty stories list
        })

        is_valid, error = validate_user_stories(json_content)
        assert not is_valid
        assert "validation failed" in error.lower()


class TestAPIContractSchema:
    """Tests for API contract schema validation"""

    def test_valid_api_parameter(self):
        """Test valid API parameter creation"""
        param = APIParameter(
            name="user_id",
            type="integer",
            required=True,
            description="User identifier",
        )

        assert param.name == "user_id"
        assert param.type == "integer"
        assert param.required is True

    def test_valid_api_endpoint(self):
        """Test valid API endpoint creation"""
        endpoint = APIEndpoint(
            id="EP-001",
            method="GET",
            path="/api/v1/users/{id}",
            description="Get user by ID",
            path_parameters=[
                APIParameter(name="id", type="integer", required=True)
            ],
            response_schema={"type": "object", "properties": {"id": {"type": "integer"}}},
            status_codes={"200": "Success", "404": "Not found"},
        )

        assert endpoint.id == "EP-001"
        assert endpoint.method == "GET"
        assert len(endpoint.path_parameters) == 1

    def test_api_endpoint_method_validation(self):
        """Test HTTP method validation"""
        with pytest.raises(ValidationError):
            APIEndpoint(
                id="EP-001",
                method="INVALID",
                path="/api/test",
                description="Test",
            )

    def test_api_endpoint_method_case_insensitive(self):
        """Test HTTP method is normalized to uppercase"""
        endpoint = APIEndpoint(
            id="EP-001",
            method="post",
            path="/api/users",
            description="Create user",
        )

        assert endpoint.method == "POST"

    def test_valid_api_contract(self):
        """Test valid API contract creation"""
        contract = APIContract(
            base_url="/api/v1",
            version="1.0",
            endpoints=[
                APIEndpoint(
                    id="EP-001",
                    method="GET",
                    path="/users",
                    description="List users",
                ),
                APIEndpoint(
                    id="EP-002",
                    method="POST",
                    path="/users",
                    description="Create user",
                ),
            ],
        )

        assert contract.base_url == "/api/v1"
        assert len(contract.endpoints) == 2

    def test_empty_endpoints_validation(self):
        """Test that empty endpoints list raises error"""
        with pytest.raises(ValidationError):
            APIContract(endpoints=[])

    def test_validate_api_contract_json_valid(self):
        """Test validation of valid api_contract.json"""
        json_content = json.dumps({
            "base_url": "/api/v1",
            "version": "1.0",
            "endpoints": [
                {
                    "id": "EP-001",
                    "method": "GET",
                    "path": "/users/{id}",
                    "description": "Get user by ID",
                    "path_parameters": [
                        {"name": "id", "type": "integer", "required": True}
                    ],
                    "status_codes": {"200": "Success", "404": "Not found"},
                }
            ],
        })

        is_valid, result = validate_api_contract(json_content)
        assert is_valid
        assert result.base_url == "/api/v1"
        assert len(result.endpoints) == 1

    def test_validate_api_contract_json_invalid(self):
        """Test validation of invalid api_contract.json"""
        json_content = json.dumps({
            "endpoints": []  # Empty endpoints list
        })

        is_valid, error = validate_api_contract(json_content)
        assert not is_valid
        assert "validation failed" in error.lower()


class TestDataModelsSchema:
    """Tests for data models schema validation"""

    def test_valid_data_field(self):
        """Test valid data field creation"""
        field = DataField(
            name="email",
            type="string",
            required=True,
            description="User email address",
            constraints={"max_length": 255, "pattern": r"^[\w\.-]+@[\w\.-]+\.\w+$"},
        )

        assert field.name == "email"
        assert field.type == "string"
        assert field.required is True
        assert field.constraints["max_length"] == 255

    def test_data_field_with_foreign_key(self):
        """Test data field with foreign key"""
        field = DataField(
            name="user_id",
            type="integer",
            required=True,
            foreign_key="User.id",
        )

        assert field.foreign_key == "User.id"

    def test_valid_data_model(self):
        """Test valid data model creation"""
        model = DataModel(
            name="User",
            description="User account model",
            fields=[
                DataField(name="id", type="integer", required=True),
                DataField(name="email", type="string", required=True),
                DataField(name="name", type="string", required=False),
            ],
            primary_key="id",
            indexes=["email"],
            unique_constraints=[["email"]],
        )

        assert model.name == "User"
        assert len(model.fields) == 3
        assert model.primary_key == "id"
        assert "email" in model.indexes

    def test_empty_fields_validation(self):
        """Test that empty fields list raises error"""
        with pytest.raises(ValidationError):
            DataModel(
                name="User",
                description="Test",
                fields=[],
            )

    def test_valid_data_models_schema(self):
        """Test valid data models collection"""
        schema = DataModelsSchema(
            version="1.0",
            models=[
                DataModel(
                    name="User",
                    description="User model",
                    fields=[
                        DataField(name="id", type="integer", required=True),
                        DataField(name="email", type="string", required=True),
                    ],
                ),
                DataModel(
                    name="Post",
                    description="Post model",
                    fields=[
                        DataField(name="id", type="integer", required=True),
                        DataField(name="user_id", type="integer", required=True, foreign_key="User.id"),
                        DataField(name="title", type="string", required=True),
                    ],
                ),
            ],
        )

        assert schema.version == "1.0"
        assert len(schema.models) == 2

    def test_empty_models_validation(self):
        """Test that empty models list raises error"""
        with pytest.raises(ValidationError):
            DataModelsSchema(models=[])

    def test_validate_data_models_json_valid(self):
        """Test validation of valid data_models.json"""
        json_content = json.dumps({
            "version": "1.0",
            "models": [
                {
                    "name": "User",
                    "description": "User account",
                    "fields": [
                        {"name": "id", "type": "integer", "required": True},
                        {"name": "email", "type": "string", "required": True},
                    ],
                    "primary_key": "id",
                }
            ],
        })

        is_valid, result = validate_data_models(json_content)
        assert is_valid
        assert len(result.models) == 1
        assert result.models[0].name == "User"

    def test_validate_data_models_json_invalid(self):
        """Test validation of invalid data_models.json"""
        json_content = json.dumps({
            "models": []  # Empty models list
        })

        is_valid, error = validate_data_models(json_content)
        assert not is_valid
        assert "validation failed" in error.lower()


class TestSchemaValidationEdgeCases:
    """Tests for edge cases in schema validation"""

    def test_validate_invalid_json(self):
        """Test validation with invalid JSON"""
        is_valid, error = validate_user_stories("{invalid json}")
        assert not is_valid
        assert "Invalid JSON" in error

    def test_acceptance_criteria_priority_normalization(self):
        """Test that acceptance criteria priority is normalized to lowercase"""
        criteria = AcceptanceCriteria(criterion="Test", priority="MUST")
        assert criteria.priority == "must"

    def test_user_story_with_dependencies(self):
        """Test user story with dependencies"""
        story = UserStory(
            id="US-003",
            title="Delete user",
            as_a="admin",
            i_want="to delete a user",
            so_that="inactive accounts are removed",
            dependencies=["US-001", "US-002"],
            tags=["admin", "user-management"],
        )

        assert len(story.dependencies) == 2
        assert "admin" in story.tags

    def test_api_contract_with_authentication_schemes(self):
        """Test API contract with authentication schemes"""
        contract = APIContract(
            endpoints=[
                APIEndpoint(
                    id="EP-001",
                    method="GET",
                    path="/protected",
                    description="Protected endpoint",
                    authentication="Bearer token",
                )
            ],
            authentication_schemes=["Bearer", "API Key"],
        )

        assert len(contract.authentication_schemes) == 2
        assert contract.endpoints[0].authentication == "Bearer token"

    def test_data_model_with_relationships(self):
        """Test data model with relationships"""
        model = DataModel(
            name="Post",
            description="Blog post",
            fields=[
                DataField(name="id", type="integer", required=True),
                DataField(name="author_id", type="integer", required=True),
            ],
            relationships={
                "author": {"type": "belongs_to", "model": "User", "foreign_key": "author_id"}
            },
        )

        assert "author" in model.relationships
        assert model.relationships["author"]["type"] == "belongs_to"
