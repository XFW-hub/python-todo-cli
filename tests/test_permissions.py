import pytest


def create_user_headers(client, username):
    response = client.post(
        "/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "12345678",
        },
    )

    assert response.status_code == 201

    response = client.post(
        "/auth/login",
        data={
            "username": username,
            "password": "12345678",
        },
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}"
    }


@pytest.fixture
def two_users(auth_client):
    headers_a = create_user_headers(
        auth_client, "alice"
    )

    headers_b = create_user_headers(
        auth_client, "bob"
    )

    return headers_a, headers_b


def test_user_can_only_read_own_tasks(
    auth_client,
    two_users,
):
    headers_a, headers_b = two_users

    response = auth_client.post(
        "/tasks",
        json={"title": "Alice task"},
        headers=headers_a,
    )
    assert response.status_code == 201

    response = auth_client.post(
        "/tasks",
        json={"title": "Bob task"},
        headers=headers_b,
    )
    assert response.status_code == 201

    response_a = auth_client.get(
        "/tasks",
        headers=headers_a,
    )

    response_b = auth_client.get(
        "/tasks",
        headers=headers_b,
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200

    tasks_a = response_a.json()
    tasks_b = response_b.json()

    assert len(tasks_a) == 1
    assert len(tasks_b) == 1

    assert tasks_a[0]["title"] == "Alice task"
    assert tasks_b[0]["title"] == "Bob task"

def test_cannot_delete_other_users_task(
    auth_client,
    two_users,
):
    headers_a, headers_b = two_users

    response = auth_client.post(
        "/tasks",
        json={"title": "Alice task"},
        headers=headers_a,
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    # Bob 尝试删除 Alice 的任务
    response = auth_client.delete(
        f"/tasks/{task_id}",
        headers=headers_b,
    )

    assert response.status_code == 404

    # 验证 Alice 的任务仍然存在
    response = auth_client.get(
        "/tasks",
        headers=headers_a,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

def test_cannot_update_other_users_task(
    auth_client,
    two_users,
):
    headers_a, headers_b = two_users

    response = auth_client.post(
        "/tasks",
        json={"title": "Original task"},
        headers=headers_a,
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    response = auth_client.put(
        f"/tasks/{task_id}",
        json={"title": "Modified task"},
        headers=headers_b,
    )

    assert response.status_code == 404

    response = auth_client.get(
        "/tasks",
        headers=headers_a,
    )

    assert response.status_code == 200
    assert response.json()[0]["title"] == "Original task"


def test_cannot_complete_other_users_task(
    auth_client,
    two_users,
):
    headers_a, headers_b = two_users

    response = auth_client.post(
        "/tasks",
        json={"title": "Alice task"},
        headers=headers_a,
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    response = auth_client.patch(
        f"/tasks/{task_id}/complete",
        headers=headers_b,
    )

    assert response.status_code == 404

    response = auth_client.get(
        "/tasks",
        headers=headers_a,
    )

    assert response.status_code == 200
    assert response.json()[0]["completed"] is False


def test_cannot_forge_task_owner(
    auth_client,
    two_users,
):
    headers_a, headers_b = two_users

    response = auth_client.get(
        "/auth/me",
        headers=headers_b,
    )

    assert response.status_code == 200
    user_b_id = response.json()["id"]

    response = auth_client.post(
        "/tasks",
        json={
            "title": "Forged task",
            "user_id": user_b_id,
        },
        headers=headers_a,
    )

    assert response.status_code == 201

    response_a = auth_client.get(
        "/tasks",
        headers=headers_a,
    )

    response_b = auth_client.get(
        "/tasks",
        headers=headers_b,
    )

    assert response_a.status_code == 200
    assert response_b.status_code == 200

    assert len(response_a.json()) == 1
    assert len(response_b.json()) == 0

@pytest.mark.parametrize(
    "method,url,kwargs",
    [
        ("GET", "/tasks", {}),
        (
            "POST",
            "/tasks",
            {"json": {"title": "test"}},
        ),
        (
            "PUT",
            "/tasks/1",
            {"json": {"title": "test"}},
        ),
        ("PATCH", "/tasks/1/complete", {}),
        ("DELETE", "/tasks/1", {}),
    ],
)
def test_unauthenticated_access(
    auth_client,
    method,
    url,
    kwargs,
):
    response = auth_client.request(
        method,
        url,
        **kwargs,
    )

    assert response.status_code == 401