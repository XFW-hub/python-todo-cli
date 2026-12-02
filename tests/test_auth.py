import pytest

from security import (
    create_access_token,
    decode_access_token,
)


def register_user(
    client,
    username="tom",
    email="tom@example.com",
    password="12345678",
):
    return client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
    )


def login_user(
    client,
    username="tom",
    password="12345678",
):
    return client.post(
        "/auth/login",
        data={
            "username": username,
            "password": password,
        },
    )

def test_register_success(auth_client):
    response = register_user(auth_client)

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == "tom"
    assert data["email"] == "tom@example.com"
    assert "id" in data


def test_duplicate_username(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    response = register_user(
        auth_client,
        username="tom",
        email="other@example.com",
    )

    assert response.status_code == 409


def test_duplicate_email(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    response = register_user(
        auth_client,
        username="jack",
        email="tom@example.com",
    )

    assert response.status_code == 409


def test_short_password(auth_client):
    response = register_user(
        auth_client,
        password="123",
    )

    assert response.status_code == 422


def test_register_does_not_expose_password(auth_client):
    response = register_user(auth_client)

    assert response.status_code == 201

    data = response.json()

    assert "password" not in data
    assert "hashed_password" not in data
    assert "password_hash" not in data

def test_login_success(auth_client):
    registered = register_user(auth_client)
    assert registered.status_code == 201

    response = login_user(auth_client)

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"

    payload = decode_access_token(
        data["access_token"]
    )

    assert payload["sub"] == str(
        registered.json()["id"]
    )


def test_login_wrong_password(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    response = login_user(
        auth_client,
        password="wrongpassword",
    )

    assert response.status_code == 401


def test_login_nonexistent_user(auth_client):
    response = login_user(
        auth_client,
        username="unknown_user",
    )

    assert response.status_code == 401

def test_get_current_user(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    response = login_user(auth_client)
    assert response.status_code == 200

    token = response.json()["access_token"]

    response = auth_client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 200
    assert response.json()["username"] == "tom"
    assert "hashed_password" not in response.json()


def test_expired_token(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    user_id = response.json()["id"]

    token = create_access_token(
        user_id,
        expires_minutes=-1,
    )

    response = auth_client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 401


def test_tampered_token(auth_client):
    response = register_user(auth_client)
    assert response.status_code == 201

    response = login_user(auth_client)
    assert response.status_code == 200

    token = response.json()["access_token"]

    header, payload, signature = token.split(".")

    # 修改签名的第一个字符
    replacement = (
        "A" if signature[0] != "A" else "B"
    )

    signature = replacement + signature[1:]

    tampered_token = ".".join(
        [header, payload, signature]
    )

    response = auth_client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {tampered_token}"
        },
    )

    assert response.status_code == 401


def test_missing_token(auth_client):
    response = auth_client.get("/auth/me")

    assert response.status_code == 401