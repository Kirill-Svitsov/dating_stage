"""Тесты CRUD операций с мэтчами.
Запуск: make test-file FILE=tests/test_crud_matches.py
"""

from datetime import datetime, timedelta, timezone

import pytest

from db.crud import matches as matches_crud

from .conftest import create_test_user, verify_user_by_email

pytestmark = pytest.mark.asyncio


class TestMatchesCRUD:
    """Тесты CRUD операций с мэтчами"""

    async def test_create_like_success(self, client, db_session):
        """Успешное создание лайка от девушки к мужчине."""
        female = await create_test_user(client, "like_female@example.com", gender="female")
        male = await create_test_user(client, "like_male@example.com", gender="male")
        await verify_user_by_email("like_female@example.com")
        await verify_user_by_email("like_male@example.com")

        match, is_match = await matches_crud.create_like(
            db_session, female["user_id"], male["user_id"]
        )

        assert match is not None
        assert is_match is False
        assert match.status == "pending"
        assert match.initiated_by == female["user_id"]

    async def test_create_like_self(self, client, db_session):
        """Нельзя лайкнуть самого себя."""
        user = await create_test_user(client, "self_like@example.com", gender="female")
        await verify_user_by_email("self_like@example.com")

        with pytest.raises(ValueError, match="Нельзя лайкнуть самого себя"):
            await matches_crud.create_like(db_session, user["user_id"], user["user_id"])

    async def test_create_like_duplicate_pending(self, client, db_session):
        """Нельзя отправить повторный лайк если уже есть ожидающий."""
        female = await create_test_user(client, "dup_female@example.com", gender="female")
        male = await create_test_user(client, "dup_male@example.com", gender="male")
        await verify_user_by_email("dup_female@example.com")
        await verify_user_by_email("dup_male@example.com")

        await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        with pytest.raises(ValueError, match="Вы уже отправили заявку этому пользователю"):
            await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

    async def test_create_like_mutual_match(self, client, db_session):
        """Если девушка лайкает мужчину, который уже лайкнул её — создаётся мэтч."""
        female = await create_test_user(client, "mutual_female@example.com", gender="female")
        male = await create_test_user(client, "mutual_male@example.com", gender="male")
        await verify_user_by_email("mutual_female@example.com")
        await verify_user_by_email("mutual_male@example.com")

        await matches_crud.create_like(db_session, male["user_id"], female["user_id"])

        match, is_match = await matches_crud.create_like(
            db_session, female["user_id"], male["user_id"]
        )

        assert match is not None
        assert is_match is True
        assert match.status == "accepted"

    async def test_accept_match_success(self, client, db_session):
        """Успешное принятие мэтча мужчиной."""
        female = await create_test_user(client, "accept_female@example.com", gender="female")
        male = await create_test_user(client, "accept_male@example.com", gender="male")
        await verify_user_by_email("accept_female@example.com")
        await verify_user_by_email("accept_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        result = await matches_crud.accept_match(db_session, match.id, male["user_id"])

        assert result is not None
        assert result.status == "accepted"
        assert result.accepted_at is not None

    async def test_accept_match_own_like_error(self, client, db_session):
        """Нельзя принять свой собственный лайк."""
        female = await create_test_user(client, "own_like_female@example.com", gender="female")
        male = await create_test_user(client, "own_like_male@example.com", gender="male")
        await verify_user_by_email("own_like_female@example.com")
        await verify_user_by_email("own_like_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        with pytest.raises(ValueError, match="Нельзя принять свой собственный лайк"):
            await matches_crud.accept_match(db_session, match.id, female["user_id"])

    async def test_accept_match_not_participant_error(self, client, db_session):
        """Нельзя принять мэтч если ты не участник."""
        female = await create_test_user(client, "not_part_female@example.com", gender="female")
        male = await create_test_user(client, "not_part_male@example.com", gender="male")
        stranger = await create_test_user(client, "stranger@example.com", gender="female")
        await verify_user_by_email("not_part_female@example.com")
        await verify_user_by_email("not_part_male@example.com")
        await verify_user_by_email("stranger@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        with pytest.raises(ValueError, match="Вы не участник этого мэтча"):
            await matches_crud.accept_match(db_session, match.id, stranger["user_id"])

    async def test_reject_match_success(self, client, db_session):
        """Успешное отклонение мэтча."""
        female = await create_test_user(client, "reject_female@example.com", gender="female")
        male = await create_test_user(client, "reject_male@example.com", gender="male")
        await verify_user_by_email("reject_female@example.com")
        await verify_user_by_email("reject_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        result = await matches_crud.reject_match(db_session, match.id, male["user_id"])

        assert result is not None
        assert result.status == "rejected"

    async def test_get_match_between_users(self, client, db_session):
        """Получение мэтча между двумя пользователями."""
        female = await create_test_user(client, "between_female@example.com", gender="female")
        male = await create_test_user(client, "between_male@example.com", gender="male")
        await verify_user_by_email("between_female@example.com")
        await verify_user_by_email("between_male@example.com")

        await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        match = await matches_crud.get_match_between_users(
            db_session, female["user_id"], male["user_id"]
        )

        assert match is not None
        assert match.user1_id == min(female["user_id"], male["user_id"])
        assert match.user2_id == max(female["user_id"], male["user_id"])

    async def test_get_user_matches(self, client, db_session):
        """Получение всех мэтчей пользователя."""
        female = await create_test_user(client, "user_matches_female@example.com", gender="female")
        male = await create_test_user(client, "user_matches_male@example.com", gender="male")
        await verify_user_by_email("user_matches_female@example.com")
        await verify_user_by_email("user_matches_male@example.com")

        await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        matches = await matches_crud.get_user_matches(db_session, female["user_id"])

        assert len(matches) >= 1

    async def test_get_pending_matches(self, client, db_session):
        """Получение ожидающих мэтчей (входящих откликов)."""
        female = await create_test_user(client, "pending_female@example.com", gender="female")
        male = await create_test_user(client, "pending_male@example.com", gender="male")
        await verify_user_by_email("pending_female@example.com")
        await verify_user_by_email("pending_male@example.com")

        await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        pending = await matches_crud.get_pending_matches(db_session, male["user_id"])

        assert len(pending) >= 1
        assert pending[0].initiated_by == female["user_id"]

    async def test_update_match_ai_result(self, client, db_session):
        """Обновление AI результата мэтча."""
        female = await create_test_user(client, "ai_female@example.com", gender="female")
        male = await create_test_user(client, "ai_male@example.com", gender="male")
        await verify_user_by_email("ai_female@example.com")
        await verify_user_by_email("ai_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        result = await matches_crud.update_match_ai_result(db_session, match.id, "approved", 85.5)

        assert result is not None
        assert result.ai_status == "approved"
        assert result.ai_score == 85.5
        assert result.ai_checked_at is not None

    async def test_boost_match_priority(self, client, db_session):
        """Повышение приоритета мэтча девушкой."""
        female = await create_test_user(client, "boost_female@example.com", gender="female")
        male = await create_test_user(client, "boost_male@example.com", gender="male")
        await verify_user_by_email("boost_female@example.com")
        await verify_user_by_email("boost_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])
        await matches_crud.update_match_ai_result(db_session, match.id, "approved", 85.5)

        result = await matches_crud.boost_match_priority(db_session, match.id, female["user_id"])

        assert result is not None
        assert result.priority == 1
        assert result.paid_at is not None

    async def test_boost_match_priority_wrong_user(self, client, db_session):
        """Повысить приоритет может только инициатор."""
        female = await create_test_user(client, "boost_wrong_female@example.com", gender="female")
        male = await create_test_user(client, "boost_wrong_male@example.com", gender="male")
        await verify_user_by_email("boost_wrong_female@example.com")
        await verify_user_by_email("boost_wrong_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        with pytest.raises(ValueError, match="Только инициатор может повысить приоритет"):
            await matches_crud.boost_match_priority(db_session, match.id, male["user_id"])

    async def test_mark_as_viewed(self, client, db_session):
        """Отметить мэтч как просмотренный."""
        female = await create_test_user(client, "view_female@example.com", gender="female")
        male = await create_test_user(client, "view_male@example.com", gender="male")
        await verify_user_by_email("view_female@example.com")
        await verify_user_by_email("view_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        assert match.last_viewed_at is None

        await matches_crud.mark_as_viewed(db_session, match.id, male["user_id"])
        await db_session.refresh(match)

        assert match.last_viewed_at is not None

    async def test_get_match_by_id(self, client, db_session):
        """Получение мэтча по ID."""
        female = await create_test_user(client, "by_id_female@example.com", gender="female")
        male = await create_test_user(client, "by_id_male@example.com", gender="male")
        await verify_user_by_email("by_id_female@example.com")
        await verify_user_by_email("by_id_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])

        result = await matches_crud.get_match_by_id(db_session, match.id)

        assert result is not None
        assert result.id == match.id

    async def test_get_match_by_id_not_found(self, db_session):
        """Получение несуществующего мэтча."""
        result = await matches_crud.get_match_by_id(db_session, 99999)
        assert result is None

    async def test_expire_old_matches(self, client, db_session):
        """Истечение старых мэтчей."""
        female = await create_test_user(client, "expire_female@example.com", gender="female")
        male = await create_test_user(client, "expire_male@example.com", gender="male")
        await verify_user_by_email("expire_female@example.com")
        await verify_user_by_email("expire_male@example.com")

        match, _ = await matches_crud.create_like(db_session, female["user_id"], male["user_id"])
        match.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        await db_session.commit()

        count = await matches_crud.expire_old_matches(db_session)

        assert count >= 1
        assert match.is_active is False
        assert match.status == "expired"
