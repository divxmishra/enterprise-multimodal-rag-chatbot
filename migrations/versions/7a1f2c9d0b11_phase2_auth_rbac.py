"""Phase 2: organizations, departments, RBAC, sessions, audit logs, pgvector

Revision ID: 7a1f2c9d0b11
Revises: c64ad3f4edd3
Create Date: 2026-12-23

- Enables the pgvector extension (needed from Phase 4).
- Replaces the old users.role enum (USER/HR/ADMIN) with roles/user_roles.
  Existing users move to a "Default Organization": USER and HR become employee, ADMIN becomes org_admin.
- Seeds the four spec roles, their permissions, and the public demo organization and user.
"""
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7a1f2c9d0b11"
down_revision: Union[str, Sequence[str], None] = "c64ad3f4edd3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen copy of the catalogue at the time of this migration (later changes need a new migration).
PERMISSIONS = {
    "organizations:manage_all": "List and manage every organization on the platform",
    "organization:manage": "Manage own organization settings",
    "users:read": "View users within scope",
    "users:manage": "Create, update and deactivate users within the organization",
    "roles:assign": "Assign roles to users within the organization",
    "departments:read": "View departments of own organization",
    "departments:manage": "Create, rename and delete departments",
    "documents:read": "Read documents the user is permitted to see",
    "documents:upload": "Upload documents",
    "documents:manage": "Manage documents and their permissions within scope",
    "chat:use": "Use the AI chat",
    "audit:read": "Read audit logs within scope",
}
_EMP = ["departments:read", "documents:read", "documents:upload", "chat:use"]
_DEPT = _EMP + ["users:read", "documents:manage"]
_ORG = _DEPT + ["organization:manage", "users:manage", "roles:assign", "departments:manage", "audit:read"]
ROLES = {
    "super_admin": ("Platform administrator across all organizations", list(PERMISSIONS)),
    "org_admin": ("Administrator of one organization", _ORG),
    "dept_admin": ("Administrator of one department", _DEPT),
    "employee": ("Regular employee", _EMP),
}

DEMO_ORG_SLUG = "demo"
DEMO_EMAIL = "explorer@demo.example.com"

