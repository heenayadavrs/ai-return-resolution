"""Named permissions — routes check these, never raw role strings."""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    admin = "admin"
    reviewer = "reviewer"
    customer = "customer"


class Permission(str, Enum):
    returns_submit = "returns.submit"
    returns_read = "returns.read"
    returns_review = "returns.review"
    returns_override = "returns.override"
    returns_assign = "returns.assign"
    policies_read = "policies.read"
    policies_write = "policies.write"
    policies_publish = "policies.publish"
    refunds_create = "refunds.create"
    refunds_read = "refunds.read"
    audit_read = "audit.read"
    users_manage = "users.manage"
    tenants_read = "tenants.read"
    dashboard_read = "dashboard.read"
    fraud_read = "fraud.read"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.admin: frozenset(Permission),
    Role.reviewer: frozenset(
        {
            Permission.returns_read,
            Permission.returns_review,
            Permission.returns_override,
            Permission.returns_assign,
            Permission.policies_read,
            Permission.refunds_read,
            Permission.audit_read,
            Permission.dashboard_read,
            Permission.fraud_read,
            Permission.tenants_read,
        }
    ),
    Role.customer: frozenset(
        {
            Permission.returns_submit,
            Permission.returns_read,
            Permission.refunds_read,
            Permission.tenants_read,
        }
    ),
}


def permissions_for(role: Role | str) -> frozenset[Permission]:
    if isinstance(role, str):
        role = Role(role)
    return ROLE_PERMISSIONS[role]


def has_permission(role: Role | str, permission: Permission | str) -> bool:
    if isinstance(permission, str):
        permission = Permission(permission)
    return permission in permissions_for(role)
