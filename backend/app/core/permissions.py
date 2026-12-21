"""Role-based permissions.

The database holds the live role -> permission mapping (seeded by migration); a test checks
that the seed matches ROLE_PERMISSIONS. Admins deliberately cannot decide approvals: managing
accounts and authorising money are separate duties.
"""

from enum import StrEnum


class Permission(StrEnum):
    APPROVALS_REQUEST = "approvals.request"
    APPROVALS_READ_OWN = "approvals.read_own"
    APPROVALS_READ_ALL = "approvals.read_all"
    DECIDE_CANCEL_ORDER = "approvals.decide.cancel_order"
    DECIDE_REFUND = "approvals.decide.refund"
    DECIDE_REFUND_UNLIMITED = "approvals.decide.refund_unlimited"
    AUDIT_READ = "audit.read"
    USERS_MANAGE = "users.manage"
    SECURITY_SCAN = "security.scan"
    ORDERS_READ = "orders.read"
    OPERATIONS_RESOLVE = "operations.resolve"


class RoleName(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    REVIEWER = "reviewer"
    AGENT = "agent"


ROLE_PERMISSIONS: dict[RoleName, frozenset[Permission]] = {
    RoleName.ADMIN: frozenset(
        {
            Permission.APPROVALS_READ_ALL,
            Permission.AUDIT_READ,
            Permission.USERS_MANAGE,
            Permission.SECURITY_SCAN,
        }
    ),
    RoleName.MANAGER: frozenset(
        {
            Permission.APPROVALS_REQUEST,
            Permission.APPROVALS_READ_OWN,
            Permission.APPROVALS_READ_ALL,
            Permission.DECIDE_CANCEL_ORDER,
            Permission.DECIDE_REFUND,
            Permission.DECIDE_REFUND_UNLIMITED,
            Permission.ORDERS_READ,
            Permission.OPERATIONS_RESOLVE,
            Permission.SECURITY_SCAN,
            Permission.AUDIT_READ,
        }
    ),
    RoleName.REVIEWER: frozenset(
        {
            Permission.APPROVALS_READ_OWN,
            Permission.APPROVALS_READ_ALL,
            Permission.DECIDE_CANCEL_ORDER,
            Permission.DECIDE_REFUND,
            Permission.ORDERS_READ,
        }
    ),
    RoleName.AGENT: frozenset(
        {
            Permission.APPROVALS_REQUEST,
            Permission.APPROVALS_READ_OWN,
            Permission.SECURITY_SCAN,
            Permission.ORDERS_READ,
        }
    ),
}
