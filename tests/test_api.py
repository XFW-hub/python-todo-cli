import sqlite3
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from api import create_app


# 获取项目根目录
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def get_alembic_config():
    return Config(
        str(PROJECT_ROOT / "alembic.ini")
    )


def prepare_database(db_path, monkeypatch):
    # 确保使用独立的 SQLite 测试数据库
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.setenv("TODO_DB_PATH", str(db_path))

    # 禁用 Redis，避免影响真实缓存
    monkeypatch.delenv("REDIS_URL", raising=False)

    config = get_alembic_config()

    command.upgrade(config, "head")


def register_test_user(client):
    response = client.post(
        "/auth/register",
        json={
            "username": "test_user",
            "email": "test@example.com",
            "password": "12345678",
        },
    )

    assert response.status_code == 201, response.text

    return response.json()


def login_test_user(client):
    response = client.post(
        "/auth/login",
        data={
            "username": "test_user",
            "password": "12345678",
        },
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    # 为客户端设置默认认证请求头
    client.headers.update({
        "Authorization": f"Bearer {token}"
    })

    return token


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"

    prepare_database(db_path, monkeypatch)

    app = create_app(db_path)

    try:
        with TestClient(app) as client:

            # 注册测试用户
            register_test_user(client)

            # 登录并设置默认 JWT 请求头
            login_test_user(client)

            yield client

    finally:
        app.state.cache.close()
        app.state.SessionLocal.kw["bind"].dispose()


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_get_empty_tasks(client):
    response = client.get("/tasks")

    assert response.status_code == 200
    assert response.json() == []


def test_create_task(client):
    response = client.post(
        "/tasks",
        json={"title": "学习 FastAPI"},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["title"] == "学习 FastAPI"
    assert data["completed"] is False

    datetime.fromisoformat(data["created_at"])


def test_create_empty_task(client):
    response = client.post(
        "/tasks",
        json={"title": "   "},
    )

    assert response.status_code == 422


def test_delete_task(client):
    created = client.post(
        "/tasks",
        json={"title": "学习 Docker"},
    )

    assert created.status_code == 201

    task_id = created.json()["id"]

    response = client.delete(
        f"/tasks/{task_id}"
    )

    assert response.status_code == 200
    assert client.get("/tasks").json() == []


def test_delete_missing_task(client):
    response = client.delete("/tasks/99")

    assert response.status_code == 404


def test_api_persistence(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"

    prepare_database(db_path, monkeypatch)

    # 第一个应用实例
    app1 = create_app(db_path)

    try:
        with TestClient(app1) as client1:
            register_test_user(client1)
            login_test_user(client1)

            response = client1.post(
                "/tasks",
                json={"title": "学习 CI/CD"},
            )

            assert response.status_code == 201

    finally:
        app1.state.cache.close()
        app1.state.SessionLocal.kw["bind"].dispose()

    # 第二个应用实例，使用同一个数据库
    app2 = create_app(db_path)

    try:
        with TestClient(app2) as client2:

            # 用户已经存在，只需要重新登录
            login_test_user(client2)

            response = client2.get("/tasks")

            assert response.status_code == 200

            tasks = response.json()

            assert len(tasks) == 1
            assert tasks[0]["title"] == "学习 CI/CD"

    finally:
        app2.state.cache.close()
        app2.state.SessionLocal.kw["bind"].dispose()


def test_stable_task_ids(client):
    for title in ["任务A", "任务B", "任务C"]:
        response = client.post(
            "/tasks",
            json={"title": title},
        )

        assert response.status_code == 201

    response = client.delete("/tasks/2")
    assert response.status_code == 200

    tasks = client.get("/tasks").json()

    assert [task["id"] for task in tasks] == [1, 3]

    response = client.post(
        "/tasks",
        json={"title": "任务D"},
    )

    assert response.status_code == 201
    assert response.json()["id"] == 4


def test_update_task(client):
    response = client.post(
        "/tasks",
        json={"title": "旧任务"},
    )

    assert response.status_code == 201

    created = response.json()

    response = client.put(
        f"/tasks/{created['id']}",
        json={"title": "新任务"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "新任务"


def test_update_missing_task(client):
    response = client.put(
        "/tasks/999",
        json={"title": "不存在"},
    )

    assert response.status_code == 404


def test_complete_task(client):
    response = client.post(
        "/tasks",
        json={"title": "完成测试"},
    )

    assert response.status_code == 201

    created = response.json()

    task_id = created["id"]

    response = client.patch(
        f"/tasks/{task_id}/complete"
    )

    assert response.status_code == 200
    assert response.json()["completed"] is True

    tasks = client.get("/tasks").json()

    assert tasks[0]["completed"] is True


def test_complete_missing_task(client):
    response = client.patch(
        "/tasks/999/complete"
    )

    assert response.status_code == 404


def test_migration_preserves_existing_tasks(
    tmp_path, monkeypatch
):
    db_path = tmp_path / "old_tasks.db"

    monkeypatch.delenv("DB_HOST", raising=False)

    monkeypatch.setenv(
        "TODO_DB_PATH",
        str(db_path),
    )

    config = get_alembic_config()

    # 先创建旧版本数据库
    command.upgrade(config, "baseline_tasks")

    with sqlite3.connect(db_path) as con:
        con.execute(
            "INSERT INTO tasks (title) VALUES (?)",
            ("历史任务",),
        )
        con.commit()

    # 从旧版本升级到最新版本
    command.upgrade(config, "head")

    with sqlite3.connect(db_path) as con:
        row = con.execute(
            """
            SELECT id, title, completed, created_at
            FROM tasks
            WHERE title = ?
            """,
            ("历史任务",),
        ).fetchone()

    assert row is not None
    assert row[0] == 1
    assert row[1] == "历史任务"
    assert row[2] == 0
    assert row[3] is not None