UUIDT = postgresql.UUID(as_uuid=True)


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "organizations",
        sa.Column("id", UUIDT, primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.create_table(
        "departments",
        sa.Column("id", UUIDT, primary_key=True),
        sa.Column("organization_id", UUIDT, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint("organization_id", "name", name="uq_departments_org_name"),
    )
    op.create_index("ix_departments_organization_id", "departments", ["organization_id"])

    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(80), nullable=False, unique=True),
        sa.Column("description", sa.String(255), nullable=False),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False, unique=True),
        sa.Column("description", sa.String(255), nullable=False),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("permission_id", sa.Integer(), sa.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
    )

    # --- users: new columns ---
    op.add_column("users", sa.Column("organization_id", UUIDT, nullable=True))
    op.add_column("users", sa.Column("department_id", UUIDT, nullable=True))
    op.add_column("users", sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.alter_column("users", "created_at", server_default=sa.func.now())

    op.create_table(
        "user_roles",
        sa.Column("user_id", UUIDT, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        _ts("created_at"),
    )

    op.create_table(
        "session_records",
        sa.Column("id", UUIDT, primary_key=True),
        sa.Column("user_id", UUIDT, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("refresh_jti_hash", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        _ts("created_at"),
        _ts("last_used_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(50), nullable=True),
    )
    op.create_index("ix_session_records_user_id", "session_records", ["user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", UUIDT, primary_key=True),
        sa.Column("organization_id", UUIDT, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("actor_user_id", UUIDT, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(50), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("details", postgresql.JSONB(), server_default="{}", nullable=False),
        _ts("created_at"),
    )
    op.create_index("ix_audit_logs_organization_id", "audit_logs", ["organization_id"])
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    # --- seed roles and permissions ---
    conn = op.get_bind()
    perm_table = sa.table("permissions", sa.column("id", sa.Integer), sa.column("code", sa.String),
                          sa.column("description", sa.String))
    role_table = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String),
                          sa.column("description", sa.String))
    rp_table = sa.table("role_permissions", sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer))

    perm_ids = {code: i for i, code in enumerate(PERMISSIONS, start=1)}
    op.bulk_insert(perm_table, [{"id": i, "code": c, "description": PERMISSIONS[c]} for c, i in perm_ids.items()])
    role_ids = {name: i for i, name in enumerate(ROLES, start=1)}
    op.bulk_insert(role_table, [{"id": i, "name": n, "description": ROLES[n][0]} for n, i in role_ids.items()])
    op.bulk_insert(
        rp_table,
        [{"role_id": role_ids[n], "permission_id": perm_ids[c]} for n, (_, codes) in ROLES.items() for c in codes],
    )
    # Keep the serial sequences ahead of the explicit ids.
    op.execute("SELECT setval(pg_get_serial_sequence('permissions','id'), (SELECT MAX(id) FROM permissions))")
    op.execute("SELECT setval(pg_get_serial_sequence('roles','id'), (SELECT MAX(id) FROM roles))")

    # --- move existing users into a default organization ---
    existing = conn.execute(sa.text("SELECT id, role FROM users")).fetchall()
    if existing:
        default_org = uuid.uuid4()
        conn.execute(
            sa.text("INSERT INTO organizations (id, name, slug) VALUES (:id, 'Default Organization', 'default')"),
            {"id": default_org},
        )
        conn.execute(sa.text("UPDATE users SET organization_id = :org"), {"org": default_org})
        for user_id, old_role in existing:
            new_role = "org_admin" if old_role == "ADMIN" else "employee"
            conn.execute(
                sa.text("INSERT INTO user_roles (user_id, role_id) VALUES (:u, :r)"),
                {"u": user_id, "r": role_ids[new_role]},
            )

    # --- demo organization and its read-only explorer user ---
    demo_org = uuid.uuid4()
    conn.execute(
        sa.text("INSERT INTO organizations (id, name, slug, is_demo) VALUES (:id, 'Demo Organization', :slug, true)"),
        {"id": demo_org, "slug": DEMO_ORG_SLUG},
    )
    demo_user = uuid.uuid4()
    conn.execute(
        sa.text(
            "INSERT INTO users (id, organization_id, name, email, hashed_password, designation, role, "
            "is_active, is_verified, is_demo, created_at) "
            "VALUES (:id, :org, 'Demo Explorer', :email, '!', 'Guest', 'USER', true, true, true, now())"
        ),
        {"id": demo_user, "org": demo_org, "email": DEMO_EMAIL},
    )
    conn.execute(
        sa.text("INSERT INTO user_roles (user_id, role_id) VALUES (:u, :r)"),
        {"u": demo_user, "r": role_ids["employee"]},
    )

    # --- finish users table ---
    op.alter_column("users", "organization_id", nullable=False)
    op.create_foreign_key("fk_users_organization_id", "users", "organizations", ["organization_id"], ["id"],
                          ondelete="CASCADE")
    op.create_foreign_key("fk_users_department_id", "users", "departments", ["department_id"], ["id"],
                          ondelete="SET NULL")
    op.create_index("ix_users_organization_id", "users", ["organization_id"])
    op.create_index("ix_users_department_id", "users", ["department_id"])
    op.drop_column("users", "role")
    op.execute("DROP TYPE IF EXISTS user_role")


def downgrade() -> None:
    user_role = postgresql.ENUM("USER", "HR", "ADMIN", name="user_role")
    user_role.create(op.get_bind(), checkfirst=True)
    op.add_column("users", sa.Column("role", user_role, server_default="USER", nullable=False))
    op.execute(
        "UPDATE users SET role = 'ADMIN' WHERE id IN ("
        " SELECT ur.user_id FROM user_roles ur JOIN roles r ON r.id = ur.role_id"
        " WHERE r.name IN ('org_admin', 'super_admin'))"
    )
    op.alter_column("users", "role", server_default=None)
    op.execute("DELETE FROM users WHERE is_demo")

    op.drop_index("ix_users_department_id", table_name="users")
    op.drop_index("ix_users_organization_id", table_name="users")
    op.drop_constraint("fk_users_department_id", "users", type_="foreignkey")
    op.drop_constraint("fk_users_organization_id", "users", type_="foreignkey")

    op.drop_table("audit_logs")
    op.drop_table("session_records")
    op.drop_table("user_roles")
    op.drop_table("role_permissions")
    op.drop_table("roles")
    op.drop_table("permissions")

    for col in ("updated_at", "last_login_at", "is_demo", "department_id", "organization_id"):
        op.drop_column("users", col)
    op.alter_column("users", "created_at", server_default=None)

    op.drop_table("departments")
    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_table("organizations")
    # The vector extension is left installed; later phases' tables depend on it.
