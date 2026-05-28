import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import redis.asyncio as redis
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from config import settings
from constatns import ErrorCode
from core.exceptions import raise_error
from db.constants import DOSE_COOLDOWN_HOURS, DOSE_SIZE, VIEW_HISTORY_DAYS
from models.feed_action import FeedAction
from models.match import Match
from models.user import User
from models.user_profile import UserProfile


class FemaleFeedService:
    def __init__(self, db: AsyncSession, user_id: int):
        self.db = db
        self.user_id = user_id
        self.dose_size = DOSE_SIZE
        self.view_history_days = VIEW_HISTORY_DAYS
        self.dose_cooldown_hours = DOSE_COOLDOWN_HOURS
        self._redis = None

    async def _get_redis(self):
        """Ленивое получение Redis клиента"""
        if not self._redis:
            self._redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
        return self._redis

    def _get_dose_cache_key(self, dose_number: int) -> str:
        """Ключ для кеша дозы в Redis"""
        return f"female_dose:{self.user_id}:{dose_number}"

    async def _get_cached_dose(self, dose_number: int) -> Optional[dict]:
        """Получить закешированную дозу из Redis"""
        redis_client = await self._get_redis()
        key = self._get_dose_cache_key(dose_number)
        data = await redis_client.get(key)
        if data:
            return json.loads(data)
        return None

    async def _cache_dose(self, dose_number: int, male_ids: List[int], dose_id: str):
        """Сохранить дозу в Redis на время кулдауна"""
        redis_client = await self._get_redis()
        key = self._get_dose_cache_key(dose_number)
        ttl = self.dose_cooldown_hours * 3600  # часы → секунды
        await redis_client.setex(
            key,
            ttl,
            json.dumps(
                {
                    "dose_id": dose_id,
                    "male_ids": male_ids,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ),
        )

    async def _get_users_by_ids(self, user_ids: List[int]) -> List[User]:
        """Получить пользователей по списку ID с фото"""
        if not user_ids:
            return []
        query = (
            select(User)
            .options(selectinload(User.profile).selectinload(UserProfile.photos))
            .where(User.id.in_(user_ids))
        )
        result = await self.db.execute(query)
        return result.scalars().all()

    async def get_pending_response_matches(self) -> List[int]:
        """
        Получить ID мужчин, у которых есть отклик от девушки и которые ещё не ответили.
        Не включаем accepted и rejected.
        """
        result = await self.db.execute(
            select(Match.user2_id)
            .where(
                Match.initiated_by == self.user_id,
                Match.status == "pending",
                Match.is_active == True,
            )
            .union(
                select(Match.user1_id).where(
                    Match.initiated_by == self.user_id,
                    Match.status == "pending",
                    Match.is_active == True,
                )
            )
        )
        return [row[0] for row in result.all()]

    async def get_daily_dose(self, dose_number: int = 1) -> Tuple[List[User], str]:
        """Получить дневную дозу мужчин для женщины"""

        # 1. Проверяем, есть ли уже закешированная доза
        cached = await self._get_cached_dose(dose_number)
        if cached:
            males = await self._get_users_by_ids(cached["male_ids"])
            return males, cached["dose_id"]

        # 2. Проверяем, можно ли получить эту дозу
        can_access, wait_until = await self._can_access_dose(dose_number)
        if not can_access:
            raise_error(
                code=ErrorCode.RATE_LIMIT_EXCEEDED,
                message=f"Следующая доза будет доступна в {wait_until.strftime('%H:%M')}",
                field="dose",
                details={
                    "wait_until": wait_until.isoformat(),
                    "dose_number": dose_number,
                },
                http_status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # 3. Получаем ID мужчин, ожидающих ответа (с откликом от девушки)
        pending_ids = await self.get_pending_response_matches()

        # 4. Для dose=2 получаем ID мужчин из dose=1 (чтобы исключить повторы)
        excluded_male_ids = []
        if dose_number == 2:
            cached_dose1 = await self._get_cached_dose(1)
            if cached_dose1:
                excluded_male_ids = cached_dose1["male_ids"]

        # 5. Получаем ID мужчин, которых женщина видела за последние N дней
        recent_viewed_ids = await self._get_recent_viewed_ids()

        # 6. Получаем ID мужчин с любым мэтчем
        existing_match_ids = await self._get_existing_match_ids()

        # 7. Базовый запрос всех подходящих мужчин (только ID)
        base_ids_query = (
            select(User.id)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(User.gender == "male")
            .where(User.is_verified == True)
            .where(User.is_active == True)
            .where(User.is_banned == False)
            .where(UserProfile.is_hidden == False)
            .where(UserProfile.first_name.is_not(None))
            .where(UserProfile.first_name != "")
            .where(UserProfile.age.is_not(None))
            .where(UserProfile.city.is_not(None))
            .where(User.id.notin_(existing_match_ids))
        )

        # 8. Получаем ВСЕХ подходящих мужчин (только ID)
        all_males_result = await self.db.execute(base_ids_query)
        all_male_ids = [row[0] for row in all_males_result.all()]

        # 9. Определяем, какие мужчины доступны для показа (не просмотренные)
        available_ids = [mid for mid in all_male_ids if mid not in recent_viewed_ids]

        # 10. Исключаем мужчин из первой дозы (если это вторая доза)
        if excluded_male_ids:
            available_ids = [mid for mid in available_ids if mid not in excluded_male_ids]

        # 11. Смешанный подход: если доступных меньше половины дозы → сбрасываем историю
        if len(available_ids) < self.dose_size // 2:
            await self._reset_view_history()
            available_ids = all_male_ids
            if excluded_male_ids:
                available_ids = [mid for mid in available_ids if mid not in excluded_male_ids]

        # 12. Перемешиваем и берём основную дозу (3 мужчины)
        random.shuffle(available_ids)
        main_dose_ids = available_ids[: self.dose_size]

        # 13. Формируем финальный список: основная доза + мужчины с ожидающим ответом
        # Важно: не дублируем тех, кто уже попал в основную дозу
        final_ids = list(main_dose_ids)

        # Добавляем ожидающих ответа, которых нет в основной дозе
        for pending_id in pending_ids:
            if pending_id not in final_ids and pending_id in all_male_ids:
                final_ids.append(pending_id)

        if not final_ids:
            dose_id = str(uuid.uuid4())
            return [], dose_id

        # 14. Получаем полные объекты пользователей
        query = (
            select(User)
            .options(selectinload(User.profile).selectinload(UserProfile.photos))
            .where(User.id.in_(final_ids))
        )
        result = await self.db.execute(query)
        males = result.scalars().all()

        # Сохраняем порядок: сначала основная доза, потом ожидающие ответа
        males_dict = {m.id: m for m in males}
        ordered_males = []
        for mid in final_ids:
            if mid in males_dict:
                ordered_males.append(males_dict[mid])

        # 15. Генерируем ID дозы
        dose_id = str(uuid.uuid4())

        # 16. Сохраняем дозу в Redis
        await self._cache_dose(dose_number, final_ids, dose_id)

        # 17. Сохраняем действия просмотра (только для основной дозы)
        for male_id in main_dose_ids:
            action = FeedAction(
                user_id=self.user_id,
                target_id=male_id,
                action="view",
                dose_id=dose_id,
                dose_number=dose_number,
            )
            self.db.add(action)

        await self.db.commit()

        return ordered_males, dose_id

    async def get_archive(self, page: int = 1, per_page: int = 20) -> Tuple[List[User], bool]:
        """Получить архив просмотренных мужчин (без активных мэтчей)"""
        offset = (page - 1) * per_page
        existing_match_ids = await self._get_existing_match_ids()
        query = (
            select(User)
            .join(UserProfile, User.id == UserProfile.user_id)
            .join(FeedAction, FeedAction.target_id == User.id)
            .where(FeedAction.user_id == self.user_id)
            .where(FeedAction.action == "view")
            .where(User.gender == "male")
            .where(User.is_verified == True)
            .where(User.has_active_subscription == True)
            .where(UserProfile.first_name.is_not(None))
            .where(UserProfile.first_name != "")
            .where(UserProfile.age.is_not(None))
            .where(UserProfile.city.is_not(None))
            .where(User.id.notin_(existing_match_ids))
            .options(selectinload(User.profile).selectinload(UserProfile.photos))
            .order_by(FeedAction.created_at.desc())
            .offset(offset)
            .limit(per_page + 1)
        )
        result = await self.db.execute(query)
        users = result.scalars().all()
        has_more = len(users) > per_page
        if has_more:
            users = users[:-1]
        return users, has_more

    async def get_next_dose_time(self) -> Optional[datetime]:
        """Возвращает время, когда будет доступна следующая доза."""
        last_dose_time = await self._get_last_dose_time()
        if not last_dose_time:
            return None
        next_dose_time = last_dose_time + timedelta(hours=self.dose_cooldown_hours)
        if datetime.now(timezone.utc) >= next_dose_time:
            return None
        return next_dose_time

    async def can_view_archive(self) -> bool:
        """Может ли женщина смотреть архив"""
        result = await self.db.execute(
            select(FeedAction)
            .where(FeedAction.user_id == self.user_id)
            .where(FeedAction.action == "view")
            .limit(1)
        )
        return result.first() is not None

    async def _get_recent_viewed_ids(self) -> List[int]:
        """Получить ID мужчин, просмотренных за последние N дней"""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=self.view_history_days)
        result = await self.db.execute(
            select(FeedAction.target_id)
            .where(FeedAction.user_id == self.user_id)
            .where(FeedAction.action == "view")
            .where(FeedAction.created_at >= cutoff_date)
            .distinct()
        )
        return [row[0] for row in result.all()]

    async def _get_existing_match_ids(self) -> List[int]:
        """
        Получить ID мужчин, с которыми есть ЛЮБОЙ мэтч.
        Неважно: pending, accepted, rejected, expired.
        """
        result = await self.db.execute(
            select(Match.user2_id)
            .where(Match.user1_id == self.user_id)
            .union_all(select(Match.user1_id).where(Match.user2_id == self.user_id))
        )
        return [row[0] for row in result.all()]

    async def _get_last_dose_time(self) -> Optional[datetime]:
        """Получить время последней дозы"""
        result = await self.db.execute(
            select(func.max(FeedAction.created_at)).where(
                FeedAction.user_id == self.user_id,
                FeedAction.action == "view",
                FeedAction.dose_number.isnot(None),
            )
        )
        return result.scalar()

    async def _can_access_dose(self, dose_number: int) -> Tuple[bool, Optional[datetime]]:
        """Проверяет, может ли женщина получить дозу с номером dose_number."""
        now = datetime.now(timezone.utc)

        if dose_number == 1:
            last_dose_time = await self._get_last_dose_time()
            if last_dose_time:
                time_since_last = now - last_dose_time
                if time_since_last < timedelta(hours=self.dose_cooldown_hours):
                    return True, None
            return True, None

        if dose_number == 2:
            result = await self.db.execute(
                select(FeedAction.created_at)
                .where(
                    FeedAction.user_id == self.user_id,
                    FeedAction.action == "view",
                    FeedAction.dose_number == 1,
                )
                .order_by(FeedAction.created_at.desc())
                .limit(1)
            )
            first_dose_time = result.scalar()
            if not first_dose_time:
                return False, now
            next_dose_time = first_dose_time + timedelta(hours=self.dose_cooldown_hours)
            if now >= next_dose_time:
                return True, None
            return False, next_dose_time

        return False, now

    async def _reset_view_history(self, days_to_keep: int = 7) -> None:
        """Сбросить историю просмотров (удалить старые записи)"""
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_to_keep)
        stmt = delete(FeedAction).where(
            FeedAction.user_id == self.user_id,
            FeedAction.action == "view",
            FeedAction.created_at < cutoff_date,
        )
        await self.db.execute(stmt)
        await self.db.commit()
