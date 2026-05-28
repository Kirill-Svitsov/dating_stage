"""Тесты пользователей: профиль, обновление данных, публичный профиль,
управление фото, приватность, жалобы.
Запуск: make test-file FILE=tests/test_users.py
"""

import pytest
from starlette import status

from .conftest import create_full_profile, create_test_user, login_user
from .constants import (
    FEMALE_PROFILE_DATA,
    HTTP_BAD_REQUEST,
    HTTP_FORBIDDEN,
    HTTP_NOT_FOUND,
    HTTP_OK,
    MALE_PROFILE_DATA,
    USERS_ME,
    USERS_ME_MISSING_FIELDS,
    USERS_ME_PROFILE_FULL,
    USERS_PUBLIC_PROFILE,
)

pytestmark = pytest.mark.asyncio


class TestUserProfile:
    """Тесты профиля пользователя"""

    async def test_get_me_authenticated(self, client):
        """Авторизованный пользователь получает свои данные.
        Запуск: make test-func FUNC=tests/test_users.py::TestUserProfile::test_get_me_authenticated
        """
        user = await create_test_user(client, "getme@example.com")
        token = await login_user(client, "getme@example.com", user["password"])

        resp = await client.get(
            USERS_ME,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["user"]["email"] == "getme@example.com"
        assert resp.json()["user"]["id"] == user["user_id"]

    async def test_get_me_unauthenticated(self, client):
        """Неавторизованный запрос отклоняется."""
        resp = await client.get(USERS_ME)
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert "UNAUTHORIZED" in resp.text

    async def test_create_full_profile_female(self, client):
        """Женщина заполняет полный профиль одним запросом."""
        user = await create_test_user(client, "full_female@example.com", gender="female")
        token = await login_user(client, "full_female@example.com", user["password"])

        resp = await client.post(
            USERS_ME_PROFILE_FULL,
            json=FEMALE_PROFILE_DATA,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["first_name"] == "Анна"

    async def test_create_full_profile_male(self, client):
        """Мужчина заполняет полный профиль одним запросом."""
        user = await create_test_user(client, "full_male@example.com", gender="male")
        token = await login_user(client, "full_male@example.com", user["password"])

        resp = await client.post(
            USERS_ME_PROFILE_FULL,
            json=MALE_PROFILE_DATA,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["first_name"] == "Александр"

    async def test_missing_fields_before_profile(self, client):
        """До создания профиля возвращается информация о его отсутствии."""
        user = await create_test_user(client, "missing@example.com")
        token = await login_user(client, "missing@example.com", user["password"])

        resp = await client.get(
            USERS_ME_MISSING_FIELDS,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json().get("is_complete") == False
        assert resp.json().get("completion_percentage", 0) == 0
        assert resp.json().get("message") == "Профиль не создан"

    async def test_missing_fields_after_profile(self, client):
        """После заполнения профиля остаются только фото и голосовое сообщение."""
        user = await create_test_user(client, "complete@example.com", gender="female")
        token = await login_user(client, "complete@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.get(
            USERS_ME_MISSING_FIELDS,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK

        missing_fields = resp.json().get("missing_fields", [])
        missing_field_names = [f.get("field") for f in missing_fields]

        assert "photos" in missing_field_names
        assert "voice_message_url" in missing_field_names

    async def test_public_profile_success(self, client):
        """Получение публичного профиля другого пользователя."""
        male = await create_test_user(client, "public_male@example.com", gender="male")
        male_token = await login_user(client, "public_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "public_female@example.com", gender="female")
        female_token = await login_user(client, "public_female@example.com", female["password"])

        resp = await client.get(
            USERS_PUBLIC_PROFILE.format(user_id=male["user_id"]),
            headers={"Authorization": f"Bearer {female_token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["first_name"] == "Александр"
        assert resp.json()["gender"] == "male"

    async def test_public_profile_not_found(self, client):
        """Запрос несуществующего пользователя возвращает 404."""
        female = await create_test_user(client, "notfound@example.com", gender="female")
        token = await login_user(client, "notfound@example.com", female["password"])

        resp = await client.get(
            USERS_PUBLIC_PROFILE.format(user_id=99999),
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert "NOT_FOUND" in resp.text


class TestUserPhotos:
    """Тесты управления фото и голосовыми сообщениями"""

    async def test_get_voice_message_empty(self, client):
        """Получение голосового сообщения когда его нет."""
        user = await create_test_user(client, "no_voice@example.com", gender="female")
        token = await login_user(client, "no_voice@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.get(
            "/api/v1/users/me/profile/voice",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json().get("voice_message_url") is None

    async def test_update_voice_message(self, client):
        """Обновление голосового сообщения."""
        user = await create_test_user(client, "update_voice@example.com", gender="female")
        token = await login_user(client, "update_voice@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.patch(
            "/api/v1/users/me/profile/voice",
            headers={"Authorization": f"Bearer {token}"},
            json={"voice_message_url": "https://example.com/voice.mp3"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["voice_message_url"] == "https://example.com/voice.mp3"

    async def test_delete_voice_message(self, client):
        """Удаление голосового сообщения."""
        user = await create_test_user(client, "delete_voice@example.com", gender="female")
        token = await login_user(client, "delete_voice@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        await client.patch(
            "/api/v1/users/me/profile/voice",
            headers={"Authorization": f"Bearer {token}"},
            json={"voice_message_url": "https://example.com/voice.mp3"},
        )

        resp = await client.patch(
            "/api/v1/users/me/profile/voice",
            headers={"Authorization": f"Bearer {token}"},
            json={"voice_message_url": None},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["voice_message_url"] is None

    async def test_update_photos_visibility_male(self, client):
        """Мужчина переключает видимость фото."""
        male = await create_test_user(client, "visibility_male@example.com", gender="male")
        token = await login_user(client, "visibility_male@example.com", male["password"])
        await create_full_profile(client, token, gender="male")

        resp = await client.patch(
            "/api/v1/users/me/profile/photos-visibility?is_public=false",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_photos_public"] is False

        resp = await client.patch(
            "/api/v1/users/me/profile/photos-visibility?is_public=true",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_photos_public"] is True

    async def test_get_photos_visibility_male(self, client):
        """Мужчина получает настройки видимости фото."""
        male = await create_test_user(client, "get_visibility@example.com", gender="male")
        token = await login_user(client, "get_visibility@example.com", male["password"])
        await create_full_profile(client, token, gender="male")

        resp = await client.get(
            "/api/v1/users/me/profile/photos-visibility",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "is_photos_public" in resp.json()

    async def test_photos_visibility_female_forbidden(self, client):
        """Девушка не может управлять видимостью фото."""
        female = await create_test_user(client, "visibility_female@example.com", gender="female")
        token = await login_user(client, "visibility_female@example.com", female["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.patch(
            "/api/v1/users/me/profile/photos-visibility?is_public=false",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_FORBIDDEN


class TestUserPrivacy:
    """Тесты приватности профиля"""

    async def test_hide_profile(self, client):
        """Скрытие профиля."""
        user = await create_test_user(client, "hide@example.com", gender="female")
        token = await login_user(client, "hide@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.post(
            "/api/v1/users/me/profile/hide",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_hidden"] is True

    async def test_show_profile(self, client):
        """Показ профиля."""
        user = await create_test_user(client, "show@example.com", gender="female")
        token = await login_user(client, "show@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        await client.post(
            "/api/v1/users/me/profile/hide",
            headers={"Authorization": f"Bearer {token}"},
        )

        resp = await client.post(
            "/api/v1/users/me/profile/show",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_hidden"] is False


class TestUserReports:
    """Тесты жалоб на пользователей"""

    async def test_report_user_success(self, client):
        """Успешная жалоба на пользователя."""
        reporter = await create_test_user(client, "reporter@example.com", gender="female")
        reporter_token = await login_user(client, "reporter@example.com", reporter["password"])
        await create_full_profile(client, reporter_token, gender="female")

        target = await create_test_user(client, "target@example.com", gender="male")
        await login_user(client, "target@example.com", target["password"])
        await create_full_profile(
            client,
            await login_user(client, "target@example.com", target["password"]),
            gender="male",
        )

        resp = await client.post(
            f"/api/v1/users/{target['user_id']}/report",
            headers={"Authorization": f"Bearer {reporter_token}"},
            json={"reason": "spam"},
        )
        assert resp.status_code == HTTP_OK
        assert "reason" in resp.json()

    async def test_report_self_forbidden(self, client):
        """Нельзя пожаловаться на себя."""
        user = await create_test_user(client, "self_report@example.com", gender="female")
        token = await login_user(client, "self_report@example.com", user["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.post(
            f"/api/v1/users/{user['user_id']}/report",
            headers={"Authorization": f"Bearer {token}"},
            json={"reason": "spam"},
        )
        assert resp.status_code == HTTP_BAD_REQUEST

    async def test_report_nonexistent_user(self, client):
        """Жалоба на несуществующего пользователя."""
        reporter = await create_test_user(client, "report_nonexistent@example.com", gender="female")
        token = await login_user(client, "report_nonexistent@example.com", reporter["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.post(
            "/api/v1/users/99999/report",
            headers={"Authorization": f"Bearer {token}"},
            json={"reason": "spam"},
        )
        assert resp.status_code == HTTP_NOT_FOUND


class TestUserOnboarding:
    """Тесты онбординга"""

    async def test_get_onboarding_status(self, client):
        """Получение статуса онбординга."""
        user = await create_test_user(client, "onboarding_status@example.com", gender="female")
        token = await login_user(client, "onboarding_status@example.com", user["password"])

        resp = await client.get(
            "/api/v1/users/me/onboarding/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "total_steps" in resp.json()
        assert "completed_steps" in resp.json()
        assert "current_step" in resp.json()

    async def test_get_onboarding_steps(self, client):
        """Получение списка шагов онбординга."""
        user = await create_test_user(client, "onboarding_steps@example.com", gender="female")
        token = await login_user(client, "onboarding_steps@example.com", user["password"])

        resp = await client.get(
            "/api/v1/users/me/onboarding/steps",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "steps" in resp.json()


class TestUserPassword:
    """Тесты смены пароля"""

    async def test_change_password_success(self, client):
        """Успешная смена пароля."""
        user = await create_test_user(client, "change_pass@example.com", gender="female")
        token = await login_user(client, "change_pass@example.com", user["password"])

        resp = await client.post(
            "/api/v1/users/me/password",
            headers={"Authorization": f"Bearer {token}"},
            json={"old_password": user["password"], "new_password": "NewPass456!"},
        )
        assert resp.status_code == HTTP_OK
        assert "Пароль успешно изменен" in resp.json()["message"]

    async def test_change_password_wrong_old(self, client):
        """Смена пароля с неверным старым паролем."""
        user = await create_test_user(client, "wrong_old@example.com", gender="female")
        token = await login_user(client, "wrong_old@example.com", user["password"])

        resp = await client.post(
            "/api/v1/users/me/password",
            headers={"Authorization": f"Bearer {token}"},
            json={"old_password": "WrongPass123!", "new_password": "NewPass456!"},
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "INVALID_OLD_PASSWORD" in resp.text
