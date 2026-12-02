import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from api import create_app
from database import create_database


PROJECT_ROOT = Path(__file__).resolve().parents[1]


pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1",
        reason="PostgreSQL tests are disabled",
    ),
]


# 注册并登录测试用户
def register_and_login(client, username):
    response = client.post(
        "/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "12345678",
        },
    )

    assert response.status_code == 201, response.text

    user_id = response.json()["id"]

    response = client.post(
        "/auth/login",
        data={
            "username": username,
            "password": "12345678",
        },
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    headers = {
        "Authorization": f"Bearer {token}"
    }

    return user_id, headers


# PostgreSQL 测试 Fixture
@pytest.fixture
def pg_client(monkeypatch):

    # 1. 配置独立测试数据库
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "todo_test_db")

    # 禁用 Redis，单独测试 PostgreSQL
    monkeypatch.delenv("REDIS_URL", raising=False)

    # 2. 创建数据库连接
    engine, _ = create_database()

    app = None

    try:
        # 3. 确认连接的是专用测试数据库
        with engine.connect() as conn:
            db_name = conn.execute(
                text("SELECT current_database()")
            ).scalar_one()

            assert db_name == "todo_test_db"

        # 4. 执行 Alembic 迁移
        config = Config(
            str(PROJECT_ROOT / "alembic.ini")
        )

        command.upgrade(config, "head")

        # 5. 清理测试数据并重置主键
        with engine.begin() as conn:
            conn.execute(
                text("""
                    TRUNCATE TABLE tasks, users
                    RESTART IDENTITY
                """)
            )

        # 6. 创建 FastAPI 应用
        app = create_app()

        with TestClient(app) as client:

            # 7. 注册并登录测试用户
            user_id, headers = register_and_login(
                client,
                "test_user",
            )

            # 设置默认 JWT 请求头
            client.headers.update(headers)

            yield client

    finally:
        if app is not None:
            app.state.cache.close()

            app.state.SessionLocal.kw[
                "bind"
            ].dispose()

        engine.dispose()


# 1. 测试创建任务
def test_pg_create_task(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "PostgreSQL test"},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["title"] == "PostgreSQL test"
    assert data["completed"] is False
    assert data["created_at"] is not None


# 2. 测试查询任务
def test_pg_get_tasks(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "任务A"},
    )

    assert response.status_code == 201

    response = pg_client.get("/tasks")

    assert response.status_code == 200
    assert len(response.json()) == 1


# 3. 测试修改任务
def test_pg_update_task(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "旧任务"},
    )

    assert response.status_code == 201

    task = response.json()

    response = pg_client.put(
        f"/tasks/{task['id']}",
        json={"title": "新任务"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "新任务"


# 4. 测试完成任务
def test_pg_complete_task(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "待完成任务"},
    )

    assert response.status_code == 201

    task = response.json()

    response = pg_client.patch(
        f"/tasks/{task['id']}/complete"
    )

    assert response.status_code == 200
    assert response.json()["completed"] is True


# 5. 测试删除任务
def test_pg_delete_task(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "待删除任务"},
    )

    assert response.status_code == 201

    task = response.json()

    response = pg_client.delete(
        f"/tasks/{task['id']}"
    )

    assert response.status_code == 200
    assert pg_client.get("/tasks").json() == []


# 6. 测试主键稳定性
def test_pg_stable_ids(pg_client):
    for title in ["A", "B", "C"]:
        response = pg_client.post(
            "/tasks",
            json={"title": title},
        )

        assert response.status_code == 201

    response = pg_client.delete("/tasks/2")
    assert response.status_code == 200

    response = pg_client.get("/tasks")
    assert response.status_code == 200

    tasks = response.json()

    assert [task["id"] for task in tasks] == [1, 3]

    response = pg_client.post(
        "/tasks",
        json={"title": "D"},
    )

    assert response.status_code == 201
    assert response.json()["id"] == 4


# 7. 验证真实数据库写入
def test_pg_actual_database_write(pg_client):
    response = pg_client.post(
        "/tasks",
        json={"title": "真实数据库写入测试"},
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    engine, _ = create_database()

    try:
        with engine.connect() as conn:
            title = conn.execute(
                text("""
                    SELECT title
                    FROM tasks
                    WHERE id = :task_id
                """),
                {"task_id": task_id},
            ).scalar_one()

        assert title == "真实数据库写入测试"

    finally:
        engine.dispose()


# 8. 新增：验证任务所属用户
def test_pg_task_ownership(pg_client):

    response = pg_client.get("/auth/me")
    assert response.status_code == 200

    user_id = response.json()["id"]

    response = pg_client.post(
        "/tasks",
        json={"title": "用户归属测试"},
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    engine, _ = create_database()

    try:
        with engine.connect() as conn:
            actual_user_id = conn.execute(
                text("""
                    SELECT user_id
                    FROM tasks
                    WHERE id = :task_id
                """),
                {"task_id": task_id},
            ).scalar_one()

        assert actual_user_id == user_id

    finally:
        engine.dispose()


# 9. 新增：验证多用户查询隔离
def test_pg_user_task_isolation(pg_client):

    # 用户 A 使用 Fixture 中的默认 JWT
    response = pg_client.post(
        "/tasks",
        json={"title": "User A task"},
    )

    assert response.status_code == 201

    # 创建用户 B
    user_b_id, headers_b = register_and_login(
        pg_client,
        "other_user",
    )

    response = pg_client.post(
        "/tasks",
        json={"title": "User B task"},
        headers=headers_b,
    )

    assert response.status_code == 201

    # 用户 A 查询自己的任务
    response_a = pg_client.get("/tasks")

    assert response_a.status_code == 200

    tasks_a = response_a.json()

    assert len(tasks_a) == 1
    assert tasks_a[0]["title"] == "User A task"

    # 用户 B 查询自己的任务
    response_b = pg_client.get(
        "/tasks",
        headers=headers_b,
    )

    assert response_b.status_code == 200

    tasks_b = response_b.json()

    assert len(tasks_b) == 1
    assert tasks_b[0]["title"] == "User B task"


# 10. 新增：验证跨用户操作限制
def test_pg_cross_user_access(pg_client):

    response = pg_client.post(
        "/tasks",
        json={"title": "User A task"},
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    _, headers_b = register_and_login(
        pg_client,
        "other_user",
    )

    # 用户 B 尝试修改用户 A 的任务
    response = pg_client.put(
        f"/tasks/{task_id}",
        json={"title": "Unauthorized update"},
        headers=headers_b,
    )

    assert response.status_code == 404

    # 用户 B 尝试完成用户 A 的任务
    response = pg_client.patch(
        f"/tasks/{task_id}/complete",
        headers=headers_b,
    )

    assert response.status_code == 404

    # 用户 B 尝试删除用户 A 的任务
    response = pg_client.delete(
        f"/tasks/{task_id}",
        headers=headers_b,
    )

    assert response.status_code == 404

    # 用户 A 的任务应该保持原样
    response = pg_client.get("/tasks")

    assert response.status_code == 200

    tasks = response.json()

    assert len(tasks) == 1
    assert tasks[0]["title"] == "User A task"
    assert tasks[0]["completed"] is False