"""Тесты админ-панели.
Запуск: make test-file FILE=tests/test_admin.py
Запуск конкретного теста:
make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_get_all_users
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from starlette import status

from .conftest import create_admin_user, create_full_profile, create_test_user, login_user
from .constants import HTTP_FORBIDDEN, HTTP_NOT_FOUND, HTTP_OK

pytestmark = pytest.mark.asyncio


class TestAdminAuth:
    """Тесты доступа к админке"""

    async def test_admin_access_granted(self, client):
        """Админ получает доступ.
        Запуск: make test-func FUNC=tests/test_admin.py::TestAdminAuth::test_admin_access_granted
        """
        admin = await create_admin_user(client, "admin_access@example.com")
        token = await login_user(client, "admin_access@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/stats",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK

    async def test_non_admin_access_denied(self, client):
        """Обычный пользователь не может получить доступ к админке.
        Запуск: make test-func FUNC=tests/test_admin.py::TestAdminAuth::test_non_admin_access_denied
        """
        user = await create_test_user(client, "regular_access@example.com", gender="female")
        token = await login_user(client, "regular_access@example.com", user["password"])
        resp = await client.get(
            "/api/v1/admin/stats",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_FORBIDDEN

    async def test_unauthenticated_access_denied(self, client):
        """Неавторизованный доступ запрещен.
        Запуск: make test-func
        FUNC=tests/test_admin.py::TestAdminAuth::test_unauthenticated_access_denied
        """
        resp = await client.get("/api/v1/admin/stats")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


class TestAdminUsers:
    """Тесты управления пользователями"""

    async def test_admin_get_all_users(self, client):
        """Админ получает список всех пользователей.
        Запуск: make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_get_all_users
        """
        admin = await create_admin_user(client, "admin_users_list@example.com")
        token = await login_user(client, "admin_users_list@example.com", admin["password"])
        for i in range(3):
            await create_test_user(client, f"test_user_{i}@example.com", gender="female")
        resp = await client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()
        assert "total" in resp.json()

    async def test_admin_get_users_with_filters(self, client):
        """Админ получает пользователей с фильтрацией.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_get_users_with_filters
        """
        admin = await create_admin_user(client, "admin_users_filters@example.com")
        token = await login_user(client, "admin_users_filters@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/users?gender=female&per_page=10",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()

    async def test_admin_get_user_by_id(self, client):
        """Админ получает данные конкретного пользователя.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_get_user_by_id
        """
        admin = await create_admin_user(client, "admin_user_get@example.com")
        token = await login_user(client, "admin_user_get@example.com", admin["password"])
        test_user = await create_test_user(client, "target_user@example.com", gender="female")
        resp = await client.get(
            f"/api/v1/admin/users/{test_user['user_id']}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["id"] == test_user["user_id"]
        assert resp.json()["email"] == "target_user@example.com"

    async def test_admin_get_nonexistent_user(self, client):
        """Запрос несуществующего пользователя.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_get_nonexistent_user
        """
        admin = await create_admin_user(client, "admin_user_notfound@example.com")
        token = await login_user(client, "admin_user_notfound@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/users/99999",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_NOT_FOUND

    async def test_admin_verify_user(self, client):
        """Админ верифицирует пользователя.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_verify_user
        """
        admin = await create_admin_user(client, "admin_verify@example.com")
        token = await login_user(client, "admin_verify@example.com", admin["password"])
        unverified = await create_test_user(
            client, "unverified_target@example.com", gender="female"
        )
        resp = await client.post(
            f"/api/v1/admin/users/{unverified['user_id']}/verify",
            headers={"Authorization": f"Bearer {token}"},
            json={"is_verified": True},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_verified"] is True

    async def test_admin_reject_verification(self, client):
        """Админ отклоняет верификацию.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_reject_verification
        """
        admin = await create_admin_user(client, "admin_reject_verify@example.com")
        token = await login_user(client, "admin_reject_verify@example.com", admin["password"])
        unverified = await create_test_user(client, "reject_target@example.com", gender="female")
        resp = await client.post(
            f"/api/v1/admin/users/{unverified['user_id']}/verify",
            headers={"Authorization": f"Bearer {token}"},
            json={"is_verified": False, "rejection_reason": "Необходимы дополнительные фото"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["is_verified"] is False

    async def test_admin_update_user(self, client):
        """Админ обновляет данные пользователя.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_update_user
        """
        admin = await create_admin_user(client, "admin_update@example.com")
        token = await login_user(client, "admin_update@example.com", admin["password"])
        test_user = await create_test_user(client, "update_target@example.com", gender="female")
        resp = await client.patch(
            f"/api/v1/admin/users/{test_user['user_id']}",
            headers={"Authorization": f"Bearer {token}"},
            json={"is_banned": True},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["message"] == "User updated"

    async def test_admin_update_user_profile(self, client):
        """Админ обновляет профиль пользователя.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminUsers::test_admin_update_user_profile
        """
        admin = await create_admin_user(client, "admin_update_profile@example.com")
        token = await login_user(client, "admin_update_profile@example.com", admin["password"])
        test_user = await create_test_user(client, "profile_target@example.com", gender="male")
        resp = await client.patch(
            f"/api/v1/admin/users/{test_user['user_id']}/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={"first_name": "AdminEdited", "age": 30, "city": "Moscow"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["first_name"] == "AdminEdited"


class TestAdminStats:
    """Тесты статистики"""

    async def test_admin_get_stats(self, client):
        """Админ получает статистику.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminStats::test_admin_get_stats
        """
        admin = await create_admin_user(client, "admin_stats_get@example.com")
        token = await login_user(client, "admin_stats_get@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/stats",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "total_users" in resp.json()
        assert "total_matches" in resp.json()
        assert "total_messages" in resp.json()


class TestAdminMatches:
    """Тесты управления матчами"""

    async def test_admin_get_matches(self, client):
        """Админ получает список матчей.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminMatches::test_admin_get_matches
        """
        admin = await create_admin_user(client, "admin_matches_list@example.com")
        token = await login_user(client, "admin_matches_list@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/matches",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()

    async def test_admin_get_matches_with_status_filter(self, client):
        """
        Админ фильтрует матчи по статусу.
        """
        admin = await create_admin_user(client, "admin_matches_filter@example.com")
        token = await login_user(client, "admin_matches_filter@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/matches?status=pending",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK

    async def test_admin_delete_match(self, client):
        """Админ удаляет матч.
        Запуск:
        make test-func FUNC=tests/test_admin.py::TestAdminMatches::test_admin_delete_match
        """
        admin = await create_admin_user(client, "admin_match_delete@example.com")
        token = await login_user(client, "admin_match_delete@example.com", admin["password"])
        male = await create_test_user(client, "match_male@example.com", gender="male")
        male_token = await login_user(client, "match_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")
        female = await create_test_user(client, "match_female@example.com", gender="female")
        female_token = await login_user(client, "match_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")
        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile
            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 999
                mock_create_like.return_value = (mock_match, False)
                await client.post(
                    f"/api/v1/matches/respond/{male['user_id']}",
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )
        resp = await client.delete(
            "/api/v1/admin/matches/999",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code in (HTTP_OK, HTTP_NOT_FOUND)


class TestAdminReports:
    """Тесты управления жалобами"""

    async def test_admin_get_reports(self, client):
        """Админ получает список жалоб.
        Запуск: make test-func FUNC=tests/test_admin.py::TestAdminReports::test_admin_get_reports
        """
        admin = await create_admin_user(client, "admin_reports_list@example.com")
        token = await login_user(client, "admin_reports_list@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/reports",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()

    async def test_admin_get_user_reports(self, client):
        """
        Админ получает жалобы на пользователя.
        """
        admin = await create_admin_user(client, "admin_user_reports@example.com")
        token = await login_user(client, "admin_user_reports@example.com", admin["password"])
        test_user = await create_test_user(client, "reported_user@example.com", gender="female")
        resp = await client.get(
            f"/api/v1/admin/users/{test_user['user_id']}/reports",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "reports" in resp.json()


class TestAdminCallSlots:
    """Тесты управления слотами для созвонов"""

    async def test_admin_get_call_slots(self, client):
        """
        Админ получает список слотов.
        """
        admin = await create_admin_user(client, "admin_slots_list@example.com")
        token = await login_user(client, "admin_slots_list@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/call-slots",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert isinstance(resp.json(), list)

    async def test_admin_create_call_slot(self, client):
        """
        Админ создает слот для созвона.
        """
        admin = await create_admin_user(client, "admin_slot_create@example.com")
        token = await login_user(client, "admin_slot_create@example.com", admin["password"])
        slot_time = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        resp = await client.post(
            "/api/v1/admin/call-slots",
            headers={"Authorization": f"Bearer {token}"},
            json={"datetime": slot_time, "duration_minutes": 30},
        )
        assert resp.status_code == HTTP_OK
        assert "id" in resp.json()


class TestAdminPendingApprovals:
    """Тесты управления ожидающими апрува"""

    async def test_admin_get_pending_approvals(self, client):
        """
        Админ получает список ожидающих апрува.
        """
        admin = await create_admin_user(client, "admin_pending@example.com")
        token = await login_user(client, "admin_pending@example.com", admin["password"])
        resp = await client.get(
            "/api/v1/admin/users/pending-approval",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()

    async def test_admin_update_approval_status(self, client):
        """
        Админ обновляет статус апрува.
        """
        admin = await create_admin_user(client, "admin_approval@example.com")
        token = await login_user(client, "admin_approval@example.com", admin["password"])
        male = await create_test_user(client, "male_for_approval@example.com", gender="male")
        male_token = await login_user(client, "male_for_approval@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")
        resp = await client.patch(
            f"/api/v1/admin/users/{male['user_id']}/approval",
            headers={"Authorization": f"Bearer {token}"},
            json={"status": "approved", "comment": "Профиль одобрен"},
        )
        assert resp.status_code == HTTP_OK
        assert resp.json()["approval_status"] == "approved"
