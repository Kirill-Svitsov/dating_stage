"""Тесты мэтчей: отклик, принятие, отклонение, список.
Запуск: make test-file FILE=tests/test_matches.py
"""

from unittest.mock import MagicMock, patch

import pytest

from .conftest import create_full_profile, create_test_user, login_user
from .constants import (
    HTTP_BAD_REQUEST,
    HTTP_FORBIDDEN,
    HTTP_NOT_FOUND,
    HTTP_OK,
    MATCHES_ACCEPT,
    MATCHES_INCOMING,
    MATCHES_REJECT,
    MATCHES_RESPOND,
)

pytestmark = pytest.mark.asyncio


class TestMatches:
    """Тесты мэтчей и откликов"""

    async def test_respond_as_female_success(self, client):
        """Девушка успешно откликается на мужчину.
        Запуск:
        make test-func FUNC=tests/test_matches.py::TestMatches::test_respond_as_female_success
        """
        female = await create_test_user(client, "respond_female@example.com", gender="female")
        female_token = await login_user(client, "respond_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        male = await create_test_user(client, "respond_male@example.com", gender="male")
        male_token = await login_user(client, "respond_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_match.ai_status = None
                mock_create_like.return_value = (mock_match, False)

                resp = await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )
                assert resp.status_code == HTTP_OK
                assert "match_id" in resp.json() or "id" in resp.json()

    async def test_respond_as_male_forbidden(self, client):
        """Мужчина не может откликаться (только девушки).
        Запуск:
        make test-func FUNC=tests/test_matches.py::TestMatches::test_respond_as_male_forbidden
        """
        male = await create_test_user(client, "forbid_male@example.com", gender="male")
        token = await login_user(client, "forbid_male@example.com", male["password"])
        await create_full_profile(client, token, gender="male")

        female = await create_test_user(client, "forbid_female@example.com", gender="female")
        female_token = await login_user(client, "forbid_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        resp = await client.post(
            MATCHES_RESPOND.format(user_id=female["user_id"]),
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert resp.status_code == HTTP_FORBIDDEN

    async def test_respond_without_photos(self, client):
        """Девушка без фото не может откликаться.
        Запуск: make test-func FUNC=tests/test_matches.py::TestMatches::test_respond_without_photos
        """
        female = await create_test_user(client, "nophoto@example.com", gender="female")
        token = await login_user(client, "nophoto@example.com", female["password"])
        await create_full_profile(client, token, gender="female")

        male = await create_test_user(client, "nophoto_male@example.com", gender="male")
        male_token = await login_user(client, "nophoto_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = []
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            resp = await client.post(
                MATCHES_RESPOND.format(user_id=male["user_id"]),
                headers={"Authorization": f"Bearer {token}"},
                json={},
            )
            assert resp.status_code == HTTP_BAD_REQUEST
            assert "PHOTOS_REQUIRED" in resp.text

    async def test_respond_to_nonexistent_user(self, client):
        """Отклик на несуществующего пользователя возвращает 404.
        Запуск:
        make test-func FUNC=tests/test_matches.py::TestMatches::test_respond_to_nonexistent_user
        """
        female = await create_test_user(client, "invalid_user@example.com", gender="female")
        token = await login_user(client, "invalid_user@example.com", female["password"])
        await create_full_profile(client, token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            resp = await client.post(
                MATCHES_RESPOND.format(user_id=99999),
                headers={"Authorization": f"Bearer {token}"},
                json={},
            )
            assert resp.status_code in [HTTP_NOT_FOUND, HTTP_BAD_REQUEST]

    async def test_incoming_matches_for_male(self, client):
        """Мужчина получает список входящих откликов.
        Запуск:
        make test-func FUNC=tests/test_matches.py::TestMatches::test_incoming_matches_for_male
        """
        male = await create_test_user(client, "incoming_male@example.com", gender="male")
        male_token = await login_user(client, "incoming_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "incoming_female@example.com", gender="female")
        female_token = await login_user(client, "incoming_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_create_like.return_value = (mock_match, False)

                await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )

        with patch("api.v1.matches.matches_crud.get_incoming_matches") as mock_get_incoming:
            mock_get_incoming.return_value = ([], 0)
            resp = await client.get(
                MATCHES_INCOMING,
                headers={"Authorization": f"Bearer {male_token}"},
            )
            assert resp.status_code == HTTP_OK
            assert "items" in resp.json()

    async def test_accept_match(self, client):
        """Мужчина принимает отклик, создаётся чат.
        Запуск: make test-func FUNC=tests/test_matches.py::TestMatches::test_accept_match
        """
        male = await create_test_user(client, "accept_male@example.com", gender="male")
        male_token = await login_user(client, "accept_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "accept_female@example.com", gender="female")
        female_token = await login_user(client, "accept_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_create_like.return_value = (mock_match, False)

                await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )

                with patch("api.v1.matches.matches_crud.accept_match") as mock_accept:
                    mock_accept.return_value = mock_match
                    with patch(
                        "api.v1.matches.chat_crud.create_chat_from_match"
                    ) as mock_create_chat:
                        mock_chat = MagicMock()
                        mock_chat.id = 456
                        mock_create_chat.return_value = mock_chat
                        resp = await client.post(
                            MATCHES_ACCEPT.format(match_id=123),
                            headers={"Authorization": f"Bearer {male_token}"},
                        )
                        assert resp.status_code == HTTP_OK

    async def test_reject_match(self, client):
        """Мужчина отклоняет отклик.
        Запуск: make test-func FUNC=tests/test_matches.py::TestMatches::test_reject_match
        """
        male = await create_test_user(client, "reject_male@example.com", gender="male")
        male_token = await login_user(client, "reject_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "reject_female@example.com", gender="female")
        female_token = await login_user(client, "reject_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_create_like.return_value = (mock_match, False)

                await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )

                with patch("api.v1.matches.matches_crud.reject_match") as mock_reject:
                    mock_reject.return_value = mock_match
                    resp = await client.post(
                        MATCHES_REJECT.format(match_id=123),
                        headers={"Authorization": f"Bearer {male_token}"},
                    )
                    assert resp.status_code == HTTP_OK
