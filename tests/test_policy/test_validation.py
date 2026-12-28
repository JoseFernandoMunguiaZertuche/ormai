"""Focused tests for PolicyValidator."""

import pytest

from ormai.core.context import Principal, RunContext
from ormai.core.dsl import FilterClause, IncludeClause, QueryRequest
from ormai.core.errors import (
    FieldNotAllowedError,
    ModelNotAllowedError,
    QueryBudgetExceededError,
    QueryTooBroadError,
    RelationNotAllowedError,
    TenantScopeRequiredError,
)
from ormai.core.types import (
    FieldMetadata,
    ModelMetadata,
    RelationMetadata,
    RelationType,
    SchemaMetadata,
)
from ormai.policy.models import (
    Budget,
    FieldAction,
    FieldPolicy,
    ModelPolicy,
    Policy,
    RelationPolicy,
    RowPolicy,
)
from ormai.policy.validation import PolicyValidator


@pytest.fixture
def schema():
    return SchemaMetadata(
        models={
            "User": ModelMetadata(
                name="User",
                table_name="users",
                fields={
                    "id": FieldMetadata(name="id", field_type="int", nullable=False),
                    "tenant_id": FieldMetadata(name="tenant_id", field_type="str", nullable=False),
                    "email": FieldMetadata(name="email", field_type="str", nullable=False),
                    "password_hash": FieldMetadata(
                        name="password_hash", field_type="str", nullable=False
                    ),
                    "owner_id": FieldMetadata(name="owner_id", field_type="str", nullable=True),
                    "deleted_at": FieldMetadata(
                        name="deleted_at", field_type="datetime", nullable=True
                    ),
                },
                relations={
                    "posts": RelationMetadata(
                        name="posts",
                        target_model="Post",
                        relation_type=RelationType.ONE_TO_MANY,
                        foreign_key="author_id",
                    ),
                },
            ),
        }
    )


@pytest.fixture
def policy():
    return Policy(
        models={
            "User": ModelPolicy(
                allowed=True,
                readable=True,
                writable=False,
                fields={
                    "password_hash": FieldPolicy(action=FieldAction.DENY),
                },
                relations={"posts": RelationPolicy(allowed=True)},
                row_policy=RowPolicy(
                    tenant_scope_field="tenant_id",
                    ownership_scope_field="owner_id",
                    soft_delete_field="deleted_at",
                ),
            ),
            "Hidden": ModelPolicy(allowed=False),
        },
        require_tenant_scope=True,
    )


@pytest.fixture
def validator(policy, schema):
    return PolicyValidator(policy=policy, schema=schema, engine=None)  # type: ignore[arg-type]


def _ctx(tenant_id: str = "tenant-1", user_id: str = "user-1") -> RunContext:
    return RunContext(
        principal=Principal(tenant_id=tenant_id, user_id=user_id),
        db=None,
    )


def test_model_not_in_policy_raises(validator):
    with pytest.raises(ModelNotAllowedError):
        validator.validate_model_access("Missing")


def test_disallowed_model_raises(validator):
    with pytest.raises(ModelNotAllowedError):
        validator.validate_model_access("Hidden")


def test_denied_field_raises(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    with pytest.raises(FieldNotAllowedError):
        validator.validate_fields(
            ["password_hash"], "User", model_policy, ["id", "email", "password_hash"]
        )


def test_unknown_field_raises(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    with pytest.raises(FieldNotAllowedError):
        validator.validate_fields(["nope"], "User", model_policy, ["id", "email"])


def test_allowed_fields_are_returned(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    assert validator.validate_fields(["id", "email"], "User", model_policy, ["id", "email"]) == [
        "id",
        "email",
    ]


def test_denied_include_raises(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    with pytest.raises(RelationNotAllowedError):
        validator.validate_includes(
            [IncludeClause(relation="comments")], "User", model_policy, Budget()
        )


def test_tenant_scope_required_without_tenant(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None and model_policy.row_policy is not None
    with pytest.raises(TenantScopeRequiredError):
        validator.validate_and_get_scope_filters(
            "User", model_policy.row_policy, _ctx(tenant_id=""), None
        )


def test_scope_filters_include_tenant_ownership_and_soft_delete(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None and model_policy.row_policy is not None
    filters = validator.validate_and_get_scope_filters(
        "User", model_policy.row_policy, _ctx(), None
    )
    assert FilterClause(field="tenant_id", op="eq", value="tenant-1") in filters
    assert FilterClause(field="owner_id", op="eq", value="user-1") in filters
    assert FilterClause(field="deleted_at", op="is_null", value=True) in filters


def test_budget_at_and_below_limit(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    budget = Budget(max_rows=10, max_select_fields=2, max_includes_depth=1)
    validator.validate_budget(QueryRequest(model="User", take=10), budget, model_policy)
    validator.validate_budget(
        QueryRequest(model="User", take=5, select=["id", "email"]), budget, model_policy
    )


def test_budget_over_limit_raises(validator, policy):
    model_policy = policy.get_model_policy("User")
    assert model_policy is not None
    budget = Budget(max_rows=10, max_select_fields=2, max_includes_depth=1)
    with pytest.raises(QueryBudgetExceededError):
        validator.validate_budget(QueryRequest(model="User", take=11), budget, model_policy)
    with pytest.raises(QueryBudgetExceededError):
        validator.validate_budget(
            QueryRequest(model="User", select=["id", "email", "tenant_id"]),
            budget,
            model_policy,
        )


def test_broad_query_guard(validator):
    budget = Budget(min_filters_for_broad_query=2)
    with pytest.raises(QueryTooBroadError):
        validator.validate_query_breadth(QueryRequest(model="User"), budget, [])

    filters = [FilterClause(field="tenant_id", op="eq", value="t")]
    with pytest.raises(QueryTooBroadError):
        validator.validate_query_breadth(QueryRequest(model="User"), budget, filters)

    validator.validate_query_breadth(
        QueryRequest(
            model="User",
            where=[FilterClause(field="email", op="eq", value="a@example.com")],
        ),
        budget,
        filters,
    )
