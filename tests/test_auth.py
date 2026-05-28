"""Тесты аутентификации: регистрация, вход, подтверждение email.
Запуск: make test-file FILE=tests/test_auth.py
Запуск конкретного теста: make test-func FUNC=tests/test_auth.py::TestAuth::test_register_success
"""

import hashlib

import pytest
from starlette import status

from .conftest import create_test_user, login_user, verify_user_by_email
from .constants import (
    AUTH_LOGIN,
    AUTH_LOGOUT,
    AUTH_REGISTER,
    AUTH_VERIFY_EMAIL,
    HTTP_BAD_REQUEST,
    HTTP_CREATED,
    HTTP_FORBIDDEN,
    HTTP_OK,
    HTTP_UNAUTHORIZED,
    TEST_PASSWORD,
)

pytestmark = pytest.mark.asyncio


class TestAuth:
    """Тесты регистрации и входа"""

    async def test_register_success(self, client):
        """Успешная регистрация нового пользователя.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_register_success
        """
        unique_phone = f"+7999{hashlib.md5(b'newuser').hexdigest()[:10]}"
        resp = await client.post(
            AUTH_REGISTER,
            json={
                "email": "newuser@example.com",
                "password": TEST_PASSWORD,
                "confirm_password": TEST_PASSWORD,
                "gender": "female",
                "phone": unique_phone,
            },
        )
        assert resp.status_code == HTTP_CREATED
        data = resp.json()
        assert "user_id" in data
        assert "Пользователь создан" in data["message"]

    async def test_register_duplicate_email(self, client):
        """Регистрация с уже существующим email возвращает ошибку.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_register_duplicate_email
        """
        unique_phone = f"+7999{hashlib.md5(b'dup1').hexdigest()[:10]}"
        await create_test_user(client, "duplicate@example.com", phone=unique_phone)
        unique_phone2 = f"+7999{hashlib.md5(b'dup2').hexdigest()[:10]}"
        resp = await client.post(
            AUTH_REGISTER,
            json={
                "email": "duplicate@example.com",
                "password": TEST_PASSWORD,
                "confirm_password": TEST_PASSWORD,
                "gender": "female",
                "phone": unique_phone2,
            },
        )
        assert resp.status_code == HTTP_BAD_REQUEST
        assert "EMAIL_ALREADY_EXISTS" in resp.text

    async def test_register_weak_password(self, client):
        """Регистрация со слабым паролем — валидация на уровне Pydantic.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_register_weak_password
        """
        unique_phone = f"+7999{hashlib.md5(b'weak').hexdigest()[:10]}"
        register_data = {
            "email": "weak@example.com",
            "password": "123",
            "confirm_password": "123",
            "gender": "female",
            "phone": unique_phone,
        }
        resp = await client.post(AUTH_REGISTER, json=register_data)
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_register_password_mismatch(self, client):
        """Регистрация с несовпадающими паролями — валидация Pydantic.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_register_password_mismatch
        """
        unique_phone = f"+7999{hashlib.md5(b'mismatch').hexdigest()[:10]}"
        register_data = {
            "email": "mismatch@example.com",
            "password": "Test123!",
            "confirm_password": "Different123!",
            "gender": "female",
            "phone": unique_phone,
        }
        resp = await client.post(AUTH_REGISTER, json=register_data)
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_login_success(self, client):
        """Успешный вход в систему.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_login_success
        """
        unique_phone = f"+7999{hashlib.md5(b'login').hexdigest()[:10]}"
        await create_test_user(client, "login@example.com", phone=unique_phone)
        await verify_user_by_email("login@example.com")
        resp = await client.post(
            AUTH_LOGIN,
            json={"login": "login@example.com", "password": TEST_PASSWORD},
        )
        assert resp.status_code == HTTP_OK
        data = resp.json()
        assert "access_token" in data
        assert "user_id" in data
        assert "access_token" in resp.cookies

    async def test_logout_success(self, client):
        """Успешный выход из системы.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_logout_success
        """
        unique_phone = f"+7999{hashlib.md5(b'logout').hexdigest()[:10]}"
        await create_test_user(client, "logout@example.com", phone=unique_phone)
        await verify_user_by_email("logout@example.com")
        token = await login_user(client, "logout@example.com", TEST_PASSWORD)
        resp = await client.post(
            AUTH_LOGOUT,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "access_token" not in resp.cookies or resp.cookies.get("access_token") == ""

    async def test_login_wrong_password(self, client):
        """Неверный пароль — доступ запрещён.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_login_wrong_password
        """
        unique_phone = f"+7999{hashlib.md5(b'wrong').hexdigest()[:10]}"
        await create_test_user(client, "wrongpass@example.com", phone=unique_phone)
        await verify_user_by_email("wrongpass@example.com")
        resp = await client.post(
            AUTH_LOGIN,
            json={"login": "wrongpass@example.com", "password": "WrongPass123!"},
        )
        assert resp.status_code == HTTP_UNAUTHORIZED
        assert "INVALID_CREDENTIALS" in resp.text

    async def test_login_nonexistent_user(self, client):
        """Пользователь не существует — ошибка авторизации.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_login_nonexistent_user
        """
        resp = await client.post(
            AUTH_LOGIN,
            json={"login": "nonexistent@example.com", "password": TEST_PASSWORD},
        )
        assert resp.status_code == HTTP_UNAUTHORIZED
        assert "INVALID_CREDENTIALS" in resp.text

    async def test_login_not_activated(self, client):
        """Вход с неподтверждённым email.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_login_not_activated
        """
        unique_phone = f"+7999{hashlib.md5(b'notactive').hexdigest()[:10]}"
        register_data = {
            "email": "notactive@example.com",
            "password": TEST_PASSWORD,
            "confirm_password": TEST_PASSWORD,
            "gender": "female",
            "phone": unique_phone,
        }
        resp = await client.post(AUTH_REGISTER, json=register_data)
        assert resp.status_code == HTTP_CREATED
        resp = await client.post(
            AUTH_LOGIN,
            json={"login": "notactive@example.com", "password": TEST_PASSWORD},
        )
        assert resp.status_code in [HTTP_FORBIDDEN, 403]
        assert "ACTIVATED" in resp.text or "VERIFIED" in resp.text or "EMAIL" in resp.text

    async def test_verify_email_success(self, client):
        """Успешное подтверждение email.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_verify_email_success
        """
        unique_phone = f"+7999{hashlib.md5(b'verify').hexdigest()[:10]}"
        reg_resp = await client.post(
            AUTH_REGISTER,
            json={
                "email": "verify@example.com",
                "password": TEST_PASSWORD,
                "confirm_password": TEST_PASSWORD,
                "gender": "female",
                "phone": unique_phone,
            },
        )
        assert reg_resp.status_code == HTTP_CREATED
        resp = await client.post(
            AUTH_VERIFY_EMAIL,
            json={"email": "verify@example.com", "code": "123456"},
        )
        assert resp.status_code in [HTTP_OK, 200]
        data = resp.json()
        assert "message" in data or "Email подтвержден" in str(data)

    async def test_verify_email_invalid_code(self, client):
        """Неверный код подтверждения — валидация внутри эндпоинта.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_verify_email_invalid_code
        """
        resp = await client.post(
            AUTH_VERIFY_EMAIL,
            json={"email": "test@example.com", "code": "abc"},
        )
        assert resp.status_code == HTTP_BAD_REQUEST
        assert "INVALID" in resp.text or "код" in resp.text.lower() or "6" in resp.text

    async def test_check_username_available(self, client):
        """Проверка доступного username.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_check_username_available
        """
        resp = await client.get("/api/v1/auth/check/username/freeuser123")
        assert resp.status_code == HTTP_OK
        data = resp.json()
        assert data["username"] == "freeuser123"
        assert data["available"] is True

    async def test_check_email_available(self, client):
        """Проверка доступного email.
        Запуск: make test-func FUNC=tests/test_auth.py::TestAuth::test_check_email_available
        """
        resp = await client.get("/api/v1/auth/check/email/free@example.com")
        assert resp.status_code == HTTP_OK
        data = resp.json()
        assert data["email"] == "free@example.com"
        assert data["available"] is True
