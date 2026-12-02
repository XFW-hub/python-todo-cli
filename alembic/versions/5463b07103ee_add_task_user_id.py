"""add task user id

Revision ID: 5463b07103ee
Revises: a800b87bf284
Create Date: 2026-12-02 10:39:24.854400

"""
import secrets
import uuid

from alembic import op
import sqlalchemy as sa
from pwdlib import PasswordHash


# revision identifiers, used by Alembic.
revision: str = '5463b07103ee'
down_revision = "a800b87bf284"
branch_labels = None
depends_on = None

def upgrade() -> None:

    # 1. 新增 user_id，暂时允许为空
    op.add_column(
        "tasks",
        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    # 2. 获取数据库连接
    connection = op.get_bind()

    # 3. 检查是否存在历史任务
    task_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM tasks"
        )
    ).scalar_one()

    # 4. 如果存在历史任务，处理任务归属
    if task_count > 0:

        # 创建专门保存历史任务的禁用账户
        suffix = uuid.uuid4().hex
        username = f"legacy_{suffix}"
        email = f"{username}@example.invalid"

        hashed_password = PasswordHash.recommended().hash(
            secrets.token_urlsafe(32)
        )

        connection.execute(
            sa.text("""
                INSERT INTO users (
                    username,
                    email,
                    hashed_password,
                    is_active,
                    created_at
                )
                VALUES (
                    :username,
                    :email,
                    :hashed_password,
                    :is_active,
                    CURRENT_TIMESTAMP
                )
            """),
            {
                "username": username,
                "email": email,
                "hashed_password": hashed_password,
                "is_active": False,
            },
        )

        # 获取历史账户的 ID
        legacy_user_id = connection.execute(
            sa.text("""
                SELECT id
                FROM users
                WHERE username = :username
            """),
            {"username": username},
        ).scalar_one()

        # 为历史任务设置所属用户
        connection.execute(
            sa.text("""
                UPDATE tasks
                SET user_id = :user_id
                WHERE user_id IS NULL
            """),
            {"user_id": legacy_user_id},
        )

    # 5. 添加非空约束、外键、索引
    with op.batch_alter_table(
        "tasks",
        table_kwargs={"sqlite_autoincrement": True},
    ) as batch_op:

        batch_op.alter_column(
            "user_id",
            existing_type=sa.Integer(),
            nullable=False,
        )

        batch_op.create_foreign_key(
            "fk_tasks_user_id_users",
            "users",
            ["user_id"],
            ["id"],
        )

        batch_op.create_index(
            "ix_tasks_user_id",
            ["user_id"],
            unique=False,
        )


def downgrade() -> None:

    with op.batch_alter_table(
        "tasks",
        table_kwargs={"sqlite_autoincrement": True},
    ) as batch_op:

        batch_op.drop_index("ix_tasks_user_id")

        batch_op.drop_constraint(
            "fk_tasks_user_id_users",
            type_="foreignkey",
        )

        batch_op.drop_column("user_id")
