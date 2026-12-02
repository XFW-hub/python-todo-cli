import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from cache import TaskCache, get_tasks_key
from api import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REDIS_URL = "redis://127.0.0.1:6380/0"

USER_ID = 1
OTHER_USER_ID = 2


pytestmark = [
    pytest.mark.redis,
    pytest.mark.skipif(
        os.getenv("RUN_REDIS_TESTS") != "1",
        reason="Redis tests are disabled",
    ),
]


# 1. Redis 测试 Fixture
@pytest.fixture
def task_cache():
    cache = TaskCache(
        url=REDIS_URL,
        ttl=60,
    )

    try:
        cache.client.ping()

        # 清理测试用户的缓存
        cache.invalidate(USER_ID)
        cache.invalidate(OTHER_USER_ID)

        yield cache

    finally:
        cache.invalidate(USER_ID)
        cache.invalidate(OTHER_USER_ID)
        cache.close()


# 2. 测试缓存未命中
def test_cache_miss(task_cache):
    assert task_cache.get_tasks(USER_ID) is None


# 3. 测试缓存命中
def test_cache_hit(task_cache):
    tasks = [
        {"id": 1, "title": "Redis test"}
    ]

    task_cache.set_tasks(USER_ID, tasks)

    assert task_cache.get_tasks(USER_ID) == tasks


# 4. 测试空列表缓存
def test_cache_empty_list(task_cache):
    task_cache.set_tasks(USER_ID, [])

    assert task_cache.get_tasks(USER_ID) == []


# 5. 测试缓存过期时间
def test_cache_ttl(task_cache):
    task_cache.set_tasks(USER_ID, [])

    ttl = task_cache.client.ttl(
        get_tasks_key(USER_ID)
    )

    assert 0 < ttl <= 60


# 6. 测试缓存失效
def test_cache_invalidation(task_cache):
    task_cache.set_tasks(
        USER_ID,
        [
            {"id": 1, "title": "Old task"}
        ],
    )

    task_cache.invalidate(USER_ID)

    assert task_cache.get_tasks(USER_ID) is None


# 7. 测试 Redis 未启用
def test_cache_disabled():
    cache = TaskCache(url=None)

    try:
        assert cache.get_tasks(USER_ID) is None

        cache.set_tasks(USER_ID, [])
        cache.invalidate(USER_ID)

    finally:
        cache.close()


# 8. 测试 Redis 故障降级
def test_cache_unavailable():
    cache = TaskCache(
        url="redis://127.0.0.1:1/0"
    )

    try:
        assert cache.get_tasks(USER_ID) is None

        cache.set_tasks(USER_ID, [])
        cache.invalidate(USER_ID)

    finally:
        cache.close()


# 9. 新增：测试不同用户的缓存相互独立
def test_cache_user_isolation(task_cache):
    tasks_a = [
        {"id": 1, "title": "Alice task"}
    ]

    tasks_b = [
        {"id": 2, "title": "Bob task"}
    ]

    task_cache.set_tasks(USER_ID, tasks_a)
    task_cache.set_tasks(OTHER_USER_ID, tasks_b)

    assert task_cache.get_tasks(USER_ID) == tasks_a

    assert task_cache.get_tasks(
        OTHER_USER_ID
    ) == tasks_b


# 10. 新增：测试缓存失效不会影响其他用户
def test_cache_invalidation_isolation(task_cache):
    tasks_a = [
        {"id": 1, "title": "Alice task"}
    ]

    tasks_b = [
        {"id": 2, "title": "Bob task"}
    ]

    task_cache.set_tasks(USER_ID, tasks_a)
    task_cache.set_tasks(OTHER_USER_ID, tasks_b)

    # 仅删除用户 A 的缓存
    task_cache.invalidate(USER_ID)

    assert task_cache.get_tasks(USER_ID) is None

    # 用户 B 的缓存不受影响
    assert task_cache.get_tasks(
        OTHER_USER_ID
    ) == tasks_b


# 11. 注册并登录测试用户的辅助函数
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


# 12. API 测试 Fixture
@pytest.fixture
def cache_api_client(
    task_cache,
    tmp_path,
    monkeypatch,
):
    db_path = tmp_path / "cache_test.db"

    # 使用独立的 SQLite 数据库
    monkeypatch.delenv(
        "DB_HOST",
        raising=False,
    )

    monkeypatch.setenv(
        "TODO_DB_PATH",
        str(db_path),
    )

    monkeypatch.setenv(
        "REDIS_URL",
        REDIS_URL,
    )

    # 使用绝对路径读取 Alembic 配置
    config = Config(
        str(PROJECT_ROOT / "alembic.ini")
    )

    command.upgrade(config, "head")

    app = create_app(db_path)

    try:
        with TestClient(app) as client:
            yield client

    finally:
        app.state.cache.close()

        app.state.SessionLocal.kw[
            "bind"
        ].dispose()


# 13. 测试 API 与 Redis 缓存一致性
def test_api_cache_consistency(
    task_cache,
    cache_api_client,
):
    client = cache_api_client

    user_id, headers = register_and_login(
        client,
        "alice",
    )

    task_cache.invalidate(user_id)

    try:
        # 第一次查询，数据库为空
        response = client.get(
            "/tasks",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json() == []

        assert task_cache.get_tasks(user_id) == []

        # 创建任务
        response = client.post(
            "/tasks",
            json={"title": "New task"},
            headers=headers,
        )

        assert response.status_code == 201

        # 新增任务后，旧缓存必须失效
        assert task_cache.get_tasks(user_id) is None

        # 再次查询任务
        response = client.get(
            "/tasks",
            headers=headers,
        )

        assert response.status_code == 200

        tasks = response.json()

        assert len(tasks) == 1
        assert tasks[0]["title"] == "New task"

        # 查询后重新建立缓存
        assert task_cache.get_tasks(user_id) == tasks

    finally:
        task_cache.invalidate(user_id)


# 14. 新增：API 层面的多用户缓存隔离测试
def test_api_cache_user_isolation(
    task_cache,
    cache_api_client,
):
    client = cache_api_client

    user_a_id, headers_a = register_and_login(
        client,
        "alice",
    )

    user_b_id, headers_b = register_and_login(
        client,
        "bob",
    )

    task_cache.invalidate(user_a_id)
    task_cache.invalidate(user_b_id)

    try:
        # 用户 A 创建任务
        response = client.post(
            "/tasks",
            json={"title": "Alice task"},
            headers=headers_a,
        )

        assert response.status_code == 201

        # 用户 B 创建任务
        response = client.post(
            "/tasks",
            json={"title": "Bob task"},
            headers=headers_b,
        )

        assert response.status_code == 201

        # 用户 A 查询并建立缓存
        response_a = client.get(
            "/tasks",
            headers=headers_a,
        )

        assert response_a.status_code == 200

        tasks_a = response_a.json()

        assert len(tasks_a) == 1
        assert tasks_a[0]["title"] == "Alice task"

        # 用户 B 查询并建立缓存
        response_b = client.get(
            "/tasks",
            headers=headers_b,
        )

        assert response_b.status_code == 200

        tasks_b = response_b.json()

        assert len(tasks_b) == 1
        assert tasks_b[0]["title"] == "Bob task"

        # 验证 Redis 中的缓存相互独立
        assert task_cache.get_tasks(
            user_a_id
        ) == tasks_a

        assert task_cache.get_tasks(
            user_b_id
        ) == tasks_b

        # 再次请求，验证缓存命中时仍然隔离
        assert client.get(
            "/tasks",
            headers=headers_a,
        ).json() == tasks_a

        assert client.get(
            "/tasks",
            headers=headers_b,
        ).json() == tasks_b

        # 用户 A 新增任务
        response = client.post(
            "/tasks",
            json={"title": "Alice new task"},
            headers=headers_a,
        )

        assert response.status_code == 201

        # 用户 A 的缓存失效
        assert task_cache.get_tasks(
            user_a_id
        ) is None

        # 用户 B 的缓存不受影响
        assert task_cache.get_tasks(
            user_b_id
        ) == tasks_b

    finally:
        task_cache.invalidate(user_a_id)
        task_cache.invalidate(user_b_id)